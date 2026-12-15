# -*- coding: utf-8 -*-
"""Automatische updates voor de Holtenbronx Wizard en de Aether-build.

De updatecontrole draait volledig op de achtergrond, zonder vensters die Kodi
kunnen blokkeren. Alleen bij een echte nieuwe versie wordt iets aangepast.
"""

import json
import os
import re
import shutil
import threading
import time
import urllib.request
import zipfile

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

import aether
import ai



def _resolve_temp():
    """Robuuste temp-map.

    Op de Xbox (Kodi 21/22) kan translatePath('special://temp') leeg of
    niet-bestaand teruggeven; dat leidt tot relatieve paden en "Errno 2".
    We vallen daarom terug op special://home/temp en  controleren dat de map
    echt bestaat en beschrijfbaar is.
    """
    candidates = [
        xbmcvfs.translatePath('special://temp'),
        os.path.join(xbmcvfs.translatePath('special://home'), 'temp'),
    ]
    for path in candidates:
        if not path:
            continue
        try:
            os.makedirs(path, exist_ok=True)
            probe = os.path.join(path, '.hbw_probe')
            with open(probe, 'w') as handle:
                handle.write('x')
            os.remove(probe)
            return path
        except Exception:
            continue
    # Uiterste val terug: de Kodi-home (bestaat altijd).
    return xbmcvfs.translatePath('special://home')
ADDON_ID = 'plugin.program.novawizard'
DEFAULT_BASE = 'https://holtenbronxnl.github.io/Holtenbronx-Wizard/kodi/'
RAW_BASE = 'https://raw.githubusercontent.com/HoltenbronxNL/Holtenbronx-Wizard/main/kodi/'
USER_AGENT = 'Holtenbronx-Wizard/1.4'
CHECK_INTERVAL = 6 * 3600
START_DELAY = 45 * 1000

ADDON_PATH = xbmcaddon.Addon(ADDON_ID).getAddonInfo('path')
TEMP = _resolve_temp()
USERDATA = xbmcvfs.translatePath('special://profile')
CONFIG_VERSION_FILE = os.path.join(USERDATA, 'aether-version.json')
AI_CONFIG_VERSION_FILE = os.path.join(USERDATA, 'ai-version.json')


def log(message):
    xbmc.log('[Holtenbronx Wizard] %s' % message, xbmc.LOGINFO)


def _setting(name, default=''):
    try:
        value = xbmcaddon.Addon(ADDON_ID).getSetting(name)
        return value if value != '' else default
    except Exception:
        return default


def _bool(name, default=True):
    value = _setting(name, '')
    if value == '':
        return default
    return value.lower() == 'true'


def base_url():
    url = _setting('update_base_url', DEFAULT_BASE).strip() or DEFAULT_BASE
    return url.rstrip('/') + '/'


def version_tuple(text):
    parts = []
    for part in str(text or '0').replace('-', '.').split('.'):
        digits = re.match(r'\d+', part)
        parts.append(int(digits.group(0)) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def newer(remote, current):
    return version_tuple(remote) > version_tuple(current)


def fetch(url, timeout=30):
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def fetch_text(url, timeout=30):
    return fetch(url, timeout).decode('utf-8', 'replace')


def fetch_feed(name):
    """Lees de updatefeed; val terug op raw.githubusercontent als Pages achterloopt."""
    primary = base_url()
    try:
        return fetch_text(primary + name)
    except Exception as exc:
        if primary.rstrip('/') != RAW_BASE.rstrip('/'):
            log('primaire feed %s faalde (%s); probeer raw-mirror' % (name, exc))
            return fetch_text(RAW_BASE + name)
        raise


def feed_texts(name):
    """Alle bruikbare feedvarianten (Pages en raw), zodat een oude Pages-cache
    geen nieuwe versie tegenhoudt."""
    bases = [base_url()]
    if bases[0].rstrip('/') != RAW_BASE.rstrip('/'):
        bases.append(RAW_BASE)
    results = []
    last_error = None
    for base in bases:
        try:
            results.append((base, fetch_text(base + name)))
        except Exception as exc:
            last_error = exc
            log('feed %s op %s faalde: %s' % (name, base, exc))
    if not results:
        raise ValueError('geen updatefeed beschikbaar: %s' % last_error)
    return results


def download(url, dest):
    tmp = dest + '.part'
    try:
        with open(tmp, 'wb') as handle:
            handle.write(fetch(url, timeout=180))
        if os.path.getsize(tmp) < 512:
            raise ValueError('download te klein: %s' % url)
        shutil.move(tmp, dest)
        return True
    except Exception as exc:
        log('download mislukt %s: %s' % (url, exc))
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False


def download_with_fallback(url, dest):
    if download(url, dest):
        return True
    mirror = url.replace(
        'holtenbronxnl.github.io/Holtenbronx-Wizard/',
        'raw.githubusercontent.com/HoltenbronxNL/Holtenbronx-Wizard/main/')
    if mirror != url:
        return download(mirror, dest)
    return False


def extract(zpath, stage):
    if os.path.isdir(stage):
        shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    with zipfile.ZipFile(zpath) as zf:
        zf.extractall(stage)
    return True


def installed_version():
    try:
        return xbmcaddon.Addon(ADDON_ID).getAddonInfo('version') or '0'
    except Exception:
        return '0'


def remote_wizard_version():
    versions = []
    for _base, text in feed_texts('addons.xml'):
        match = re.search(r'<addon id="%s"[^>]*version="([^"]+)"' % ADDON_ID, text)
        if match:
            versions.append(match.group(1))
    if not versions:
        raise ValueError('wizard ontbreekt in addons.xml')
    return max(versions, key=version_tuple)


def check_wizard(dry_run=False, current=None):
    """Controleer en installeer zo nodig een nieuwe wizard-versie."""
    remote = remote_wizard_version()
    current = current or installed_version()
    if not newer(remote, current):
        log('wizard is actueel (%s)' % current)
        return False

    log('wizard-update gevonden: %s -> %s%s' % (
        current, remote, ' (dry-run)' if dry_run else ''))
    if dry_run:
        return True

    url = base_url() + '%s/%s-%s.zip' % (ADDON_ID, ADDON_ID, remote)
    zpath = os.path.join(TEMP, 'holtenbronx-wizard-update.zip')
    if not download_with_fallback(url, zpath):
        return False

    stage = os.path.join(TEMP, 'holtenbronx-wizard-update')
    extract(zpath, stage)
    src = os.path.join(stage, ADDON_ID)
    if not os.path.isfile(os.path.join(src, 'addon.xml')):
        raise ValueError('update-zip bevat geen %s/addon.xml' % ADDON_ID)

    dst = os.path.join(aether.ADDONS, ADDON_ID)
    if os.path.isdir(dst):
        shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst)
    xbmc.executebuiltin('UpdateLocalAddons')
    _notify('Wizard bijgewerkt naar %s' % remote)
    return True


def _read_version(path):
    try:
        with open(path, encoding='utf-8') as handle:
            return json.load(handle).get('version', '0')
    except Exception:
        return '0'


def config_version():
    return _read_version(CONFIG_VERSION_FILE)


def ai_config_version():
    return _read_version(AI_CONFIG_VERSION_FILE)


def _check_config_feed(feed_name, version_file, restore_func, slug, label,
                       dry_run=False, current=None):
    candidates = []
    for _base, text in feed_texts(feed_name):
        try:
            candidates.append(json.loads(text))
        except Exception:
            pass
    if not candidates:
        raise ValueError('geen geldige %s gevonden' % feed_name)
    data = max(candidates, key=lambda item: version_tuple(item.get('version', '0')))
    remote = str(data['version'])
    current = current or _read_version(version_file)
    if not newer(remote, current):
        log('%s-instellingen zijn actueel (%s)' % (label, current))
        return False

    log('%s-update gevonden: %s -> %s%s' % (
        label, current, remote, ' (dry-run)' if dry_run else ''))
    if dry_run:
        return True

    zpath = os.path.join(TEMP, '%s-config-update.zip' % slug)
    if not download_with_fallback(data['url'], zpath):
        return False

    # Unpack direct uit temp: op de Xbox is de add-on-map soms niet
    # beschrijfbaar, en dan bestond het doelpad niet (Errno 2).
    restore_func(zpath=zpath)
    _notify('%s-instellingen bijgewerkt naar %s' % (label, remote))
    return True


def check_config(dry_run=False, current=None):
    """Controleer en installeer zo nodig nieuwe Aether-instellingen."""
    return _check_config_feed('aether.json', CONFIG_VERSION_FILE,
                              aether.restore, 'aether', 'Aether',
                              dry_run=dry_run, current=current)


def check_ai_config(dry_run=False, current=None):
    """Controleer en installeer zo nodig nieuwe AI Holtenbronx-instellingen."""
    return _check_config_feed('ai.json', AI_CONFIG_VERSION_FILE,
                              ai.restore, 'ai', 'AI Holtenbronx',
                              dry_run=dry_run, current=current)


def _active_skin():
    result = aether._rpc('Settings.GetSettingValue', {'setting': 'lookandfeel.skin'})
    return result.get('result', {}).get('value') or ''


def _notify(message):
    log(message)
    xbmcgui.Dialog().notification('Holtenbronx Wizard', message,
                                  xbmcgui.NOTIFICATION_INFO, 4000)


def update_once(dry_run=False):
    """Een controlecyclus. Bij dry_run verandert er niets."""
    updated = False
    ai_installed = (aether._known(ai.SKIN_ID)
                    and aether._on_disk(ai.SKIN_ID))
    aether_installed = (aether._known(aether.SKIN_ID)
                        and aether._on_disk(aether.SKIN_ID))

    if not ai_installed and not aether_installed:
        if _bool('ai_auto_install', True):
            if dry_run:
                log('AI Holtenbronx is nog niet geinstalleerd (dry-run)')
            else:
                log('AI Holtenbronx wordt automatisch geinstalleerd')
                ai.install(silent=True)
                updated = True
                if aether._known(ai.SKIN_ID):
                    if _bool('auto_restart', True):
                        _notify('AI Holtenbronx geinstalleerd; Kodi herstart om de skin te laden')
                        xbmc.sleep(3000)
                        aether.restart_kodi()
                        return updated
                else:
                    log('automatische installatie is niet volledig gelukt')
        elif _bool('auto_install', True):
            if dry_run:
                log('Aether is nog niet geinstalleerd (dry-run)')
            else:
                log('Aether wordt automatisch geinstalleerd')
                aether.install(silent=True)
                updated = True
                if aether._known(aether.SKIN_ID):
                    if _bool('auto_restart', True):
                        _notify('Build geinstalleerd; Kodi herstart om de skin te laden')
                        xbmc.sleep(3000)
                        aether.restart_kodi()
                        return updated
                else:
                    log('automatische installatie is niet volledig gelukt')

    if not _bool('auto_update', True):
        return updated

    try:
        if check_wizard(dry_run=dry_run):
            updated = True
    except Exception as exc:
        log('wizard-updatecontrole mislukt: %s' % exc)

    active = _active_skin()
    try:
        if active == ai.SKIN_ID:
            if check_ai_config(dry_run=dry_run):
                updated = True
        elif active == aether.SKIN_ID:
            if check_config(dry_run=dry_run):
                updated = True
    except Exception as exc:
        log('build-updatecontrole mislukt: %s' % exc)
    return updated

def _loop():
    # Wacht tot Kodi volledig is opgestart; voorkomt een vastlopend startscherm.
    xbmc.sleep(START_DELAY)
    monitor = xbmc.Monitor()
    while not monitor.abortRequested():
        try:
            update_once()
        except Exception as exc:
            log('onverwachte updatefout: %s' % exc)
        if monitor.waitForAbort(CHECK_INTERVAL):
            break
    log('update-service gestopt')


def start():
    thread = threading.Thread(target=_loop, name='holtenbronx-updater')
    thread.daemon = True
    thread.start()
    log('update-service gestart (elke %d uur, eerste check over %d seconden)' % (
        CHECK_INTERVAL // 3600, START_DELAY // 1000))
