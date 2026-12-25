#!/usr/bin/env python3
"""PS4 Uploader - houdt een map op de PS4 in sync met de nieuwste GitHub-release.

Standaard worden de release-bestanden (de zip-bestanden) van
HoltenbronxNL/Holtenbronx-Wizard gedownload en via FTP naar de PS4 geupload.
Alleen nieuwe of gewijzigde bestanden worden verstuurd; de voortgang staat in
.ps4-uploader/state.json. Werkt ook met een lokale map (bijvoorbeeld een
gekoppelde USB-stick of een netwerkschijf) via "mode": "local".
"""

from __future__ import annotations

import argparse
import fnmatch
import ftplib
import hashlib
import json
import os
import posixpath
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent

GITHUB_API = "https://api.github.com"
RAW_GITHUB = "https://raw.githubusercontent.com"
USER_AGENT = "Holtenbronx-PS4-Uploader/1.0"

DEFAULT_CONFIG = {
    "repo": "HoltenbronxNL/Holtenbronx-Wizard",
    "mode": "ftp",
    "host": "192.168.178.121",
    "port": 2121,
    "username": "anonymous",
    "password": "",
    "remote_dir": "/data/Holtenbronx-Wizard",
    "local_dir": "",
    "auto_discover": False,
    "mac": "BC:60:A7:F5:C3:5D",
    "asset_patterns": ["*.zip"],
    "exclude_patterns": [],
    "extra_files": ["SHA256SUMS.txt"],
    "prune": False,
    "interval_minutes": 15,
    "timeout_seconds": 30,
    "state_file": ".ps4-uploader/state.json",
    "cache_dir": ".ps4-uploader/cache",
    "log_file": ".ps4-uploader/uploader.log",
}


class UploaderError(RuntimeError):
    pass


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Logger:
    def __init__(self, log_file: Path | None):
        self.log_file = log_file
        if log_file:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            try:
                if log_file.exists() and log_file.stat().st_size > 1_000_000:
                    backup = log_file.with_suffix(log_file.suffix + ".1")
                    os.replace(log_file, backup)
            except OSError:
                pass

    def __call__(self, message: str) -> None:
        line = f"[{timestamp()}] {message}"
        print(line, flush=True)
        if self.log_file:
            try:
                with self.log_file.open("a", encoding="utf-8") as fh:
                    fh.write(line + "\n")
            except OSError:
                pass


def load_config(args: argparse.Namespace) -> tuple[dict, Path]:
    config_path = Path(args.config).expanduser() if args.config else REPO_ROOT / "ps4-uploader.json"
    config_path = config_path.resolve()
    config = dict(DEFAULT_CONFIG)
    if config_path.exists():
        try:
            loaded = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise UploaderError(f"Config {config_path} kan niet worden gelezen: {exc}") from exc
        if not isinstance(loaded, dict):
            raise UploaderError(f"Config {config_path} moet een JSON-object zijn")
        config.update(loaded)
    base = config_path.parent if config_path.exists() else REPO_ROOT
    for key in ("mode", "host", "port", "remote_dir", "local_dir"):
        value = getattr(args, key, None)
        if value is not None:
            config[key] = value
    for key in ("state_file", "cache_dir", "log_file"):
        p = Path(str(config[key])).expanduser()
        if not p.is_absolute():
            p = base / p
        config[key] = str(p)
    if config["mode"] not in ("ftp", "local"):
        raise UploaderError('Config "mode" moet "ftp" of "local" zijn')
    try:
        config["port"] = int(config["port"])
        config["interval_minutes"] = max(1, int(config["interval_minutes"]))
        config["timeout_seconds"] = max(1, int(config["timeout_seconds"]))
    except (TypeError, ValueError) as exc:
        raise UploaderError(f"Ongeldige configuratie: {exc}") from exc
    return config, base


def normalize_mac(value: str) -> str:
    return re.sub(r"[^0-9a-f]", "", value.lower())


def discover_ps4_by_mac(mac: str) -> str | None:
    """Zoek het IP van de PS4 in de ARP-tabel aan de hand van het MAC-adres."""
    wanted = normalize_mac(mac)
    if not wanted:
        return None
    try:
        result = subprocess.run(
            ["arp", "-a"], capture_output=True, text=True, errors="replace", timeout=10
        )
    except (OSError, subprocess.SubprocessError):
        return None
    for line in result.stdout.splitlines():
        if wanted not in normalize_mac(line):
            continue
        match = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", line)
        if match:
            return match.group(1)
    return None


def resolve_target(config: dict, logger: Logger) -> str:
    if config["mode"] == "local":
        local_dir = str(config.get("local_dir") or "").strip()
        if not local_dir:
            raise UploaderError('Bij "mode": "local" moet "local_dir" gevuld zijn')
        return local_dir
    host = str(config.get("host") or "").strip()
    if config.get("auto_discover") and config.get("mac"):
        found = discover_ps4_by_mac(str(config["mac"]))
        if found:
            if found != host:
                logger(f"PS4 gevonden via MAC {config['mac']}: {found}")
            host = found
        elif not host:
            raise UploaderError(f"PS4 met MAC {config['mac']} niet gevonden in de ARP-tabel")
    if not host:
        raise UploaderError('Config "host" is leeg en auto_discover vond geen PS4')
    return host


def target_id(config: dict, resolved: str) -> str:
    if config["mode"] == "local":
        return "local:" + str(Path(resolved).resolve()).replace("\\", "/")
    identity = normalize_mac(str(config.get("mac") or "")) if config.get("auto_discover") else ""
    if not identity:
        identity = resolved
    remote_dir = ftp_normalize_dir(config["remote_dir"])
    return f"ftp:{identity}:{config['port']}:{remote_dir}"


def target_label(config: dict, resolved: str) -> str:
    if config["mode"] == "local":
        return f"lokaal:{resolved}"
    remote_dir = ftp_normalize_dir(config["remote_dir"])
    return f"ftp://{resolved}:{config['port']}{remote_dir}"


def github_token() -> str | None:
    return os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")


def http_json(url: str, timeout: int) -> dict:
    token = github_token()
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            body = json.loads(exc.read().decode("utf-8", "replace"))
            detail = body.get("message", "")
        except Exception:
            pass
        if exc.code == 403 and "rate limit" in detail.lower():
            raise UploaderError(
                "GitHub API-limiet bereikt. Zet GITHUB_TOKEN in de omgeving of wacht even."
            ) from exc
        raise UploaderError(f"GitHub fout ({exc.code}): {detail or exc.reason}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise UploaderError(f"GitHub niet bereikbaar: {exc}") from exc


def fetch_release(config: dict, tag: str | None) -> dict:
    repo = config["repo"]
    timeout = config["timeout_seconds"]
    if tag:
        url = f"{GITHUB_API}/repos/{repo}/releases/tags/{urllib.parse.quote(tag, safe='')}"
    else:
        url = f"{GITHUB_API}/repos/{repo}/releases/latest"
    release = http_json(url, timeout)
    if not release.get("tag_name"):
        raise UploaderError("GitHub-release bevat geen tag")
    return release


def matches_patterns(name: str, patterns: list[str], excludes: list[str]) -> bool:
    if patterns and not any(fnmatch.fnmatchcase(name.lower(), p.lower()) for p in patterns):
        return False
    if excludes and any(fnmatch.fnmatchcase(name.lower(), p.lower()) for p in excludes):
        return False
    return True


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_file(url: str, dest: Path, timeout: int, expected_digest: str | None = None) -> str:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    digest = hashlib.sha256()
    headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    token = github_token()
    if token and urllib.parse.urlparse(url).hostname == "api.github.com":
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response, tmp.open("wb") as out:
            while True:
                chunk = response.read(64 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
        actual = digest.hexdigest()
        if expected_digest:
            wanted = expected_digest.split(":", 1)[-1].lower()
            if wanted and wanted != actual:
                raise UploaderError(f"SHA256 klopt niet voor {dest.name}")
        os.replace(tmp, dest)
        return actual
    except urllib.error.HTTPError as exc:
        tmp.unlink(missing_ok=True)
        raise UploaderError(f"Downloaden van {dest.name} mislukt ({exc.code}): {exc.reason}") from exc
    except (urllib.error.URLError, OSError, socket.timeout) as exc:
        tmp.unlink(missing_ok=True)
        raise UploaderError(f"Downloaden van {dest.name} mislukt: {exc}") from exc


def collect_items(config: dict, release: dict, cache_dir: Path, force_refresh: bool) -> list[dict]:
    tag = release["tag_name"]
    tag_cache = cache_dir / tag
    tag_cache.mkdir(parents=True, exist_ok=True)
    timeout = config["timeout_seconds"]
    items: list[dict] = []
    names_seen: set[str] = set()

    for asset in release.get("assets", []):
        name = str(asset.get("name") or "")
        if not name or "/" in name or "\\" in name or name in (".", ".."):
            continue
        if not matches_patterns(name, config.get("asset_patterns") or [], config.get("exclude_patterns") or []):
            continue
        if name in names_seen:
            continue
        cache_file = tag_cache / name
        expected_size = asset.get("size")
        expected_digest = asset.get("digest")
        reusable = cache_file.exists() and not force_refresh
        if reusable and expected_size is not None and cache_file.stat().st_size != expected_size:
            reusable = False
        if reusable and expected_digest:
            reusable = sha256_file(cache_file) == str(expected_digest).split(":", 1)[-1].lower()
        if not reusable:
            download_file(str(asset["browser_download_url"]), cache_file, timeout, expected_digest)
        items.append(
            {
                "name": name,
                "path": cache_file,
                "sha256": sha256_file(cache_file),
                "size": cache_file.stat().st_size,
                "source": "release",
            }
        )
        names_seen.add(name)

    repo = config["repo"]
    for rel in config.get("extra_files") or []:
        rel = str(rel).strip().lstrip("/")
        if not rel:
            continue
        name = Path(rel).name
        if not name or name in (".", "..") or name in names_seen:
            continue
        cache_file = tag_cache / name
        if not cache_file.exists() or force_refresh:
            url = f"{RAW_GITHUB}/{repo}/{urllib.parse.quote(tag, safe='')}/{urllib.parse.quote(rel)}"
            download_file(url, cache_file, timeout)
        items.append(
            {
                "name": name,
                "path": cache_file,
                "sha256": sha256_file(cache_file),
                "size": cache_file.stat().st_size,
                "source": rel,
            }
        )
        names_seen.add(name)

    if not items:
        raise UploaderError("Geen bestanden geselecteerd om te uploaden (controleer asset_patterns)")
    return items


def load_state(path: Path) -> dict:
    if not path.exists():
        return {"version": 1, "targets": {}}
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        backup = path.with_suffix(path.suffix + ".corrupt")
        try:
            path.replace(backup)
        except OSError:
            pass
        return {"version": 1, "targets": {}}
    if not isinstance(state, dict):
        return {"version": 1, "targets": {}}
    state.setdefault("version", 1)
    if not isinstance(state.get("targets"), dict):
        state["targets"] = {}
    return state


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def ftp_normalize_dir(remote_dir: str) -> str:
    raw = str(remote_dir).replace("\\", "/").lstrip("/")
    path = posixpath.normpath("/" + raw)
    return path.rstrip("/") or "/"


def ftp_cd_or_make(ftp: ftplib.FTP, remote_dir: str) -> None:
    path = ftp_normalize_dir(remote_dir)
    try:
        ftp.cwd("/")
    except ftplib.all_errors:
        pass
    if path == "/":
        return
    build = ""
    for part in [p for p in path.split("/") if p]:
        build += "/" + part
        try:
            ftp.cwd(build)
        except ftplib.error_perm:
            try:
                ftp.mkd(build)
            except ftplib.error_perm as exc:
                if "exist" not in str(exc).lower() and "550" not in str(exc):
                    raise
            ftp.cwd(build)


def ftp_upload_files(
    config: dict, resolved: str, files: list[dict], logger: Logger
) -> None:
    remote_dir = ftp_normalize_dir(config["remote_dir"])
    host = resolved
    port = config["port"]
    timeout = config["timeout_seconds"]
    ftp = ftplib.FTP()
    try:
        ftp.connect(host, port, timeout=timeout)
        ftp.login(str(config.get("username") or "anonymous"), str(config.get("password") or ""))
        ftp.set_pasv(True)
        ftp_cd_or_make(ftp, remote_dir)
        for item in files:
            name = item["name"]
            tmp_name = name + ".uploading"
            logger(f"Uploaden naar PS4: {name} ({item['size'] / 1024:.1f} KB)")
            with item["path"].open("rb") as fh:
                ftp.storbinary(f"STOR {tmp_name}", fh, blocksize=64 * 1024)
            try:
                ftp.delete(name)
            except ftplib.error_perm:
                pass
            ftp.rename(tmp_name, name)
            try:
                remote_size = ftp.size(name)
            except ftplib.all_errors:
                remote_size = None
            if remote_size is not None and remote_size != item["size"]:
                raise UploaderError(
                    f"Upload van {name} onvolledig: {remote_size} van {item['size']} bytes op PS4"
                )
    except (ftplib.all_errors + (socket.timeout,)) as exc:
        raise UploaderError(
            f"PS4-FTP niet bereikbaar op {host}:{port} ({exc}). "
            "Staat de PS4 aan en de FTP-server (GoldHEN: poort 2121) actief?"
        ) from exc
    finally:
        try:
            ftp.quit()
        except Exception:
            try:
                ftp.close()
            except Exception:
                pass


def ftp_delete_files(config: dict, resolved: str, names: list[str], logger: Logger) -> None:
    if not names:
        return
    ftp = ftplib.FTP()
    try:
        ftp.connect(resolved, config["port"], timeout=config["timeout_seconds"])
        ftp.login(str(config.get("username") or "anonymous"), str(config.get("password") or ""))
        ftp.set_pasv(True)
        ftp_cd_or_make(ftp, config["remote_dir"])
        for name in names:
            try:
                ftp.delete(name)
                logger(f"Oud bestand op PS4 verwijderd: {name}")
            except ftplib.error_perm:
                pass
    except (ftplib.all_errors + (socket.timeout,)) as exc:
        logger(f"Opruimen op PS4 mislukt: {exc}")
    finally:
        try:
            ftp.quit()
        except Exception:
            try:
                ftp.close()
            except Exception:
                pass


def local_upload_files(local_dir: str, files: list[dict], logger: Logger) -> None:
    target_dir = Path(local_dir)
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise UploaderError(f"Doelmap {target_dir} kan niet worden gemaakt: {exc}") from exc
    for item in files:
        name = item["name"]
        dest = target_dir / name
        tmp = target_dir / (name + ".uploading")
        logger(f"Kopieren naar {target_dir}: {name} ({item['size'] / 1024:.1f} KB)")
        try:
            shutil.copyfile(item["path"], tmp)
            os.replace(tmp, dest)
        except OSError as exc:
            tmp.unlink(missing_ok=True)
            raise UploaderError(f"Kopieren van {name} naar {target_dir} mislukt: {exc}") from exc
        if dest.stat().st_size != item["size"]:
            raise UploaderError(f"Kopie van {name} is onvolledig")


def local_delete_files(local_dir: str, names: list[str], logger: Logger) -> None:
    target_dir = Path(local_dir)
    for name in names:
        path = target_dir / name
        try:
            if path.exists():
                path.unlink()
                logger(f"Oud bestand verwijderd: {path}")
        except OSError as exc:
            logger(f"Verwijderen van {path} mislukt: {exc}")


def sync_once(config: dict, state_path: Path, logger: Logger, args: argparse.Namespace) -> int:
    state = load_state(state_path)
    resolved = resolve_target(config, logger)
    tid = target_id(config, resolved)
    target_state = state["targets"].setdefault(tid, {"files": {}})
    target_state.setdefault("files", {})

    release = fetch_release(config, args.tag)
    tag = release["tag_name"]
    state["last_check"] = now_iso()
    state["latest_tag"] = tag
    state["repo"] = config["repo"]

    if not args.dry_run:
        save_state(state_path, state)

    logger(
        f"GitHub-release: {tag} ({len(release.get('assets', []))} assets) -> {target_label(config, resolved)}"
    )
    items = collect_items(config, release, Path(config["cache_dir"]), args.refresh)
    known_files = target_state.get("files", {})
    to_upload: list[dict] = []
    unchanged: list[dict] = []
    for item in items:
        previous = known_files.get(item["name"])
        if (
            args.force
            or not isinstance(previous, dict)
            or previous.get("sha256") != item["sha256"]
            or previous.get("size") != item["size"]
        ):
            to_upload.append(item)
        else:
            unchanged.append(item)

    if args.dry_run:
        for item in unchanged:
            logger(f"Actueel: {item['name']}")
        for item in to_upload:
            logger(f"Zou uploaden: {item['name']} ({item['size']} bytes)")
        return 0

    if to_upload:
        if config["mode"] == "local":
            local_upload_files(resolved, to_upload, logger)
        else:
            ftp_upload_files(config, resolved, to_upload, logger)
        uploaded_at = now_iso()
        for item in to_upload:
            target_state["files"][item["name"]] = {
                "sha256": item["sha256"],
                "size": item["size"],
                "source": item["source"],
                "tag": tag,
                "uploaded_at": uploaded_at,
            }
        target_state["last_sync"] = uploaded_at
    else:
        logger("Alles al up-to-date")

    current_names = {item["name"] for item in items}
    stale = sorted(set(target_state["files"].keys()) - current_names)
    if config.get("prune") and stale and not args.dry_run:
        if config["mode"] == "local":
            local_delete_files(resolved, stale, logger)
        else:
            ftp_delete_files(config, resolved, stale, logger)
        for name in stale:
            target_state["files"].pop(name, None)
    elif stale:
        logger(f"Oudere bestanden blijven staan op PS4: {', '.join(stale)}")

    all_current = all(item["name"] in target_state["files"] for item in items)
    if all_current:
        target_state["synced_tag"] = tag
    target_state["last_check"] = now_iso()
    target_state["target"] = target_label(config, resolved)
    state["last_error"] = None
    save_state(state_path, state)

    if to_upload:
        logger(
            f"Klaar: {len(to_upload)} bestand(en) bijgewerkt naar {tag}, "
            f"{len(unchanged)} al actueel"
        )
    else:
        logger(f"Klaar: PS4 is up-to-date met {tag} ({len(unchanged)} bestanden)")
    return 0


def print_status(config: dict, state_path: Path) -> int:
    state = load_state(state_path)
    print(f"Repo: {config['repo']}")
    print(f"Modus: {config['mode']} -> {target_label(config, str(config.get('local_dir') if config['mode'] == 'local' else config.get('host')))}")
    print(f"Laatste controle: {state.get('last_check', '-')}")
    print(f"Nieuwste geziene release: {state.get('latest_tag', '-')}")
    print(f"Laatste fout: {state.get('last_error') or '-'}")
    targets = state.get("targets") or {}
    if not targets:
        print("Nog geen uploads uitgevoerd.")
        return 0
    for tid, data in targets.items():
        files = data.get("files") or {}
        print(f"Doel: {data.get('target', tid)}")
        print(f"  In sync met: {data.get('synced_tag', '-')}")
        print(f"  Laatste upload: {data.get('last_sync', '-')}")
        print(f"  Bestanden: {len(files)}")
        for name in sorted(files):
            info = files[name]
            print(f"    - {name} ({info.get('size', '?')} bytes, tag {info.get('tag', '?')})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Houdt een PS4-map in sync met de nieuwste GitHub-release van de Holtenbronx Wizard."
    )
    parser.add_argument("--config", help="Pad naar ps4-uploader.json")
    parser.add_argument("--once", action="store_true", help="Eenmalig synchroniseren (standaard)")
    parser.add_argument("--watch", action="store_true", help="Blijf draaien en synchroniseer periodiek")
    parser.add_argument("--dry-run", action="store_true", help="Laat zien wat er zou gebeuren")
    parser.add_argument("--force", action="store_true", help="Upload alle bestanden opnieuw")
    parser.add_argument("--refresh", action="store_true", help="Download releasebestanden opnieuw")
    parser.add_argument("--tag", help="Gebruik een specifieke release-tag in plaats van de nieuwste")
    parser.add_argument("--status", action="store_true", help="Toon de laatste synchronisatiestatus")
    parser.add_argument("--mode", choices=["ftp", "local"], help="Overschrijf de modus uit de config")
    parser.add_argument("--host", help="PS4 IP-adres (FTP)")
    parser.add_argument("--port", type=int, help="FTP-poort (standaard 2121)")
    parser.add_argument("--remote-dir", help="Map op de PS4")
    parser.add_argument("--local-dir", help="Lokale doelmap (bij modus local)")
    parser.add_argument("--find-ps4", action="store_true", help="Zoek de PS4 via het MAC-adres en toon het IP")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        config, _ = load_config(args)
        state_path = Path(config["state_file"])
        if args.find_ps4:
            found = discover_ps4_by_mac(str(config.get("mac") or ""))
            if found:
                print(found)
                return 0
            print("PS4 niet gevonden in de ARP-tabel. Zorg dat de PS4 aan staat en recent pingde.")
            return 1
        if args.status:
            return print_status(config, state_path)
        logger = Logger(Path(config["log_file"]))
        if args.watch:
            logger(f"Watch gestart: elke {config['interval_minutes']} minuten controleren op GitHub")
            while True:
                try:
                    sync_once(config, state_path, logger, args)
                except UploaderError as exc:
                    logger(f"Fout: {exc}")
                    state = load_state(state_path)
                    state["last_error"] = str(exc)
                    state["last_check"] = now_iso()
                    try:
                        save_state(state_path, state)
                    except OSError:
                        pass
                time.sleep(config["interval_minutes"] * 60)
        return sync_once(config, state_path, logger, args)
    except UploaderError as exc:
        print(f"Fout: {exc}", file=sys.stderr)
        try:
            config, _ = load_config(args)
            log_path = Path(config["log_file"])
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(f"[{timestamp()}] Fout: {exc}\n")
            if not args.status and not args.find_ps4:
                state = load_state(Path(config["state_file"]))
                state["last_error"] = str(exc)
                state["last_check"] = now_iso()
                save_state(Path(config["state_file"]), state)
        except Exception:
            pass
        return 1
    except KeyboardInterrupt:
        print("Gestopt.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
