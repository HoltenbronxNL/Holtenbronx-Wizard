# -*- coding: utf-8 -*-
"""Installatie van de AI Holtenbronx-build (skin Arctic Zephyr Martian).

Werkt op Kodi 22 (Piers, skin 4.1.13) en Kodi 21.2 (Omega, skin 3.20.13).
De wizard kiest automatisch de juiste manifesten en Kodi-mirror (piers of
omega). Daarna worden de Nederlandse build-instellingen, menu's en widgets
toegepast.
Er worden geen zenders, streams of accountgegevens meegeleverd.
"""

import hashlib
import json
import os
import re
import shutil
import time
import zipfile

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

import aether


SKIN_ID = 'skin.arctic.zephyr.martian'
CONFIG_ZIP = 'ai-config.zip'
BUILD_NAME = 'AI Holtenbronx'
USER_AGENT = 'Holtenbronx-Wizard/1.6'

MIRROR_BASE = 'https://mirrors.kodi.tv/addons/piers/'
MIRROR_BASE_21 = 'https://mirrors.kodi.tv/addons/omega/'
_FALLBACKS = {
    'https://holtenbronxnl.github.io/Holtenbronx-Wizard/':
        'https://raw.githubusercontent.com/HoltenbronxNL/Holtenbronx-Wizard/main/',
    'https://holtenbronxnl.github.io/xstraem/':
        'https://raw.githubusercontent.com/HoltenbronxNL/xstraem/main/',
}

# Eigen pakketten die niet in de Kodi-mirror staan.
EXTRA_PACKAGES = [
    ('plugin.video.nosnieuws', '1.0.0', {
        'all': 'https://holtenbronxnl.github.io/Holtenbronx-Wizard/kodi/'
               'plugin.video.nosnieuws/plugin.video.nosnieuws-1.0.0.zip',
    }),
    ('plugin.video.xstraem', '3.7.0', {
        'all': 'https://holtenbronxnl.github.io/Holtenbronx-Wizard/kodi/'
               'plugin.video.xstraem/plugin.video.xstraem-3.7.0.zip',
    }),
    ('repository.xstraem', '1.0.0', {
        'all': 'https://holtenbronxnl.github.io/xstraem/kodi/'
               'repository.xstraem/repository.xstraem-1.0.0.zip',
    }),
]

# Pakketten die in de wizard-zip zitten en zo offline kunnen worden geinstalleerd.
LOCAL_PACKAGES = {'plugin.video.nosnieuws': 'plugin.video.nosnieuws-1.0.0.zip'}

BINARY_ADDONS = (
    'inputstream.adaptive', 'inputstream.ffmpegdirect', 'inputstream.rtmp',
    'pvr.iptvsimple', 'pvr.plutotv',
)

MANIFEST = os.path.join(aether.ADDON_PATH, 'resources', 'lib', 'ai_manifest.json')
MANIFEST_21 = os.path.join(aether.ADDON_PATH, 'resources', 'lib',
                            'ai_manifest_21.json')


def _known(addon_id=SKIN_ID):
    """True als de add-on bij Kodi bekend is (database)."""
    return aether._known(addon_id)


PACKAGES = []
NEEDED = ()
MIRROR = MIRROR_BASE
KODI_MAJOR = 22
MANIFEST_PATH = MANIFEST


def _kodi_major():
    """Bepaal de draaiende Kodi-versie (21.x = Omega, 22.x = Piers)."""
    label = ''
    try:
        label = xbmc.getInfoLabel('System.BuildVersion') or ''
    except Exception:
        pass
    match = re.match(r'\s*(\d+)', str(label))
    if match:
        return 21 if int(match.group(1)) <= 21 else 22
    return 22


def _forced_major():
    """Lees een vaste Kodi-doelvariant (bijv. 21) uit resources/kodi_target.txt."""
    path = os.path.join(aether.ADDON_PATH, 'resources', 'kodi_target.txt')
    try:
        with open(path, encoding='utf-8') as handle:
            text = handle.read().strip().lower()
        if text.startswith('21') or text == 'omega':
            return 21
        if text.startswith('22') or text == 'piers':
            return 22
    except Exception:
        pass
    return None


def target_label(major=None):
    major = KODI_MAJOR if major is None else int(major)
    if major <= 21:
        try:
            label = xbmc.getInfoLabel('System.BuildVersion') or ''
            match = re.match(r'\s*(\d+\.\d+)', str(label))
            if match:
                return 'Kodi %s (Omega)' % match.group(1)
        except Exception:
            pass
        return 'Kodi 21 (Omega)'
    return 'Kodi 22'


def _load_manifest(major=None):
    """Laad het manifest voor de actieve Kodi-versie (of een geforceerde)."""
    global PACKAGES, NEEDED, MIRROR, KODI_MAJOR, MANIFEST_PATH
    if major is None:
        major = _forced_major() or _kodi_major()
    else:
        major = int(major)
    KODI_MAJOR = 21 if major <= 21 else 22
    MANIFEST_PATH = MANIFEST_21 if KODI_MAJOR == 21 else MANIFEST
    MIRROR = MIRROR_BASE_21 if KODI_MAJOR == 21 else MIRROR_BASE
    packages = []
    try:
        with open(MANIFEST_PATH, encoding='utf-8') as handle:
            data = json.load(handle)
        for item in data.get('packages', []):
            packages.append((item['id'], item.get('version', ''),
                             item.get('paths', {})))
    except Exception as exc:
        xbmc.log('[Holtenbronx Wizard] %s niet leesbaar: %s'
                 % (os.path.basename(MANIFEST_PATH), exc), xbmc.LOGERROR)
    packages.extend(EXTRA_PACKAGES)
    PACKAGES = packages
    NEEDED = tuple(addon_id for addon_id, _ver, _paths in PACKAGES)
    try:
        xbmc.log('[Holtenbronx Wizard] AI-doel: %s (%d pakketten)'
                 % (target_label(), len(PACKAGES)), xbmc.LOGINFO)
    except Exception:
        pass
    return PACKAGES


def select_target(target=None):
    """Kies expliciet een Kodi-doel (21/22) of automatische detectie."""
    if target is None or str(target).strip() == '':
        return _load_manifest()
    text = str(target).strip().lower()
    if text.startswith('21') or text == 'omega':
        return _load_manifest(21)
    if text.startswith('22') or text == 'piers':
        return _load_manifest(22)
    return _load_manifest()


_load_manifest()


def _platform_key():
    """Bepaal de platformmap op de Kodi-mirror (bv. windows-x86_64).

    Op Windows/Xbox niet platform.machine() gebruiken: op Kodi's Windows-Python
    (zeker UWP/Xbox) valt platform.uname() terug op subprocess (_winapi),
    waardoor de installatie stopt met "module '_winapi' has no attribute
    'CreateProcess'". We lezen daarom alleen de omgevingsvariabelen.
    """
    is_nt = (os.name == 'nt'
             or xbmc.getCondVisibility('System.Platform.Windows')
             or xbmc.getCondVisibility('System.Platform.UWP'))
    if is_nt:
        arch = (os.environ.get('PROCESSOR_ARCHITECTURE')
                or os.environ.get('PROCESSOR_ARCHITEW6432')
                or '').lower()
        if 'arm' in arch or 'aarch64' in arch:
            return 'windows-arm64'
        if arch in ('x86', 'i386', 'i686'):
            return 'windows-i686'
        return 'windows-x86_64'
    import platform

    machine = (platform.machine() or '').lower()
    is_arm = (machine in ('aarch64', 'arm64') or 'arm' in machine)
    if xbmc.getCondVisibility('System.Platform.Android'):
        return 'android-aarch64' if machine in ('aarch64', 'arm64') else 'android-armv7'
    if xbmc.getCondVisibility('System.Platform.OSX'):
        return 'osx-arm64' if is_arm else 'osx-x86_64'
    return None


def _package_url(paths):
    key = _platform_key()
    rel = paths.get(key) if key else None
    if not rel:
        rel = paths.get('all')
    if not rel:
        return None
    if rel.startswith('http://') or rel.startswith('https://'):
        return rel
    return MIRROR + rel


def _quiet_download(url, dest):
    quiet = aether.QUIET
    aether.QUIET = True
    try:
        return aether._download(url, dest)
    finally:
        aether.QUIET = quiet


def _download_with_fallback(url, dest):
    quiet = aether.QUIET
    if _quiet_download(url, dest):
        return True
    for primary, fallback in _FALLBACKS.items():
        if url.startswith(primary):
            alt = fallback + url[len(primary):]
            if alt != url and _quiet_download(alt, dest):
                return True
    if not quiet:
        aether._error_box('Holtenbronx Wizard',
                          'Downloaden mislukt:\n%s' % url)
    return False


def _install_package(addon_id, url, local_path=None):
    """Download een pakket en plaats het rechtstreeks in de add-ons-map."""
    if local_path and os.path.isfile(local_path):
        zpath = local_path
    else:
        zpath = os.path.join(aether.TEMP, '%s_%d.zip' % (addon_id, os.getpid()))
        if not _download_with_fallback(url, zpath):
            return False

    digest = hashlib.md5(addon_id.encode()).hexdigest()[:8]
    stage = os.path.join(aether.TEMP, 'ai_pkg_%s_%d' % (digest, os.getpid()))
    shutil.rmtree(stage, ignore_errors=True)
    if not aether._extract(zpath, stage):
        return False

    src = os.path.join(stage, addon_id)
    if not os.path.isfile(os.path.join(src, 'addon.xml')):
        found = None
        for root, _dirs, files in os.walk(stage):
            if 'addon.xml' in files:
                found = root
                break
        if not found:
            aether._error_box('Holtenbronx Wizard',
                              'Pakket %s heeft geen addon.xml.' % addon_id)
            return False
        src = found

    dst = os.path.join(aether.ADDONS, addon_id)
    if os.path.isdir(dst):
        shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst, dirs_exist_ok=True)
    shutil.rmtree(stage, ignore_errors=True)
    if not local_path:
        try:
            os.remove(zpath)
        except OSError:
            pass
    return aether._wait_known(addon_id)


def _installed_version(addon_id):
    result = aether._rpc('Addons.GetAddonDetails',
                         {'addonid': addon_id, 'properties': ['version']})
    addon = result.get('result', {}).get('addon') or {}
    return addon.get('version') or ''


def _install_addon(addon_id, version, paths, force=False):
    # Xbox/UWP laadt binaire add-ons (DLL\'s) alleen uit het Kodi-app-pakket.
    # Een losse Windows-zip in special://home/addons overschrijft of breekt de
    # ingebouwde versie; daarom slaan we die op UWP/Xbox over en verwijderen we
    # een eerdere (mogelijk kapotte) kopie.
    if aether.is_uwp() and addon_id in BINARY_ADDONS:
        dst = os.path.join(aether.ADDONS, addon_id)
        if os.path.isdir(dst):
            shutil.rmtree(dst, ignore_errors=True)
            xbmc.log('[Holtenbronx Wizard] UWP: oude %s verwijderd' % addon_id,
                     xbmc.LOGINFO)
        xbmc.executebuiltin('UpdateLocalAddons')
        xbmc.sleep(300)
        if aether._known(addon_id):
            aether._enable(addon_id)
        xbmc.log('[Holtenbronx Wizard] UWP: %s gebruikt ingebouwde versie'
                 % addon_id, xbmc.LOGINFO)
        return True
    if not force and aether._on_disk(addon_id):
        current = _installed_version(addon_id)
        same_version = (not version or not current or current == version)
        if same_version and aether._known(addon_id):
            aether._enable(addon_id)
            return True
        if same_version:
            xbmc.executebuiltin('UpdateLocalAddons')
            if aether._wait_known(addon_id, tries=20):
                aether._enable(addon_id)
                return True
    url = _package_url(paths)
    local_name = LOCAL_PACKAGES.get(addon_id)
    local_path = None
    if local_name:
        candidate = os.path.join(aether.ADDON_PATH, 'resources', local_name)
        if os.path.isfile(candidate):
            local_path = candidate
    if not url and not local_path:
        xbmc.log('[Holtenbronx Wizard] geen download voor %s op dit platform; '
                 'overgeslagen' % addon_id, xbmc.LOGWARNING)
        return True
    if not _install_package(addon_id, url, local_path=local_path):
        return False
    aether._enable(addon_id)
    return True


def _remove_vpn():
    """Verwijder de oude AI VPN-add-on en data (VPN is uit de build gehaald)."""
    removed = False
    paths = [
        os.path.join(aether.ADDONS, 'plugin.program.aivpn'),
        os.path.join(aether.USERDATA, 'addon_data', 'plugin.program.aivpn'),
    ]
    for path in paths:
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
            removed = True
    if removed:
        xbmc.executebuiltin('UpdateLocalAddons')
        xbmc.log('[Holtenbronx Wizard] oude AI VPN verwijderd', xbmc.LOGINFO)


def _remove_german_news():
    """Verwijder oude Duitse nieuws-add-ons (voortaan NOS Nieuws)."""
    removed = False
    for addon_id in ('plugin.video.ardaktuell',
                     'plugin.video.ardmediathek_de',
                     'plugin.video.sportschau'):
        for path in (os.path.join(aether.ADDONS, addon_id),
                     os.path.join(aether.USERDATA, 'addon_data', addon_id)):
            if os.path.isdir(path):
                shutil.rmtree(path, ignore_errors=True)
                removed = True
    if removed:
        xbmc.executebuiltin('UpdateLocalAddons')
        xbmc.log('[Holtenbronx Wizard] oude Duitse nieuws-add-ons verwijderd',
                 xbmc.LOGINFO)


def _patch_addons():
    """Kleine compatibiliteitspatches voor add-ons die op Python 3.14 breken."""
    patched = 0

    # TVOKids gebruikt HTMLParser().unescape; verwijderd in Python 3.9+.
    tvokids = os.path.join(aether.ADDONS, 'plugin.video.tvokids',
                           'resources', 'lib', 'scraper.py')
    if os.path.isfile(tvokids):
        try:
            with open(tvokids, encoding='utf-8') as handle:
                text = handle.read()
            if 'html.parser.HTMLParser().unescape' in text:
                text = text.replace('html.parser.HTMLParser().unescape',
                                    'html.unescape')
                with open(tvokids, 'w', encoding='utf-8', newline='\n') as handle:
                    handle.write(text)
                patched += 1
        except Exception as exc:
            xbmc.log('[Holtenbronx Wizard] tvokids patch fout: %s' % exc,
                     xbmc.LOGWARNING)

    # Mixcloud gebruikt xbmc.translatePath; verwijderd in Kodi 22.
    mixcloud = os.path.join(aether.ADDONS, 'plugin.audio.mixcloud', 'lib')
    if os.path.isdir(mixcloud):
        for name in os.listdir(mixcloud):
            if not name.endswith('.py'):
                continue
            path = os.path.join(mixcloud, name)
            try:
                with open(path, encoding='utf-8') as handle:
                    text = handle.read()
                if 'xbmc.translatePath' not in text:
                    continue
                if 'import xbmcvfs' not in text:
                    text = 'import xbmcvfs\n' + text
                text = text.replace('xbmc.translatePath', 'xbmcvfs.translatePath')
                with open(path, 'w', encoding='utf-8', newline='\n') as handle:
                    handle.write(text)
                patched += 1
            except Exception as exc:
                xbmc.log('[Holtenbronx Wizard] mixcloud patch fout: %s' % exc,
                         xbmc.LOGWARNING)
    # Xstraem: toon fouten als melding i.p.v. een modal popup (vooral bij widgets).
    xstraem = os.path.join(aether.ADDONS, 'plugin.video.xstraem', 'default.py')
    if os.path.isfile(xstraem):
        try:
            with open(xstraem, encoding='utf-8') as handle:
                text = handle.read().replace('\r\n', '\n')
            old = ("        if 'timed out' in txt or '10060' in txt or "
                   "'URLError' in type(e).__name__ or 'urlopen' in txt:\n"
                   "            xbmcgui.Dialog().ok('Xstraem', 'Je provider reageert niet.\\n\\n"
                   "Meestal is dit een tijdelijke blokkade of storing '\n"
                   "                                'bij de provider. Probeer het later opnieuw, "
                   "of zet een VPN aan.')\n"
                   "        else:\n"
                   "            xbmcgui.Dialog().ok('Xstraem', 'Er ging iets mis:\\n%s\\n\\n"
                   "Probeer Extra\\'s > \"Cache vernieuwen\".' % e)")
            new = ("        if 'timed out' in txt or '10060' in txt or "
                   "'URLError' in type(e).__name__ or 'urlopen' in txt:\n"
                   "            notify('Provider reageert niet (tijdelijk). "
                   "Zet eventueel een VPN aan.', 5000)\n"
                   "        else:\n"
                   "            notify('Fout: %s' % e, 5000)\n"
                   "        try:\n"
                   "            if HANDLE >= 0:\n"
                   "                xbmcplugin.endOfDirectory(HANDLE, succeeded=True)\n"
                   "        except Exception:\n"
                   "            pass")
            if old in text:
                text = text.replace(old, new)
                with open(xstraem, 'w', encoding='utf-8', newline='\n') as handle:
                    handle.write(text)
                patched += 1
        except Exception as exc:
            xbmc.log('[Holtenbronx Wizard] xstraem patch fout: %s' % exc,
                     xbmc.LOGWARNING)

    # PBS Kids / TVOKids: ongeldige escape in regex (SyntaxWarning op Python 3.14).
    for addon_id in ('plugin.video.pbskids', 'plugin.video.tvokids'):
        default_py = os.path.join(aether.ADDONS, addon_id, 'default.py')
        if os.path.isfile(default_py):
            try:
                with open(default_py, encoding='utf-8') as handle:
                    text = handle.read()
                if 'plugin\\://' in text:
                    text = text.replace('plugin\\://', 'plugin://')
                    with open(default_py, 'w', encoding='utf-8', newline='\n') as handle:
                        handle.write(text)
                    patched += 1
            except Exception as exc:
                xbmc.log('[Holtenbronx Wizard] %s patch fout: %s' % (addon_id, exc),
                         xbmc.LOGWARNING)

    # LookMovieTomb: ongeldige escape-sequenties in regex (SyntaxWarning).
    lookmovie = os.path.join(aether.ADDONS, 'plugin.video.lookmovietomb',
                             'serverHTTP.py')
    if os.path.isfile(lookmovie):
        try:
            with open(lookmovie, encoding='utf-8') as handle:
                text = handle.read().replace('\r\n', '\n')
            old1 = "'Range\\:\\s+bytes\\=(\\d+)\\-'"
            old2 = "'Range\\:\\s+bytes\\=\\d+\\-(\\d+)'"
            changed = False
            if old1 in text:
                text = text.replace(old1, "r'Range:\\s+bytes=(\\d+)-'")
                changed = True
            if old2 in text:
                text = text.replace(old2, "r'Range:\\s+bytes=\\d+-(\\d+)'")
                changed = True
            if changed:
                with open(lookmovie, 'w', encoding='utf-8', newline='\n') as handle:
                    handle.write(text)
                patched += 1
        except Exception as exc:
            xbmc.log('[Holtenbronx Wizard] lookmovietomb patch fout: %s' % exc,
                     xbmc.LOGWARNING)

    if patched:
        xbmc.log('[Holtenbronx Wizard] %d add-on patch(es) toegepast' % patched,
                 xbmc.LOGINFO)
    return patched


def _apply_config(zpath=None):
    """Kopieer de AI-build-instellingen naar het Kodi-profiel."""
    if not zpath:
        zpath = os.path.join(aether.ADDON_PATH, 'resources', CONFIG_ZIP)
    if not os.path.isfile(zpath):
        aether._error_box('Holtenbronx Wizard',
                          'Het build-pakket ontbreekt (%s).' % CONFIG_ZIP)
        return False

    stage = os.path.join(aether.TEMP, 'ai_config_%d' % os.getpid())
    shutil.rmtree(stage, ignore_errors=True)
    if not aether._extract(zpath, stage):
        return False

    copied = 0
    for root, _dirs, files in os.walk(stage):
        for name in files:
            src = os.path.join(root, name)
            rel = os.path.relpath(src, stage)
            dst = os.path.join(aether.USERDATA, rel)
            parent = os.path.dirname(dst)
            if parent and not os.path.isdir(parent):
                os.makedirs(parent)
            try:
                shutil.copyfile(src, dst)
                copied += 1
            except Exception as exc:
                aether._error_box('Holtenbronx Wizard',
                                  'Kopieeren mislukt (%s):\n%s' % (rel, exc))
                shutil.rmtree(stage, ignore_errors=True)
                return False
    shutil.rmtree(stage, ignore_errors=True)
    # Laat Skin Shortcuts de menu's opnieuw opbouwen (oud .hash-bestand weg).
    ss_data = os.path.join(aether.USERDATA, 'addon_data', 'script.skinshortcuts')
    if os.path.isdir(ss_data):
        for name in os.listdir(ss_data):
            if not name.startswith(SKIN_ID + '.'):
                continue
            if (name.endswith('.hash') or name.endswith('.hashes')
                    or name.endswith('.userdata.json.bak')):
                try:
                    os.remove(os.path.join(ss_data, name))
                except OSError:
                    pass
    return copied > 0


def _write_version_variant():
    """Leg vast voor welke Kodi-versie deze build is geinstalleerd."""
    path = os.path.join(aether.USERDATA, 'ai-version.json')
    try:
        data = {}
        if os.path.isfile(path):
            with open(path, encoding='utf-8') as handle:
                data = json.load(handle)
        data['kodi'] = '21.2' if KODI_MAJOR == 21 else '22'
        data['manifest'] = os.path.basename(MANIFEST_PATH)
        with open(path, 'w', encoding='utf-8') as handle:
            json.dump(data, handle)
    except Exception as exc:
        xbmc.log('[Holtenbronx Wizard] ai-version.json bijwerken mislukt: %s'
                 % exc, xbmc.LOGWARNING)


def _set_weather():
    aether._rpc('Settings.SetSettingValue',
                {'setting': 'weather.addon', 'value': 'weather.openmeteo'})


def _lock_path():
    return os.path.join(aether.TEMP, 'ai_install.lock')


def _acquire_lock(timeout=300):
    """Voorkom dat twee installaties tegelijk lopen (bijv. auto + handmatig)."""
    try:
        os.makedirs(aether.TEMP, exist_ok=True)
    except Exception:
        pass
    path = _lock_path()
    deadline = time.time() + timeout
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return True
        except OSError:
            try:
                if time.time() - os.path.getmtime(path) > 900:
                    os.remove(path)
                    continue
            except OSError:
                pass
            if time.time() > deadline:
                return False
            xbmc.sleep(1000)


def _release_lock():
    try:
        os.remove(_lock_path())
    except OSError:
        pass


def install(silent=False, force=False, target=None):
    """Volledige installatie met vergrendeling tegen gelijktijdige runs."""
    if not _acquire_lock():
        xbmc.log('[Holtenbronx Wizard] andere installatie duurt te lang; '
                 'nieuwe poging gestart', xbmc.LOGWARNING)
        try:
            os.remove(_lock_path())
        except OSError:
            pass
        if not _acquire_lock(timeout=60):
            if not silent:
                aether._error_box('Holtenbronx Wizard',
                                  'Er loopt al een installatie.')
            return
    try:
        _install_impl(silent=silent, force=force, target=target)
    finally:
        _release_lock()


def _install_impl(silent=False, force=False, target=None):
    """Volledige installatie: skin, add-ons, Xstraem en Nederlandse instellingen."""
    select_target(target)
    variant = target_label()
    aether.QUIET = bool(silent)

    for folder in (aether.TEMP, aether.ADDONS, aether.USERDATA):
        aether._ensure_dir(folder)

    if not silent:
        if not xbmcgui.Dialog().yesno(
                'Holtenbronx Wizard',
                '%s-build installeren (%s)?' % (BUILD_NAME, variant),
                'Skin Arctic Zephyr Martian, alle add-ons, Xstraem en de '
                'Nederlandse menu\'s en widgets worden geplaatst.'):
            aether.QUIET = False
            return

    progress = (xbmcgui.DialogProgressBG() if silent
                else xbmcgui.DialogProgress())
    progress.create('Holtenbronx Wizard', 'Voorbereiden...')

    try:
        progress.update(5, 'Add-ons installeren...')
        total = len(PACKAGES)
        for index, (addon_id, version, paths) in enumerate(PACKAGES, 1):
            pct = 5 + int(index * 65.0 / max(total, 1))
            progress.update(pct, 'Installeren: %s' % addon_id)
            if not silent and progress.iscanceled():
                progress.close()
                aether.QUIET = False
                return
            if not _install_addon(addon_id, version, paths, force=force):
                progress.close()
                aether._error_box(
                    'Holtenbronx Wizard',
                    'Add-on %s kon niet worden geinstalleerd.' % addon_id,
                    'Controleer je internetverbinding en probeer het opnieuw.')
                aether.QUIET = False
                return

        progress.update(68, 'Compatibiliteitspatches toepassen...')
        _patch_addons()
        _remove_vpn()
        _remove_german_news()

        progress.update(72, 'Build-instellingen toepassen...')
        if not _apply_config():
            progress.close()
            aether.QUIET = False
            return
        _write_version_variant()

        progress.update(84, 'Weer en add-ons instellen...')
        _set_weather()

        progress.update(90, 'Add-ons inschakelen...')
        for addon_id in NEEDED:
            aether._enable(addon_id)

        progress.update(95, 'Skin activeren...')
        result = aether._rpc('Settings.SetSettingValue',
                             {'setting': 'lookandfeel.skin', 'value': SKIN_ID})
        if aether._error(result):
            progress.close()
            aether._error_box('Holtenbronx Wizard',
                              'De skin is geinstalleerd maar kon niet worden '
                              'geactiveerd.', aether._error(result))
            aether.QUIET = False
            return

        progress.close()
        aether._reload_skin()
        if silent:
            return
        if xbmcgui.Dialog().yesno('Holtenbronx Wizard',
                                  '%s-build staat klaar.' % BUILD_NAME,
                                  'Kodi nu herstarten om alles netjes te laden?'):
            aether.restart_kodi()
    except Exception as exc:
        try:
            progress.close()
        except Exception:
            pass
        import traceback
        xbmc.log('[Holtenbronx Wizard] AI-installatiefout: %s\n%s'
                 % (exc, traceback.format_exc()), xbmc.LOGERROR)
        aether._error_box('Holtenbronx Wizard',
                          'Onverwachte fout tijdens de installatie:\n%s' % exc)
    finally:
        aether.QUIET = False


def restore(zpath=None):
    """Alleen de AI-menu's, widgets en huidige skin opnieuw toepassen."""
    if not aether._known(SKIN_ID):
        aether._error_box('Holtenbronx Wizard',
                          'De AI Holtenbronx-build is nog niet geinstalleerd.',
                          'Kies eerst: AI Holtenbronx-build installeren.')
        return
    if not _apply_config(zpath=zpath):
        return
    aether._rpc('Settings.SetSettingValue',
                {'setting': 'lookandfeel.skin', 'value': SKIN_ID})
    aether._reload_skin()
    xbmcgui.Dialog().notification('Holtenbronx Wizard',
                                  'Menu en instellingen hersteld',
                                  xbmcgui.NOTIFICATION_INFO, 4000)


def _backup_build():
    """Maak een kleine back-up van alleen de build-instellingen (geen accounts)."""
    import datetime

    folder = xbmcvfs.translatePath('special://home/backups/holtenbronx')
    if not aether._ensure_dir(folder):
        raise RuntimeError('back-upmap kon niet worden aangemaakt: %s' % folder)
    name = 'ai-backup-%s.zip' % datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    zpath = os.path.join(folder, name)
    roots = (
        os.path.join(aether.USERDATA, 'addon_data', SKIN_ID),
        os.path.join(aether.USERDATA, 'addon_data', 'script.skinshortcuts'),
        os.path.join(aether.USERDATA, 'addon_data', 'plugin.video.xstraem'),
        os.path.join(aether.USERDATA, 'addon_data', 'plugin.program.aivpn'),
    )
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as zf:
        for root in roots:
            if not os.path.isdir(root):
                continue
            for path, _dirs, files in os.walk(root):
                for filename in files:
                    full = os.path.join(path, filename)
                    arc = os.path.relpath(full, aether.USERDATA).replace(os.sep, '/')
                    zf.write(full, arc)
    return zpath


def fresh_install(silent=False, target=None):
    """Verwijder alleen de AI-build en installeer die daarna volledig opnieuw.

    Xstraem-accounts, je mediabibliotheek en bronnen blijven behouden.
    """
    select_target(target)
    effective_target = KODI_MAJOR
    if not silent:
        choice = xbmcgui.Dialog().yesno(
            'Holtenbronx Wizard - Fresh install',
            'De AI Holtenbronx-build wordt eerst verwijderd en daarna opnieuw '
            'geinstalleerd.',
            'Er wordt een back-up gemaakt. Je IPTV-account, mediabibliotheek '
            'en bronnen blijven behouden. Doorgaan?')
        if not choice:
            return

    try:
        backup = _backup_build()
    except Exception as exc:
        aether._error_box('Holtenbronx Wizard', 'Back-up maken mislukt:\n%s' % exc)
        return

    aether._rpc('Settings.SetSettingValue',
                {'setting': 'lookandfeel.skin', 'value': 'skin.estuary'})
    xbmc.executebuiltin('ReloadSkin()')
    for _ in range(20):
        xbmc.sleep(500)
        current = aether._rpc('Settings.GetSettingValue',
                              {'setting': 'lookandfeel.skin'})
        if current.get('result', {}).get('value') == 'skin.estuary':
            break
    xbmc.sleep(1000)

    for addon_id in NEEDED:
        addon_path = os.path.join(aether.ADDONS, addon_id)
        if os.path.isdir(addon_path):
            shutil.rmtree(addon_path, ignore_errors=True)
    for relative in ('addon_data/' + SKIN_ID,
                     'addon_data/script.skinshortcuts'):
        data_path = os.path.join(aether.USERDATA, relative)
        if os.path.isdir(data_path):
            shutil.rmtree(data_path, ignore_errors=True)

    xbmc.executebuiltin('UpdateLocalAddons')
    xbmc.sleep(1500)

    install(silent=True, force=True, target=effective_target)

    if not aether._known(SKIN_ID):
        aether._error_box('Holtenbronx Wizard',
                          'De schone installatie is niet volledig gelukt.',
                          'Controleer je internetverbinding en probeer het opnieuw.')
        return

    if silent:
        return

    xbmcgui.Dialog().ok(
        'Holtenbronx Wizard',
        'De schone installatie is klaar.',
        'Kodi wordt nu herstart om de build te laden. Back-up: %s' % backup)
    aether.restart_kodi()
