#!/usr/bin/env python3
"""Holtenbronx PS4 Manager - automatisch bijwerken van PS4-homebrew en pakketten.

Draait als Windows-programma op de achtergrond: controleert periodiek GitHub,
uploadt nieuwe Wizard-bestanden en PS4-pakketten via FTP en zet nieuwe pakketten
automatisch in de nexHEN-installatiewachtrij (poort 12800).
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import ps4_uploader as up  # noqa: E402


class FileLogger(up.Logger):
    """Logger zonder stdout (werkt ook onder pythonw.exe)."""

    def __init__(self, log_file: Path):
        self.log_file = log_file
        if log_file:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            try:
                if log_file.exists() and log_file.stat().st_size > 1_000_000:
                    os.replace(log_file, log_file.with_suffix(log_file.suffix + ".1"))
            except OSError:
                pass

    def __call__(self, message: str) -> None:
        line = f"[{up.timestamp()}] {message}"
        if not self.log_file:
            return
        try:
            with self.log_file.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass


def make_args(config_path: Path) -> argparse.Namespace:
    return argparse.Namespace(
        config=str(config_path), once=True, watch=False, dry_run=False,
        force=False, refresh=False, tag=None, mode=None, platform=None,
        host=None, port=None, remote_dir=None, local_dir=None,
        find_ps4=False, status=False,
    )


class ManagerApp:
    def __init__(self, root: tk.Tk, config_path: Path):
        self.root = root
        self.config_path = config_path
        self.args = make_args(config_path)
        self.config, self.base = up.load_config(self.args)
        self.state_path = Path(self.config["state_file"])
        self.log_path = Path(self.config["log_file"])
        self.host = str(self.config.get("host") or "").strip()
        self.mac = str(self.config.get("mac") or "").strip()
        self.auto_discover = bool(self.config.get("auto_discover") and self.mac)
        self.console_online = False
        self.logger = FileLogger(self.log_path)
        self.stop_event = threading.Event()
        self.sync_requested = threading.Event()
        self.poll_requested = threading.Event()
        self.log_queue: queue.Queue[str] = queue.Queue()
        self.console_ports = {2121: False, 12800: False, 8084: False}
        self.syncing = False
        self.next_sync = 0.0
        self.last_sync_done: float | None = None
        self.auto_sync = tk.BooleanVar(value=True)
        self._auto_sync_enabled = True
        self.status_text = tk.StringVar(value="Starten...")
        self.console_text = tk.StringVar(value="Console controleren...")
        self.next_text = tk.StringVar(value="")
        self.log_pos = 0
        self.last_table_sig = ""
        self._worker = threading.Thread(target=self._worker_loop, daemon=True)

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._load_log_tail()
        self._worker.start()
        self.root.after(200, self._refresh_ui)

    def _build_ui(self) -> None:
        self.root.title("Holtenbronx PS4 Manager")
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        w = min(1040, max(860, sw - 120))
        h = min(760, max(600, sh - 160))
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.minsize(820, 560)

        style = ttk.Style(self.root)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass

        top = ttk.Frame(self.root, padding=(12, 10, 12, 6))
        top.pack(fill="x")

        title = ttk.Label(top, text="Holtenbronx PS4 Manager", font=("Segoe UI", 15, "bold"))
        title.pack(side="left")

        self.auto_check = ttk.Checkbutton(
            top, text="Automatisch bijwerken", variable=self.auto_sync,
            command=self._on_auto_toggle,
        )
        self.auto_check.pack(side="right")

        info = ttk.Frame(self.root, padding=(12, 0, 12, 8))
        info.pack(fill="x")
        ttk.Label(info, textvariable=self.console_text, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        row = ttk.Frame(info)
        row.pack(fill="x", pady=(4, 0))
        ttk.Label(row, textvariable=self.status_text).pack(side="left")
        ttk.Label(row, textvariable=self.next_text).pack(side="right")

        buttons = ttk.Frame(self.root, padding=(12, 0, 12, 8))
        buttons.pack(fill="x")
        self.sync_button = ttk.Button(buttons, text="Nu controleren && bijwerken", command=self._request_sync)
        self.sync_button.pack(side="left")
        self.install_button = ttk.Button(buttons, text="Installaties nu proberen", command=self._request_poll)
        self.install_button.pack(side="left", padx=(8, 0))
        ttk.Button(buttons, text="Log openen", command=self._open_log).pack(side="right")
        ttk.Button(buttons, text="Map openen", command=self._open_folder).pack(side="right", padx=(0, 8))

        paned = ttk.PanedWindow(self.root, orient="vertical")
        paned.pack(fill="both", expand=True, padx=12, pady=(0, 8))

        table_frame = ttk.Frame(paned)
        paned.add(table_frame, weight=3)
        columns = ("name", "version", "latest", "status")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", height=10)
        self.tree.heading("name", text="Onderdeel")
        self.tree.heading("version", text="Versie op PS4")
        self.tree.heading("latest", text="Nieuwste")
        self.tree.heading("status", text="Status")
        self.tree.column("name", width=245, anchor="w")
        self.tree.column("version", width=125, anchor="center")
        self.tree.column("latest", width=125, anchor="center")
        self.tree.column("status", width=330, anchor="w")
        vsb = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.tree.tag_configure("ok", foreground="#1e7a34")
        self.tree.tag_configure("warn", foreground="#a86400")
        self.tree.tag_configure("error", foreground="#b3261e")
        self.tree.tag_configure("busy", foreground="#1b5fa8")

        log_frame = ttk.LabelFrame(paned, text="Log", padding=6)
        paned.add(log_frame, weight=2)
        self.log_text = tk.Text(log_frame, height=10, wrap="word", state="disabled",
                                font=("Consolas", 9))
        lvsb = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=lvsb.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        lvsb.pack(side="right", fill="y")

        self.footer = ttk.Label(self.root, text=f"Config: {self.config_path}", padding=(12, 0, 12, 8))
        self.footer.pack(fill="x")

    def _load_log_tail(self) -> None:
        try:
            if self.log_path.exists():
                data = self.log_path.read_text(encoding="utf-8", errors="replace")
                lines = data.splitlines()[-250:]
                self._append_log("\n".join(lines) + ("\n" if lines else ""))
                self.log_pos = self.log_path.stat().st_size
        except OSError:
            pass

    def _append_log(self, text: str) -> None:
        if not text:
            return
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text)
        # houd het logvenster begrensd
        line_count = int(self.log_text.index("end-1c").split(".")[0])
        if line_count > 600:
            self.log_text.delete("1.0", f"{line_count - 500}.0")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _tail_log_file(self) -> None:
        try:
            if not self.log_path.exists():
                return
            size = self.log_path.stat().st_size
            if size < self.log_pos:
                self.log_pos = 0
                self.log_text.configure(state="normal")
                self.log_text.delete("1.0", "end")
                self.log_text.configure(state="disabled")
            if size > self.log_pos:
                with self.log_path.open("rb") as fh:
                    fh.seek(self.log_pos)
                    chunk = fh.read()
                self.log_pos = size
                self._append_log(chunk.decode("utf-8", "replace"))
        except OSError:
            pass

    def _request_sync(self) -> None:
        if self.syncing:
            return
        self.sync_requested.set()
        self.status_text.set("Controleren gevraagd...")
        self._worker_wakeup()

    def _request_poll(self) -> None:
        self.poll_requested.set()
        self.status_text.set("Installaties controleren...")
        self._worker_wakeup()

    def _worker_wakeup(self) -> None:
        # worker pollt stop_event elke seconde; voldoende voor GUI-acties
        pass

    def _on_auto_toggle(self) -> None:
        self._auto_sync_enabled = bool(self.auto_sync.get())
        if self._auto_sync_enabled and self.next_sync > time.time() + 60:
            self.next_sync = time.time()

    def _open_log(self) -> None:
        try:
            if self.log_path.exists():
                os.startfile(str(self.log_path))  # type: ignore[attr-defined]
            else:
                messagebox.showinfo("Log", "Er is nog geen logbestand.")
        except Exception as exc:
            messagebox.showerror("Log openen", str(exc))

    def _open_folder(self) -> None:
        try:
            os.startfile(str(self.base))  # type: ignore[attr-defined]
        except Exception as exc:
            messagebox.showerror("Map openen", str(exc))

    def _on_close(self) -> None:
        self.stop_event.set()
        self.root.destroy()

    def _worker_loop(self) -> None:
        next_poll = 0.0
        next_ports = 0.0
        next_discover = 0.0
        while not self.stop_event.is_set():
            now = time.time()
            # automatisch de PS4 zoeken via het MAC-adres (ook als het IP wijzigt)
            if self.auto_discover and now >= next_discover:
                try:
                    found = up.discover_ps4_by_mac(self.mac)
                except Exception:
                    found = None
                if found and found != self.host:
                    old = self.host
                    self.host = found
                    self.config["host"] = found
                    self.logger(
                        f"PS4 automatisch gevonden via MAC {self.mac}: {found}"
                        + (f" (was {old})" if old else "")
                    )
                    next_ports = 0.0
                    self.poll_requested.set()
                    if self._auto_sync_enabled:
                        self.next_sync = time.time()
                next_discover = time.time() + (5 if not self.console_online else 30)
            # poorten/console-status
            if now >= next_ports:
                old_ports = dict(self.console_ports)
                ports = {}
                for port in (2121, 12800, 8084):
                    ports[port] = bool(self.host and up.tcp_port_open(self.host, port, 0.45))
                self.console_ports = ports
                now_online = any(ports.values())
                if now_online and not self.console_online:
                    ftp = "open" if ports.get(2121) else "dicht"
                    pkg = "open" if ports.get(12800) else "dicht"
                    self.logger(
                        f"PS4 automatisch gekoppeld op {self.host} "
                        f"(FTP 2121 {ftp}, nexHEN-installer 12800 {pkg})"
                    )
                    self.poll_requested.set()
                    next_poll = 0.0
                    if self._auto_sync_enabled:
                        self.next_sync = time.time()
                elif ports.get(12800) and not old_ports.get(12800):
                    self.logger(f"nexHEN-pakketinstallatie gevonden op {self.host}:12800")
                    self.poll_requested.set()
                    next_poll = 0.0
                elif ports.get(2121) and not old_ports.get(2121):
                    self.logger(f"FTP-server van de PS4 gevonden op {self.host}:2121")
                    if self._auto_sync_enabled:
                        self.next_sync = time.time()
                elif self.console_online and not now_online:
                    self.logger("Verbinding met PS4 verbroken; automatisch opnieuw zoeken...")
                    next_discover = time.time()
                self.console_online = now_online
                next_ports = time.time() + 5
            # periodieke of handmatige sync
            due = self._auto_sync_enabled and now >= self.next_sync
            manual = self.sync_requested.is_set()
            if (due or manual) and not self.syncing:
                self.sync_requested.clear()
                self.syncing = True
                try:
                    self.logger("Handmatige controle gestart" if manual else "Automatische controle gestart")
                    errors = up.sync_once(self.config, self.state_path, self.logger, self.args)
                    if errors:
                        self.logger(f"Controle klaar met {errors} fout(en)")
                    else:
                        self.logger("Controle klaar: alles in orde")
                except Exception as exc:  # nooit de achtergrondthread laten stoppen
                    self.logger(f"Onverwachte fout tijdens synchroniseren: {exc}")
                finally:
                    self.syncing = False
                    self.last_sync_done = time.time()
                    self.next_sync = time.time() + max(1, int(self.config.get("interval_minutes", 15))) * 60
            # installatiewachtrij vaker controleren
            if now >= next_poll or self.poll_requested.is_set():
                retry = self.poll_requested.is_set()
                self.poll_requested.clear()
                if not self.syncing:
                    try:
                        up.poll_installs_safe(
                            self.config, self.state_path, self.logger,
                            host=self.host or None, retry_errors=retry,
                        )
                    except Exception as exc:
                        self.logger(f"Fout bij installaties controleren: {exc}")
                next_poll = time.time() + 4
            self.stop_event.wait(1)

    def _console_status(self) -> str:
        host = self.host or "(geen IP)"
        ftp_ps4 = self.console_ports.get(2121)
        pkg = self.console_ports.get(12800)
        pldmgr = self.console_ports.get(8084)
        if pldmgr:
            return f"PS5 automatisch gekoppeld op {host} — Payload Manager 8084 open"
        if ftp_ps4:
            extra = "nexHEN-installer 12800 open" if pkg else "installatiepoort 12800 dicht"
            return f"PS4 automatisch gekoppeld op {host} — FTP 2121 open · {extra}"
        if pkg:
            return f"Console automatisch gekoppeld op {host} — installer 12800 open, FTP 2121 dicht"
        return f"PS4 niet gevonden op {host} — automatisch zoeken via MAC..."

    def _payload_rows(self) -> list[tuple[str, str, str, str, str]]:
        state = up.load_state(self.state_path)
        platform = str(state.get("platform") or self.config.get("platform") or "ps4").lower()
        if platform not in ("ps4", "ps5"):
            platform = str(self.config.get("platform_fallback") or "ps4").lower()
        rows: list[tuple[str, str, str, str, str]] = []
        # Wizard
        synced = str(state.get("synced_tag") or "")
        latest_wiz = str(state.get("latest_tag") or "")
        wiz_error = ""
        for tdata in (state.get("targets") or {}).values():
            if isinstance(tdata, dict):
                synced = str(tdata.get("synced_tag") or synced)
                break
        if wiz_error:
            wiz_stat, wiz_tag = wiz_error, "error"
        elif not latest_wiz:
            wiz_stat, wiz_tag = "Nog niet gecontroleerd", "warn"
        elif synced and up.normalize_version(synced) == up.normalize_version(latest_wiz):
            wiz_stat, wiz_tag = "Up-to-date", "ok"
        else:
            wiz_stat, wiz_tag = f"Update naar {latest_wiz} beschikbaar", "warn"
        rows.append(("Holtenbronx Wizard", synced or "-", latest_wiz or "-", wiz_stat, wiz_tag))

        payload_state = state.get("payloads") or {}
        for entry in self.config.get("payloads") or []:
            if not isinstance(entry, dict):
                continue
            platforms = entry.get("platforms")
            if platforms:
                if isinstance(platforms, str):
                    platforms = [platforms]
                if platform not in [str(p).lower() for p in platforms]:
                    continue
            repo = str(entry.get("repo") or "")
            name = str(entry.get("name") or repo or "payload")
            key = str(entry.get("id") or f"{repo}#{entry.get('upload_name') or entry.get('method') or 'default'}")
            info = payload_state.get(key) or {}
            version = str(info.get("version") or entry.get("installed_version") or "")
            latest = str(info.get("latest_version") or "")
            status = ""
            tag = "warn"
            install = bool(entry.get("install"))
            if info.get("last_error"):
                status = f"Fout: {info['last_error']}"
                tag = "error"
            elif install:
                installed = str(info.get("installed_version") or "")
                same_version = bool(version) and up.normalize_version(installed) == up.normalize_version(version)
                istate = str(info.get("install_state") or "")
                if same_version:
                    status = "Geïnstalleerd op PS4"
                    tag = "ok"
                elif istate == "fout":
                    status = f"Installatie fout: {info.get('install_error') or 'onbekend'}"
                    tag = "error"
                elif istate in ("waiting", "installing", "in wachtrij", "uploading", "paused"):
                    pct = info.get("install_progress")
                    if istate == "in wachtrij":
                        status = "In wachtrij voor installatie"
                    elif istate == "waiting":
                        status = "Wacht in installatiewachtrij"
                    else:
                        status = f"Installeren... {pct}%" if pct is not None else "Installeren..."
                    tag = "busy"
                elif istate.startswith("wachten op PS4"):
                    status = f"Bestand op PS4; {istate}"
                    tag = "warn"
                elif version and latest and up.normalize_version(version) != up.normalize_version(latest):
                    status = f"Update {latest} beschikbaar"
                    tag = "warn"
                elif version:
                    status = "Klaar om te installeren (wacht op poort 12800)"
                    tag = "warn"
                else:
                    status = "Nog niet opgehaald"
            elif info.get("update_available"):
                asset = info.get("available_asset")
                status = f"Update beschikbaar ({asset})" if asset else "Update beschikbaar"
                if str(entry.get("method") or "").lower() == "check":
                    status = f"Nieuwe versie {latest} beschikbaar (handmatig)"
            elif version and latest and up.normalize_version(version) == up.normalize_version(latest):
                status = "Up-to-date"
                tag = "ok"
            elif not latest:
                status = "Nog niet gecontroleerd"
            rows.append((name, version or "-", latest or "-", status, tag))
        return rows

    def _refresh_ui(self) -> None:
        try:
            self._tail_log_file()
            self.console_text.set(self._console_status())
            if self.syncing:
                self.status_text.set("Bezig met controleren en bijwerken...")
                self.next_text.set("")
                self.sync_button.configure(state="disabled")
            else:
                self.sync_button.configure(state="normal")
                state = up.load_state(self.state_path)
                last = state.get("last_check") or "-"
                self.status_text.set(f"Laatste controle: {last}")
                if self._auto_sync_enabled and self.next_sync:
                    remaining = max(0, int(self.next_sync - time.time()))
                    minutes, seconds = divmod(remaining, 60)
                    self.next_text.set(f"Volgende automatische controle over {minutes:02d}:{seconds:02d}")
                elif self._auto_sync_enabled:
                    self.next_text.set("Volgende automatische controle: zo")
                else:
                    self.next_text.set("Automatisch bijwerken staat uit")
            rows = self._payload_rows()
            sig = json.dumps(rows, ensure_ascii=False)
            if sig != self.last_table_sig:
                self.last_table_sig = sig
                selected = self.tree.selection()
                for item in self.tree.get_children():
                    self.tree.delete(item)
                for name, version, latest, status, tag in rows:
                    self.tree.insert("", "end", values=(name, version, latest, status), tags=(tag,))
                for item in selected:
                    if self.tree.exists(item):
                        self.tree.selection_add(item)
        except Exception as exc:
            self.status_text.set(f"Fout in interface: {exc}")
        self.root.after(500, self._refresh_ui)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Holtenbronx PS4 Manager")
    parser.add_argument("--config", help="Pad naar ps4-uploader.json")
    ns = parser.parse_args(argv)
    config_path = Path(ns.config).expanduser() if ns.config else SCRIPT_DIR.parent / "ps4-uploader.json"
    config_path = config_path.resolve()
    if not config_path.exists():
        # na deploy staat ps4-uploader.json naast tools/
        alt = SCRIPT_DIR.parent / "ps4-uploader.json"
        if alt.exists():
            config_path = alt.resolve()
    root = tk.Tk()
    try:
        ManagerApp(root, config_path)
    except Exception as exc:
        root.withdraw()
        messagebox.showerror("Holtenbronx PS4 Manager", str(exc))
        return 1
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
