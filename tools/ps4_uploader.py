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
    "upload_timeout_seconds": 300,
    "sync_wizard": True,
    "pldmgr_port": 8084,
    "nx_pkg_port": 12800,
    "platform": "auto",
    "platform_fallback": "ps4",
    "payloads": [],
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
    for key in ("mode", "host", "port", "remote_dir", "local_dir", "platform"):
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
        config["pldmgr_port"] = int(config.get("pldmgr_port", 8084))
        config["interval_minutes"] = max(1, int(config["interval_minutes"]))
        config["timeout_seconds"] = max(1, int(config["timeout_seconds"]))
        config["upload_timeout_seconds"] = max(1, int(config.get("upload_timeout_seconds", 300)))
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


def resolve_host(config: dict, logger: Logger) -> str:
    host = str(config.get("host") or "").strip()
    if config.get("auto_discover") and config.get("mac"):
        found = discover_ps4_by_mac(str(config["mac"]))
        if found:
            if found != host:
                logger(f"Console gevonden via MAC {config['mac']}: {found}")
            host = found
        elif not host:
            raise UploaderError(f"Console met MAC {config['mac']} niet gevonden in de ARP-tabel")
    if not host:
        raise UploaderError('Config "host" is leeg en auto_discover vond geen console')
    return host


def resolve_target(config: dict, logger: Logger) -> str:
    if config["mode"] == "local":
        local_dir = str(config.get("local_dir") or "").strip()
        if not local_dir:
            raise UploaderError('Bij "mode": "local" moet "local_dir" gevuld zijn')
        return local_dir
    return resolve_host(config, logger)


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
        release = http_json(url, timeout)
    else:
        url = f"{GITHUB_API}/repos/{repo}/releases?per_page=1"
        releases = http_json(url, timeout)
        if not isinstance(releases, list) or not releases:
            raise UploaderError("Geen GitHub-releases gevonden")
        release = releases[0]
    if not isinstance(release, dict) or not release.get("tag_name"):
        raise UploaderError("GitHub-release bevat geen tag")
    return release


def latest_release_tag(repo: str, timeout: int) -> str | None:
    """Haal de nieuwste release-tag op via de releases-atomfeed (geen API-limiet, incl. prereleases)."""
    url = f"https://github.com/{repo}/releases.atom"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            text = response.read().decode("utf-8", "replace")
    except (urllib.error.HTTPError, urllib.error.URLError, OSError, socket.timeout):
        return None
    match = re.search(r"/releases/tag/([^\"?#<]+)", text)
    return urllib.parse.unquote(match.group(1)) if match else None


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
    config: dict, resolved: str, files: list[dict], logger: Logger,
    remote_dir: str | None = None,
) -> None:
    remote_dir = ftp_normalize_dir(remote_dir or config["remote_dir"])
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


def normalize_version(value: object) -> str:
    return str(value or "").strip().lstrip("vV").lower()


def select_payload_asset(release: dict, patterns: list[str]) -> dict | None:
    assets = release.get("assets") or []
    for pattern in patterns:
        for asset in assets:
            name = str(asset.get("name") or "")
            if fnmatch.fnmatchcase(name.lower(), pattern.lower()):
                return asset
    return None


def pldmgr_url(config: dict, host: str) -> str:
    return f"http://{host}:{int(config.get('pldmgr_port', 8084))}"


def pldmgr_request(config: dict, host: str, path: str, timeout: int, data: bytes | None = None,
                   content_type: str | None = None) -> bytes:
    url = pldmgr_url(config, host) + path
    headers = {"User-Agent": USER_AGENT, "X-PLDMGR-Request": "1"}
    if content_type:
        headers["Content-Type"] = content_type
    if data is not None:
        headers["Content-Length"] = str(len(data))
    request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace").strip()[:200]
        except Exception:
            pass
        raise UploaderError(
            f"Payload Manager gaf HTTP {exc.code} op {path}: {detail or exc.reason}"
        ) from exc
    except (urllib.error.URLError, OSError, socket.timeout) as exc:
        port = config.get("pldmgr_port", 8084)
        reason = getattr(exc, "reason", exc)
        raise UploaderError(
            f"Payload Manager niet bereikbaar op {host}:{port} ({reason}). "
            f"Zet de console aan en start Payload Manager (webinterface op poort {port})."
        ) from exc


def pldmgr_upload(config: dict, host: str, filename: str, path: Path, logger: Logger) -> None:
    if not host:
        raise UploaderError("Geen host bekend voor Payload Manager")
    timeout = config["timeout_seconds"]
    existing = False
    try:
        raw = pldmgr_request(
            config,
            host,
            f"/manage:check?filename={urllib.parse.quote(filename, safe='')}",
            timeout,
        )
        try:
            info = json.loads(raw.decode("utf-8", "replace"))
            existing = bool(info.get("existing") or info.get("file_exists") or info.get("folder_exists"))
        except ValueError:
            existing = False
    except UploaderError:
        raise
    mode = "replace" if existing else "new"
    data = path.read_bytes()
    logger(f"Uploaden naar Payload Manager: {filename} ({len(data) / 1024:.1f} KB, modus {mode})")
    raw = pldmgr_request(
        config,
        host,
        f"/manage:upload?filename={urllib.parse.quote(filename, safe='')}&mode={mode}",
        max(config.get("upload_timeout_seconds", 300), timeout),
        data=data,
        content_type="application/octet-stream",
    )
    body = raw.decode("utf-8", "replace").strip()
    if body and body.upper() != "OK":
        raise UploaderError(f"Payload Manager weigerde upload van {filename}: {body[:200]}")


def sync_payloads(config: dict, state: dict, logger: Logger, args: argparse.Namespace, host: str, platform: str) -> int:
    payloads = config.get("payloads") or []
    if not isinstance(payloads, list) or not payloads:
        return 0
    payload_state = state.setdefault("payloads", {})
    errors = 0
    for entry in payloads:
        if not isinstance(entry, dict):
            continue
        repo = str(entry.get("repo") or "").strip()
        name = str(entry.get("name") or repo or "payload")
        if not repo:
            logger(f"Payload {name}: geen repo ingesteld")
            errors += 1
            continue
        platforms = entry.get("platforms")
        if platforms:
            if isinstance(platforms, str):
                platforms = [platforms]
            if platform not in [str(p).lower() for p in platforms]:
                continue
        key = str(entry.get("id") or f"{repo}#{entry.get('upload_name') or entry.get('method') or 'default'}")
        pstate = payload_state.setdefault(key, {})
        if "version" not in pstate:
            pstate["version"] = str(entry.get("installed_version") or "")
        pstate["name"] = name
        pstate["repo"] = repo
        pstate["method"] = str(entry.get("method") or "pldmgr").lower()
        try:
            current = str(pstate.get("version") or "")
            if not args.force:
                head_tag = latest_release_tag(repo, config["timeout_seconds"])
                if head_tag and normalize_version(head_tag) == normalize_version(current):
                    pstate["latest_version"] = head_tag
                    pstate["update_available"] = False
                    pstate.pop("last_error", None)
                    logger(f"{name}: up-to-date ({head_tag})")
                    continue
            release = fetch_release(
                {"repo": repo, "timeout_seconds": config["timeout_seconds"]}, None
            )
            tag = str(release.get("tag_name") or "")
            current = str(pstate.get("version") or "")
            pstate["latest_version"] = tag
            if normalize_version(tag) == normalize_version(current) and not args.force:
                pstate["update_available"] = False
                pstate.pop("last_error", None)
                logger(f"{name}: up-to-date ({tag})")
                continue
            patterns = [str(p) for p in (entry.get("asset_patterns") or [])]
            patterns = [p for p in patterns if p]
            asset = select_payload_asset(release, patterns) if patterns else None
            if not asset:
                wanted = ", ".join(patterns) or "(geen patroon)"
                raise UploaderError(f"geen passend bestand in release {tag} (gezocht: {wanted})")
            asset_name = str(asset.get("name") or "")
            method = pstate["method"]
            if method == "check":
                pstate["update_available"] = True
                pstate["available_asset"] = asset_name
                pstate.pop("last_error", None)
                logger(
                    f"{name}: nieuwe versie {tag} beschikbaar (nu {current or '?'}); "
                    f"bestand {asset_name} — niet automatisch geupload (methode check)"
                )
                continue
            if args.dry_run:
                upload_name = str(entry.get("upload_name") or asset_name)
                logger(f"{name}: zou uploaden {tag} -> {upload_name} ({method})")
                pstate["update_available"] = True
                continue
            if method == "pldmgr" and host and not tcp_port_open(host, int(config.get("pldmgr_port", 8084))):
                raise UploaderError(
                    f"Payload Manager niet bereikbaar op {host}:{config.get('pldmgr_port', 8084)}"
                )
            if method == "ftp" and host and not tcp_port_open(host, int(config["port"])):
                raise UploaderError(f"FTP niet bereikbaar op {host}:{config['port']}")
            safe_repo = re.sub(r"[^A-Za-z0-9._-]", "_", repo)
            safe_tag = re.sub(r"[^A-Za-z0-9._-]", "_", tag)
            cache_file = Path(config["cache_dir"]) / "payloads" / safe_repo / safe_tag / asset_name
            expected_digest = asset.get("digest")
            reusable = cache_file.exists() and not args.refresh
            if reusable and asset.get("size") is not None and cache_file.stat().st_size != int(asset["size"]):
                reusable = False
            if reusable and expected_digest:
                reusable = sha256_file(cache_file) == str(expected_digest).split(":", 1)[-1].lower()
            if not reusable:
                download_file(
                    str(asset["browser_download_url"]), cache_file,
                    config["timeout_seconds"], expected_digest,
                )
            digest = sha256_file(cache_file)
            upload_name = str(entry.get("upload_name") or asset_name)
            if method == "pldmgr":
                pldmgr_upload(config, host, upload_name, cache_file, logger)
            elif method == "ftp":
                item = {"name": upload_name, "path": cache_file, "sha256": digest,
                        "size": cache_file.stat().st_size, "source": asset_name}
                ftp_upload_files(config, host, [item], logger, entry.get("remote_dir"))
            elif method == "local":
                local_dir = str(config.get("local_dir") or "").strip()
                if not local_dir:
                    raise UploaderError('Geen "local_dir" ingesteld voor methode local')
                item = {"name": upload_name, "path": cache_file, "sha256": digest,
                        "size": cache_file.stat().st_size, "source": asset_name}
                local_upload_files(local_dir, [item], logger)
            else:
                raise UploaderError(f'onbekende methode "{method}"')
            pstate["version"] = tag
            pstate["sha256"] = digest
            pstate["asset"] = asset_name
            pstate["uploaded_at"] = now_iso()
            pstate["update_available"] = False
            pstate.pop("last_error", None)
            logger(f"{name}: bijgewerkt naar {tag} ({upload_name})")
        except UploaderError as exc:
            pstate["last_error"] = str(exc)
            latest = str(pstate.get("latest_version") or "")
            if latest and normalize_version(latest) != normalize_version(str(pstate.get("version") or "")):
                pstate["update_available"] = True
            logger(f"Fout bij {name}: {exc}")
            errors += 1
    return errors


def nx_pkg_state(host: str, port: int = 12800, timeout: float = 2.5) -> dict | None:
    """Lees de wachtrij van de nexHEN-pakketinstallatie (PS4, poort 12800)."""
    url = f"http://{host}:{int(port)}/state"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8", "replace"))
            return data if isinstance(data, dict) else None
    except (urllib.error.URLError, OSError, ValueError, socket.timeout):
        return None


def nx_pkg_add(host: str, target: str, port: int = 12800, timeout: float = 5.0) -> tuple[bool, str]:
    """Zet een lokaal .pkg-pad op de PS4 in de nexHEN-installatiewachtrij."""
    url = f"http://{host}:{int(port)}/add"
    request = urllib.request.Request(
        url, data=target.encode("utf-8"), method="POST",
        headers={"Content-Type": "text/plain"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return True, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", "replace")
        except Exception:
            pass
        if "already" in body.lower() or "queued" in body.lower():
            return True, body
        return False, f"HTTP {exc.code}: {body[:200]}".strip()
    except (urllib.error.URLError, OSError, socket.timeout) as exc:
        return False, str(exc)


def _install_target(entry: dict, config: dict) -> str:
    target = str(entry.get("install_path") or "").strip()
    if target:
        return target
    remote_dir = str(entry.get("remote_dir") or config.get("remote_dir") or "").strip()
    upload_name = str(entry.get("upload_name") or "").strip()
    if remote_dir and upload_name:
        return posixpath.join(ftp_normalize_dir(remote_dir), upload_name)
    return ""


def poll_installs(
    config: dict, state: dict, logger: Logger, host: str, platform: str,
    retry_errors: bool = False,
) -> int:
    """Werk PS4-pakketten bij die klaarstaan op de console en installeer ze via nexHEN."""
    payloads = config.get("payloads") or []
    if not isinstance(payloads, list):
        return 0
    payload_state = state.setdefault("payloads", {})
    errors = 0
    nx_port = int(config.get("nx_pkg_port", 12800))
    queue = None
    queue_loaded = False
    for entry in payloads:
        if not isinstance(entry, dict) or not entry.get("install"):
            continue
        repo = str(entry.get("repo") or "").strip()
        name = str(entry.get("name") or repo or "pakket")
        platforms = entry.get("platforms")
        if platforms:
            if isinstance(platforms, str):
                platforms = [platforms]
            if platform not in [str(p).lower() for p in platforms]:
                continue
        key = str(entry.get("id") or f"{repo}#{entry.get('upload_name') or entry.get('method') or 'default'}")
        pstate = payload_state.setdefault(key, {})
        version = str(pstate.get("version") or entry.get("installed_version") or "")
        if not version:
            continue
        if normalize_version(pstate.get("installed_version")) == normalize_version(version):
            if pstate.get("install_state") not in (None, "geïnstalleerd"):
                pstate["install_state"] = "geïnstalleerd"
                pstate.pop("install_error", None)
            continue
        target = _install_target(entry, config)
        if not target:
            pstate["install_state"] = "fout"
            pstate["install_error"] = "geen installatiepad bekend"
            errors += 1
            logger(f"Installatie {name}: geen installatiepad bekend")
            continue
        if not host or not tcp_port_open(host, nx_port, 1.0):
            new_state = f"wachten op PS4 (poort {nx_port} dicht)"
            if pstate.get("install_state") != new_state:
                logger(f"{name}: {new_state}")
            pstate["install_state"] = new_state
            continue
        if not queue_loaded:
            queue = nx_pkg_state(host, nx_port)
            queue_loaded = True
        if queue is None:
            new_state = f"wachten op PS4 (poort {nx_port})"
            if pstate.get("install_state") != new_state:
                logger(f"{name}: nexHEN-pakkettenlijst niet bereikbaar op {host}:{nx_port}")
            pstate["install_state"] = new_state
            continue
        item = None
        for candidate in queue.get("items") or []:
            if isinstance(candidate, dict) and str(candidate.get("target") or "") == target:
                item = candidate
        previous_state = pstate.get("install_state")
        if item:
            qstate = str(item.get("state") or "waiting")
            if qstate == "done":
                pstate["installed_version"] = version
                pstate["installed_at"] = now_iso()
                pstate["install_state"] = "geïnstalleerd"
                pstate.pop("install_error", None)
                pstate.pop("install_error_version", None)
                pstate["install_progress"] = 100
                logger(f"{name}: geïnstalleerd op de PS4 ({version})")
            elif qstate == "error":
                message = str(item.get("msg") or "onbekende fout")
                pstate["install_state"] = "fout"
                pstate["install_error"] = message
                pstate["install_error_version"] = version
                if previous_state != "fout" or pstate.get("install_error") != message:
                    logger(f"Installatie {name} mislukt: {message}")
                errors += 1
            else:
                pstate["install_state"] = qstate
                pstate["install_progress"] = item.get("pct")
                pstate.pop("install_error", None)
                if previous_state != qstate:
                    logger(f"{name}: {qstate} ({item.get('pct', 0)}%)")
            continue
        if (
            not retry_errors
            and pstate.get("install_state") == "fout"
            and pstate.get("install_error_version") == version
        ):
            continue
        ok, message = nx_pkg_add(host, target, nx_port)
        if ok:
            pstate["install_state"] = "in wachtrij"
            pstate["install_queued_at"] = now_iso()
            pstate.pop("install_error", None)
            pstate.pop("install_error_version", None)
            logger(f"{name}: in wachtrij gezet voor installatie ({version})")
        else:
            pstate["install_state"] = "fout"
            pstate["install_error"] = message
            pstate["install_error_version"] = version
            logger(f"Installatie {name}: {message}")
            errors += 1
    return errors


def tcp_port_open(host: str, port: int, timeout: float = 1.5) -> bool:
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def detect_platform(config: dict, host: str, logger: Logger) -> str:
    platform = str(config.get("platform") or "auto").lower()
    if platform in ("ps4", "ps5"):
        return platform
    if host and tcp_port_open(host, int(config.get("pldmgr_port", 8084))):
        logger("Console gedetecteerd: PS5 (Payload Manager op poort 8084)")
        return "ps5"
    if host and tcp_port_open(host, int(config["port"])):
        logger(f"Console gedetecteerd: PS4 (FTP op poort {config['port']})")
        return "ps4"
    fallback = str(config.get("platform_fallback") or "ps4").lower()
    return fallback if fallback in ("ps4", "ps5") else "ps5"


def sync_wizard(config: dict, state: dict, logger: Logger, args: argparse.Namespace) -> None:
    resolved = resolve_target(config, logger)
    tid = target_id(config, resolved)
    target_state = state["targets"].setdefault(tid, {"files": {}})
    target_state.setdefault("files", {})
    release = fetch_release(config, args.tag)
    tag = release["tag_name"]
    state["latest_tag"] = tag
    state["repo"] = config["repo"]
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
        return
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
        logger("Wizard-bestanden al up-to-date")
    current_names = {item["name"] for item in items}
    stale = sorted(set(target_state["files"].keys()) - current_names)
    if config.get("prune") and stale:
        if config["mode"] == "local":
            local_delete_files(resolved, stale, logger)
        else:
            ftp_delete_files(config, resolved, stale, logger)
        for name in stale:
            target_state["files"].pop(name, None)
    elif stale:
        logger(f"Oudere bestanden blijven staan op de console: {', '.join(stale)}")
    all_current = all(item["name"] in target_state["files"] for item in items)
    if all_current:
        target_state["synced_tag"] = tag
    target_state["last_check"] = now_iso()
    target_state["target"] = target_label(config, resolved)
    if to_upload:
        logger(
            f"Wizard klaar: {len(to_upload)} bestand(en) bijgewerkt naar {tag}, "
            f"{len(unchanged)} al actueel"
        )
    else:
        logger(f"Wizard klaar: up-to-date met {tag} ({len(unchanged)} bestanden)")


def acquire_file_lock(state_path: Path):
    lock_path = state_path.with_suffix(state_path.suffix + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = None
    try:
        fh = lock_path.open("a+b")
        fh.seek(0)
        fh.write(b" ")
        fh.flush()
        fh.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fh
    except OSError:
        if fh:
            try:
                fh.close()
            except OSError:
                pass
        return None


def release_file_lock(fh) -> None:
    if not fh:
        return
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass
    try:
        fh.close()
    except OSError:
        pass


def poll_installs_safe(
    config: dict, state_path: Path, logger: Logger, host: str | None = None,
    retry_errors: bool = False,
) -> int:
    """Snelle controle van de PS4-installatiewachtrij (met bestandslock)."""
    lock = acquire_file_lock(state_path)
    if lock is None:
        return 0
    try:
        state = load_state(state_path)
        if not host:
            try:
                host = resolve_host(config, logger)
            except UploaderError as exc:
                logger(f"Console niet gevonden: {exc}")
                host = str(config.get("host") or "").strip()
        platform = str(state.get("platform") or config.get("platform") or "auto").lower()
        if platform not in ("ps4", "ps5"):
            platform = detect_platform(config, host, logger)
            state["platform"] = platform
        errors = poll_installs(config, state, logger, host, platform, retry_errors=retry_errors)
        save_state(state_path, state)
        return errors
    finally:
        release_file_lock(lock)


def sync_once(config: dict, state_path: Path, logger: Logger, args: argparse.Namespace) -> int:
    lock = acquire_file_lock(state_path)
    if lock is None:
        logger("Vorige synchronisatie loopt nog; overgeslagen")
        return 0
    try:
        return _sync_once_unlocked(config, state_path, logger, args)
    finally:
        release_file_lock(lock)


def _sync_once_unlocked(config: dict, state_path: Path, logger: Logger, args: argparse.Namespace) -> int:
    state = load_state(state_path)
    state["last_check"] = now_iso()
    errors = 0
    first_error = None
    host = ""
    platform = ""
    if config.get("payloads"):
        try:
            host = resolve_host(config, logger)
        except UploaderError as exc:
            logger(f"Console niet gevonden: {exc}")
            host = str(config.get("host") or "").strip()
        platform = detect_platform(config, host, logger)
        state["platform"] = platform
        payload_errors = sync_payloads(config, state, logger, args, host, platform)
        errors += payload_errors
        if payload_errors:
            for info in (state.get("payloads") or {}).values():
                if info.get("last_error"):
                    first_error = info["last_error"]
                    break
        if not args.dry_run:
            save_state(state_path, state)
    if config.get("sync_wizard", True):
        try:
            sync_wizard(config, state, logger, args)
        except UploaderError as exc:
            logger(f"Wizard-sync fout: {exc}")
            errors += 1
            if first_error is None:
                first_error = str(exc)
        if not args.dry_run:
            save_state(state_path, state)
    if not args.dry_run and platform == "ps4":
        install_errors = poll_installs(
            config, state, logger, host, platform, retry_errors=bool(args.force)
        )
        if install_errors:
            errors += install_errors
            if first_error is None:
                for info in (state.get("payloads") or {}).values():
                    if info.get("install_error"):
                        first_error = info["install_error"]
                        break
    state["last_error"] = first_error
    if not args.dry_run:
        save_state(state_path, state)
    return 1 if errors else 0


def print_status(config: dict, state_path: Path) -> int:
    state = load_state(state_path)
    print(f"Repo: {config['repo']}")
    host_display = config.get('local_dir') if config['mode'] == 'local' else config.get('host')
    print(f"Wizard-modus: {config['mode']} -> {target_label(config, str(host_display))}")
    print(f"Laatste controle: {state.get('last_check', '-')}")
    print(f"Nieuwste geziene Wizard-release: {state.get('latest_tag', '-')}")
    print(f"Laatste fout: {state.get('last_error') or '-'}")
    payloads = state.get("payloads") or {}
    if payloads:
        print("Payloads op de console:")
        for key, info in payloads.items():
            current = info.get("version") or "?"
            latest = info.get("latest_version") or "?"
            flag = " -> update beschikbaar" if info.get("update_available") else ""
            print(f"  - {info.get('name') or key}: {current} (nieuwste {latest}){flag}")
            if info.get("last_error"):
                print(f"      fout: {info['last_error']}")
    targets = state.get("targets") or {}
    if not targets and not payloads:
        print("Nog geen uploads uitgevoerd.")
        return 0
    for tid, data in targets.items():
        files = data.get("files") or {}
        print(f"Wizard-doel: {data.get('target', tid)}")
        print(f"  In sync met: {data.get('synced_tag', '-')}")
        print(f"  Laatste upload: {data.get('last_sync', '-')}")
        print(f"  Bestanden: {len(files)}")
        for name in sorted(files):
            info = files[name]
            print(f"    - {name} ({info.get('size', '?')} bytes, tag {info.get('tag', '?')})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="PS4/PS5-uploader: houdt console-payloads en Wizard-release in sync met GitHub."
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
    parser.add_argument("--platform", choices=["auto", "ps4", "ps5"], help="Consoleplatform (standaard auto)")
    parser.add_argument("--host", help="IP-adres van de console (Payload Manager/FTP)")
    parser.add_argument("--port", type=int, help="FTP-poort (standaard 2121)")
    parser.add_argument("--remote-dir", help="Map op de PS4")
    parser.add_argument("--local-dir", help="Lokale doelmap (bij modus local)")
    parser.add_argument("--find-ps4", action="store_true", help="Zoek de console via het MAC-adres en toon het IP")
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
            print("Console niet gevonden in de ARP-tabel. Zorg dat hij aan staat en recent pingde.")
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
