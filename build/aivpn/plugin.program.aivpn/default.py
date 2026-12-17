# -*- coding: utf-8 -*-
"""AI VPN - gratis OpenVPN (VPN Gate) eenvoudig bedienen vanuit Kodi.

Werkt op Windows met de officiele OpenVPN-client (OpenVPN GUI +
OpenVPNServiceInteractive). De add-on schrijft een .ovpn-profiel naar
%USERPROFILE%\\OpenVPN\\config, start OpenVPN GUI en controleert via het
OpenVPN-logbestand of de tunnel echt werkt.
"""

import base64
import csv
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

ADDON = xbmcaddon.Addon()
ADDON_ID = 'plugin.program.aivpn'
ADDON_NAME = ADDON.getAddonInfo('name') or 'AI VPN'
ICON = ADDON.getAddonInfo('icon') or 'DefaultNetwork.png'
PROFILE_DIR = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
CACHE_FILE = os.path.join(PROFILE_DIR, 'servers.json')
STATE_FILE = os.path.join(PROFILE_DIR, 'state.json')

HANDLE = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].lstrip('-').isdigit() else -1
PARAMS = dict(urllib.parse.parse_qsl(sys.argv[2].lstrip('?'))) if len(sys.argv) > 2 and sys.argv[2] else {}

VPN_GATE_API = 'https://www.vpngate.net/api/iphone/'
OPENVPN_DOWNLOAD = 'https://swupdate.openvpn.org/community/releases/OpenVPN-2.6.15-I001-amd64.msi'
PROFILE_NAME = 'ai-holtenbronx'
CREATE_NO_WINDOW = 0x08000000 if os.name == 'nt' else 0

def _is_uwp():
    """True op Kodi UWP / Xbox (Windows Store-app)."""
    for cond in ('System.Platform.UWP', 'System.Platform.Xbox'):
        try:
            if xbmc.getCondVisibility(cond):
                return True
        except Exception:
            pass
    try:
        for special in ('special://xbmc', 'special://home'):
            path = xbmcvfs.translatePath(special) or ''
            if 'WindowsApps' in path:
                return True
    except Exception:
        pass
    return False


IS_UWP = _is_uwp()

COUNTRY_NL = {
    'Japan': 'Japan',
    'Korea, Republic of': 'Zuid-Korea',
    'Korea Republic of': 'Zuid-Korea',
    'Russian Federation': 'Rusland',
    'United States': 'Verenigde Staten',
    'United Kingdom': 'Verenigd Koninkrijk',
    'Netherlands': 'Nederland',
    'Germany': 'Duitsland',
    'France': 'Frankrijk',
    'Canada': 'Canada',
    'India': 'India',
    'Thailand': 'Thailand',
    'Vietnam': 'Vietnam',
    'Romania': 'Roemenie',
    'Mexico': 'Mexico',
    'Taiwan': 'Taiwan',
    'Hong Kong': 'Hongkong',
    'Lithuania': 'Litouwen',
}


def _log(message, level=xbmc.LOGINFO):
    try:
        xbmc.log('[AI VPN] %s' % message, level)
    except Exception:
        pass


def _notify(message, icon=xbmcgui.NOTIFICATION_INFO, time_ms=4000):
    try:
        xbmcgui.Dialog().notification(ADDON_NAME, message, icon, time_ms)
    except Exception:
        pass


def _url(**params):
    return 'plugin://%s/?%s' % (ADDON_ID, urllib.parse.urlencode(params))


def _ensure_dir(path):
    if path and not os.path.isdir(path):
        try:
            os.makedirs(path)
            return True
        except Exception:
            return False
    return True


def _openvpn_gui():
    if os.name != 'nt':
        return None
    candidates = [
        r'C:\Program Files\OpenVPN\bin\openvpn-gui.exe',
        r'C:\Program Files (x86)\OpenVPN\bin\openvpn-gui.exe',
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    import shutil
    return shutil.which('openvpn-gui.exe')


def _ovpn_paths():
    home = os.path.expanduser('~')
    config_dir = os.path.join(home, 'OpenVPN', 'config')
    log_dir = os.path.join(home, 'OpenVPN', 'log')
    if os.name == 'nt':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\OpenVPN-GUI') as key:
                try:
                    value, _t = winreg.QueryValueEx(key, 'config_dir')
                    if value:
                        config_dir = os.path.expandvars(str(value))
                except Exception:
                    pass
                try:
                    value, _t = winreg.QueryValueEx(key, 'log_dir')
                    if value:
                        log_dir = os.path.expandvars(str(value))
                except Exception:
                    pass
        except Exception:
            pass
    return config_dir, log_dir


def _config_file():
    config_dir, _logdir = _ovpn_paths()
    return os.path.join(config_dir, PROFILE_NAME + '.ovpn')


def _log_file():
    _cfgdir, log_dir = _ovpn_paths()
    return os.path.join(log_dir, PROFILE_NAME + '.log')


def _read_log():
    path = _log_file()
    try:
        with open(path, encoding='utf-8', errors='replace') as handle:
            return handle.read()
    except Exception:
        return ''


def _openvpn_running():
    if os.name != 'nt':
        return True
    try:
        result = subprocess.run(
            ['tasklist', '/FI', 'IMAGENAME eq openvpn.exe', '/NH'],
            capture_output=True, text=True, timeout=6,
            creationflags=CREATE_NO_WINDOW)
        return 'openvpn.exe' in (result.stdout or '').lower()
    except Exception:
        return False


def _run_hidden(args, timeout=15):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                              creationflags=CREATE_NO_WINDOW)
    except Exception as exc:
        _log('subprocess fout: %s' % exc)
        return None


def _status():
    """Geeft (verbonden, info) terug zonder netwerkverkeer."""
    if not _openvpn_gui():
        return False, {'reason': 'missing'}
    text = _read_log()
    if not text:
        return False, {}
    states = re.findall(r'>STATE:(\d+),([A-Z_]+)(?:,([^\r\n]*))?', text)
    if not states:
        return False, {}
    _ts, state, rest = states[-1]
    if state != 'CONNECTED':
        return False, {'state': state}
    if not _openvpn_running():
        return False, {'state': 'EXITING'}
    fields = (rest or '').split(',')
    if len(fields) >= 3 and fields[0] == 'SUCCESS':
        vpn_ip = fields[1]
        remote = fields[2]
        return True, {'vpn_ip': vpn_ip, 'remote': remote}
    return True, {}


def _get_public_ip(timeout=10):
    if os.name == 'nt' and not IS_UWP:
        curl = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'),
                            'System32', 'curl.exe')
        if not os.path.isfile(curl):
            curl = 'curl.exe'
        for url in ('http://api.ipify.org', 'https://api.ipify.org'):
            res = _run_hidden([curl, '-4', '-s', '-L', '--max-time', str(timeout), url],
                              timeout=timeout + 3)
            if res and res.returncode == 0:
                ip = (res.stdout or '').strip()
                if re.fullmatch(r'(?:\d{1,3}\.){3}\d{1,3}', ip):
                    return ip
    try:
        req = urllib.request.Request('http://api.ipify.org',
                                     headers={'User-Agent': 'AI-Holtenbronx-VPN/1.0'})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ip = resp.read().decode('ascii', 'ignore').strip()
            if re.fullmatch(r'(?:\d{1,3}\.){3}\d{1,3}', ip):
                return ip
    except Exception:
        pass
    return None


def _parse_servers(raw):
    lines = [line for line in raw.splitlines() if line and not line.startswith('*')]
    if len(lines) < 2:
        return []
    servers = []
    for line in lines[1:]:
        cols = line.split(',')
        if len(cols) < 15 or not cols[14]:
            continue
        try:
            score = int(cols[2]) if cols[2].lstrip('-').isdigit() else 0
        except Exception:
            score = 0
        try:
            ping = int(cols[3]) if cols[3].lstrip('-').isdigit() else 0
        except Exception:
            ping = 0
        try:
            cfg = base64.b64decode(cols[14]).decode('utf-8', 'replace')
        except Exception:
            continue
        if 'remote ' not in cfg:
            continue
        servers.append({
            'host': cols[0],
            'ip': cols[1],
            'score': score,
            'ping': ping,
            'speed': cols[4] if cols[4].isdigit() else '0',
            'country': cols[5],
            'cc': cols[6],
            'sessions': cols[7],
            'config': cfg,
        })
    servers.sort(key=lambda s: (s['score'], -s['ping']), reverse=True)
    return servers


def _load_cache():
    try:
        with open(CACHE_FILE, encoding='utf-8') as handle:
            data = json.load(handle)
        servers = data.get('servers') if isinstance(data, dict) else data
        age = time.time() - float(data.get('time', 0)) if isinstance(data, dict) else 10**9
        if isinstance(servers, list) and servers:
            return servers, age
    except Exception:
        pass
    return [], 10**9


def _fetch_servers(force=False, max_age=600):
    servers, age = _load_cache()
    if servers and not force and age < max_age:
        return servers
    try:
        req = urllib.request.Request(
            VPN_GATE_API, headers={'User-Agent': 'AI-Holtenbronx-VPN/1.0'})
        with urllib.request.urlopen(req, timeout=25) as resp:
            raw = resp.read().decode('utf-8', 'replace')
        fresh = _parse_servers(raw)
        if fresh:
            _ensure_dir(PROFILE_DIR)
            try:
                with open(CACHE_FILE, 'w', encoding='utf-8') as handle:
                    json.dump({'time': time.time(), 'servers': fresh}, handle)
            except Exception:
                pass
            return fresh
    except Exception as exc:
        _log('VPN Gate lijst ophalen mislukt: %s' % exc, xbmc.LOGWARNING)
    return servers


def _prepare_config(raw_config):
    text = raw_config.replace('\r\n', '\n').replace('\r', '\n')
    lines = text.split('\n')
    # Verwijder eventuele oude toevoegingen zodat hergebruik schoon blijft.
    skip_prefixes = (
        'windows-driver ', 'pull-filter ignore "dhcp-option"',
        'dhcp-option dns ', 'route-metric ',
    )
    lines = [line for line in lines if not line.strip().lower().startswith(skip_prefixes)]
    extra = [
        'windows-driver wintun',
        'pull-filter ignore "dhcp-option"',
        'dhcp-option DNS 1.1.1.1',
        'dhcp-option DNS 8.8.8.8',
        'route-metric 100',
    ]
    return '\n'.join(lines + extra) + '\n'


def _disconnect(silent=True, wait=True):
    gui = _openvpn_gui()
    if not gui:
        return False
    _run_hidden([gui, '--command', 'disconnect', PROFILE_NAME], timeout=10)
    if wait:
        time.sleep(1.8)
    _run_hidden([gui, '--command', 'exit'], timeout=10)
    if wait:
        time.sleep(1.0)
    return True


def _cleanup_before_connect():
    gui = _openvpn_gui()
    if not gui:
        return
    _run_hidden([gui, '--command', 'disconnect', PROFILE_NAME], timeout=8)
    time.sleep(1.2)
    _run_hidden([gui, '--command', 'exit'], timeout=8)
    time.sleep(1.0)


def _test_tunnel(baseline, progress=None, cancel_check=None):
    """Wacht tot internet via de tunnel werkt en het IP echt veranderd is."""
    deadline = time.time() + 16
    last = None
    while time.time() < deadline:
        if cancel_check and cancel_check():
            return None
        ip = _get_public_ip(timeout=6)
        if ip:
            last = ip
            if not baseline or ip != baseline:
                return ip
        if progress:
            progress()
        time.sleep(1.5)
    return None if not last or (baseline and last == baseline) else last


def _connect_server(server, baseline, progress_cb=None):
    """Poging tot verbinden met 1 server; geeft (ok, resultaat) terug."""
    cfg_path = _config_file()
    log_path = _log_file()
    _ensure_dir(os.path.dirname(cfg_path))
    _ensure_dir(os.path.dirname(log_path))
    try:
        with open(cfg_path, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(_prepare_config(server['config']))
    except Exception as exc:
        return False, 'config schrijven mislukt: %s' % exc
    if os.path.isfile(log_path):
        try:
            os.remove(log_path)
        except Exception:
            pass
    gui = _openvpn_gui()
    if not gui:
        return False, 'OpenVPN GUI niet gevonden'
    try:
        subprocess.Popen([gui, '--connect', PROFILE_NAME],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=CREATE_NO_WINDOW)
    except Exception as exc:
        return False, 'OpenVPN starten mislukt: %s' % exc
    start = time.time()
    connected = False
    while time.time() - start < 19:
        if progress_cb:
            progress_cb()
        text = _read_log()
        if 'AUTH_FAILED' in text:
            return False, 'AUTH_FAILED'
        if 'CONNECTED,SUCCESS' in text and 'Initialization Sequence Completed' in text:
            connected = True
            break
        if text and ('Exiting due to fatal error' in text or 'Exiting due' in text):
            return False, 'OpenVPN fout'
        time.sleep(0.5)
    if not connected:
        return False, 'time-out'
    if progress_cb:
        progress_cb()
    ip = _test_tunnel(baseline, progress=progress_cb,
                      cancel_check=None)
    if not ip:
        return False, 'tunnel geen internet'
    state = {
        'host': server.get('host'),
        'country': server.get('country'),
        'cc': server.get('cc'),
        'ip': ip,
        'time': time.time(),
    }
    _ensure_dir(PROFILE_DIR)
    try:
        with open(STATE_FILE, 'w', encoding='utf-8') as handle:
            json.dump(state, handle)
    except Exception:
        pass
    return True, {'ip': ip, 'server': server}


def _sorted_candidates(servers):
    servers = [s for s in servers if s.get('config')]
    servers.sort(key=lambda s: (s['score'], -s['ping']), reverse=True)
    # Eerst laatst werkende server proberen.
    try:
        with open(STATE_FILE, encoding='utf-8') as handle:
            last_host = json.load(handle).get('host')
        if last_host:
            servers.sort(key=lambda s: 0 if s.get('host') == last_host else 1)
    except Exception:
        pass
    return servers


def _connect_best(country=None, host=None):
    if not _openvpn_gui():
        show_install_info()
        return False
    dialog = xbmcgui.DialogProgress()
    dialog.create(ADDON_NAME, 'VPN-servers ophalen...')
    ok = False
    try:
        servers = _fetch_servers()
        if not servers:
            dialog.close()
            xbmcgui.Dialog().ok(ADDON_NAME, 'Geen VPN-servers gevonden.',
                                'Controleer je internetverbinding en probeer het opnieuw.')
            return False
        if host:
            candidates = [s for s in servers if s.get('host') == host]
        else:
            candidates = list(servers)
            if country:
                candidates = [s for s in candidates if s.get('cc') == country]
        candidates = _sorted_candidates(candidates)
        if not candidates:
            dialog.close()
            xbmcgui.Dialog().ok(ADDON_NAME, 'Geen servers voor deze keuze gevonden.')
            return False
        # Maximaal 5 pogingen; quality filter: score > 0.
        candidates = [s for s in candidates if s.get('score', 0) > 0][:5] or candidates[:5]
        baseline = _get_public_ip(timeout=8)
        _log('basis-IP: %s; %d kandidaten' % (baseline, len(candidates)))
        for index, server in enumerate(candidates, 1):
            if dialog.iscanceled():
                break
            label = _country_name(server.get('country'), server.get('cc'))
            hostname = server.get('host', '?')
            dialog.update(10 + int(index * 15),
                          'Verbinden (%d/%d): %s (%s)' % (index, len(candidates), hostname, label))
            _log('poging %d/%d: %s %s' % (index, len(candidates), hostname, server.get('ip')))
            _cleanup_before_connect()
            start_time = {'value': time.time()}

            def _cb():
                elapsed = int(time.time() - start_time['value'])
                dialog.update(min(85, 20 + elapsed * 4),
                              'Verbinden (%d/%d): %s (%s)' % (index, len(candidates), hostname, label))

            ok, result = _connect_server(server, baseline, progress_cb=_cb)
            if ok:
                ip = result['ip']
                _log('verbonden met %s via %s (%s)' % (hostname, label, ip))
                dialog.close()
                _notify('Verbonden: %s\nIP: %s' % (label, ip), time_ms=6000)
                return True
            _log('poging %s mislukt: %s' % (hostname, result))
            _disconnect(silent=True, wait=True)
        dialog.close()
        xbmcgui.Dialog().ok(ADDON_NAME,
                            'Geen werkende gratis VPN-server gevonden.',
                            'Probeer het later opnieuw of kies een ander land.')
        return False
    except Exception as exc:
        _log('connect fout: %s' % exc, xbmc.LOGERROR)
        try:
            dialog.close()
        except Exception:
            pass
        xbmcgui.Dialog().ok(ADDON_NAME, 'Fout bij verbinden:', str(exc))
        return False
    finally:
        try:
            if dialog.iscanceled():
                pass
        except Exception:
            pass


def _country_name(name, code=None):
    if name in COUNTRY_NL:
        return COUNTRY_NL[name]
    if name:
        return name
    return code or '?'


def _do_disconnect():
    if IS_UWP:
        _notify('AI VPN gebruikt OpenVPN op Windows (niet beschikbaar op Xbox)',
                xbmcgui.NOTIFICATION_INFO)
        return
    if _disconnect(silent=True, wait=True):
        _notify('VPN-verbinding verbroken')
    else:
        _notify('OpenVPN is niet geïnstalleerd', xbmcgui.NOTIFICATION_WARNING)


def _do_ip():
    ip = _get_public_ip(timeout=10)
    if ip:
        xbmcgui.Dialog().ok(ADDON_NAME, 'Je huidige publieke IP-adres:', ip)
    else:
        xbmcgui.Dialog().ok(ADDON_NAME, 'Kon je IP-adres niet ophalen.')


def show_install_info():
    if IS_UWP:
        xbmcgui.Dialog().ok(
            ADDON_NAME,
            'AI VPN werkt op Windows met OpenVPN.',
            'Op Xbox/Xbox Series is de OpenVPN-client niet beschikbaar; de '
            'add-on toont hier wel je publieke IP-adres.')
        return
    gui = _openvpn_gui()
    if gui:
        xbmcgui.Dialog().ok(
            ADDON_NAME,
            'OpenVPN is geïnstalleerd:',
            gui,
            'De add-on gebruikt OpenVPN GUI en de interactieve service.')
        return
    if os.name != 'nt':
        xbmcgui.Dialog().ok(ADDON_NAME,
                            'AI VPN gebruikt de officiële OpenVPN-client.',
                            'Installeer OpenVPN (openvpn.net) en probeer opnieuw.')
        return
    if not xbmcgui.Dialog().yesno(
            ADDON_NAME,
            'OpenVPN is nog niet geïnstalleerd.',
            'Nu de officiële OpenVPN-client (open source) downloaden en installeren?',
            'Er kan een Windows-beheerder/UAC-melding verschijnen.'):
        return
    dialog = xbmcgui.DialogProgress()
    dialog.create(ADDON_NAME, 'OpenVPN downloaden...')
    msi = os.path.join(PROFILE_DIR, 'OpenVPN-2.6.15-I001-amd64.msi')
    _ensure_dir(PROFILE_DIR)
    try:
        req = urllib.request.Request(
            OPENVPN_DOWNLOAD, headers={'User-Agent': 'AI-Holtenbronx-VPN/1.0'})
        with urllib.request.urlopen(req, timeout=180) as resp, open(msi, 'wb') as out:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out.write(chunk)
        dialog.update(60, 'OpenVPN installeren...')
        cmd = (
            "Start-Process -FilePath 'msiexec.exe' "
            "-ArgumentList '/i \"%s\" /qn /norestart ADDLOCAL=ALL' "
            "-Verb RunAs -Wait" % msi.replace("'", "''")
        )
        subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                        '-Command', cmd], timeout=240, creationflags=CREATE_NO_WINDOW)
        dialog.close()
        if _openvpn_gui():
            _notify('OpenVPN geïnstalleerd')
        else:
            xbmcgui.Dialog().ok(ADDON_NAME, 'Installatie voltooid; herstart Kodi als OpenVPN niet verschijnt.')
    except Exception as exc:
        try:
            dialog.close()
        except Exception:
            pass
        xbmcgui.Dialog().ok(ADDON_NAME, 'Installeren mislukt:', str(exc))


def _add_item(label, url, icon='DefaultAddonProgram.png', folder=True, label2='', enabled=True):
    li = xbmcgui.ListItem(label=label, label2=label2)
    try:
        li.setArt({'icon': icon, 'thumb': icon})
    except Exception:
        pass
    if not enabled:
        try:
            li.setProperty('IsDisabled', 'true')
        except Exception:
            pass
    xbmcplugin.addDirectoryItem(HANDLE, url, li, isFolder=folder)


def _show_main():
    if IS_UWP:
        _add_item('Status: Xbox (AI VPN gebruikt OpenVPN op Windows)',
                  _url(action='status'), ICON, folder=False)
        _add_item('Mijn IP-adres', _url(action='ip'), 'DefaultNetwork.png',
                  folder=False)
        _add_item('Uitleg AI VPN op Xbox', _url(action='info'), ICON,
                  folder=False)
        _add_item('Vernieuwen', _url(action='refresh'), 'DefaultRefresh.png',
                  folder=False)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=True, cacheToDisc=False)
        return
    connected, info = _status()
    if connected:
        status_label = 'Status: Verbonden'
        status2 = 'IP in tunnel: %s' % (info.get('vpn_ip') or '?')
    else:
        status_label = 'Status: Niet verbonden'
        status2 = ''
    _add_item(status_label, _url(action='status'), ICON, folder=False, label2=status2)
    _add_item('Verbinden - snelste gratis server', _url(action='connect_best'),
              'DefaultNetwork.png', folder=False)
    _add_item('Land / server kiezen', _url(action='countries'),
              'DefaultLocation.png', folder=True)
    _add_item('Verbinding verbreken', _url(action='disconnect'),
              'DefaultNetwork.png', folder=False, enabled=connected)
    _add_item('Mijn IP-adres', _url(action='ip'), 'DefaultNetwork.png', folder=False)
    if _openvpn_gui():
        _add_item('OpenVPN-client info', _url(action='info'), ICON, folder=False)
    else:
        _add_item('OpenVPN installeren (Windows)', _url(action='install'), ICON, folder=False)
    _add_item('Vernieuwen', _url(action='refresh'), 'DefaultRefresh.png', folder=False)
    xbmcplugin.endOfDirectory(HANDLE, succeeded=True, cacheToDisc=False)


def _show_countries():
    servers = _fetch_servers()
    if not servers:
        xbmcgui.Dialog().ok(ADDON_NAME, 'Geen servers gevonden.')
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False, cacheToDisc=False)
        return
    groups = {}
    for s in servers:
        groups.setdefault(s.get('cc') or '??', []).append(s)
    entries = []
    for cc, lst in groups.items():
        lst = sorted(lst, key=lambda s: (s.get('score', 0), -s.get('ping', 0)), reverse=True)
        entries.append((lst[0].get('score', 0), cc, lst[0].get('country'), len(lst)))
    entries.sort(reverse=True)
    for _score, cc, country, count in entries:
        label = '%s (%d server%s)' % (_country_name(country, cc), count, '' if count == 1 else 's')
        _add_item(label, _url(action='servers', cc=cc), 'DefaultCountry.png', folder=True)
    xbmcplugin.endOfDirectory(HANDLE, succeeded=True, cacheToDisc=False)


def _show_servers(cc):
    servers = [s for s in _fetch_servers() if (s.get('cc') or '??') == cc]
    servers = _sorted_candidates(servers)
    if not servers:
        xbmcgui.Dialog().ok(ADDON_NAME, 'Geen servers voor dit land gevonden.')
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False, cacheToDisc=False)
        return
    country = _country_name(servers[0].get('country'), cc)
    _add_item('Snelste server in %s (automatisch)' % country,
              _url(action='connect_best', country=cc), 'DefaultNetwork.png', folder=False)
    for s in servers[:25]:
        host = s.get('host') or s.get('ip') or '?'
        ping = s.get('ping', 0)
        label = '%s — %s' % (host, country)
        label2 = 'ping %d ms  •  score %d  •  %s sessies' % (
            ping, s.get('score', 0), s.get('sessions', '?'))
        _add_item(label, _url(action='connect', host=host), 'DefaultNetwork.png',
                  folder=False, label2=label2)
    xbmcplugin.endOfDirectory(HANDLE, succeeded=True, cacheToDisc=False)


def _show_status():
    if IS_UWP:
        xbmcgui.Dialog().ok(
            ADDON_NAME,
            'AI VPN gebruikt OpenVPN op Windows.',
            'Op Xbox/Xbox Series kun je AI VPN gebruiken via je router of een '
            'Xbox-VPN-app. Onder "Mijn IP-adres" zie je je huidige IP.')
        return
    connected, info = _status()
    if not _openvpn_gui():
        xbmcgui.Dialog().ok(ADDON_NAME, 'OpenVPN is niet geïnstalleerd.')
        return
    if connected:
        xbmcgui.Dialog().ok(
            ADDON_NAME,
            'VPN is verbonden.',
            'Tunnel-IP: %s' % (info.get('vpn_ip') or '?'),
            'Server: %s' % (info.get('remote') or '?'))
    else:
        xbmcgui.Dialog().ok(ADDON_NAME, 'VPN is niet verbonden.')


def _finish_action():
    if HANDLE >= 0:
        try:
            xbmcplugin.endOfDirectory(HANDLE, succeeded=False, cacheToDisc=False)
        except Exception:
            pass
    try:
        xbmc.executebuiltin('Container.Refresh')
    except Exception:
        pass


def main():
    action = PARAMS.get('action')
    if not action or action == 'refresh':
        _show_main()
        return
    if IS_UWP and action in ('connect_best', 'connect', 'disconnect',
                             'countries', 'servers'):
        show_install_info()
        _finish_action()
        return
    if action == 'countries':
        _show_countries()
        return
    if action == 'servers':
        _show_servers(PARAMS.get('cc', '??'))
        return
    if action == 'connect_best':
        _connect_best(country=PARAMS.get('country') or None)
        _finish_action()
        return
    if action == 'connect':
        host = PARAMS.get('host')
        _connect_best(host=host)
        _finish_action()
        return
    if action == 'disconnect':
        _do_disconnect()
        _finish_action()
        return
    if action == 'ip':
        _do_ip()
        _finish_action()
        return
    if action == 'status':
        _show_status()
        _finish_action()
        return
    if action == 'info':
        show_install_info()
        _finish_action()
        return
    if action == 'install':
        show_install_info()
        _finish_action()
        return
    _show_main()


if __name__ == '__main__':
    main()
