# -*- coding: utf-8 -*-
"""Installatie van de AI Holtenbronx-build (skin Arctic Zephyr Martian) voor Kodi 22.

De wizard installeert de skin met alle benodigde add-ons rechtstreeks uit de
Kodi-mirror (piers) en Xstraem uit de eigen repository. Daarna worden de
Nederlandse build-instellingen, menu's en widgets toegepast.
Er worden geen zenders, streams of accountgegevens meegeleverd.
"""

import hashlib
import json
import os
import shutil
import zipfile

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

import aether


SKIN_ID = 'skin.arctic.zephyr.martian'
CONFIG_ZIP = 'ai-config.zip'
BUILD_NAME = 'AI Holtenbronx'
USER_AGENT = 'Holtenbronx-Wizard/1.5'

MIRROR_BASE = 'https://mirrors.kodi.tv/addons/piers/'
_FALLBACKS = {
    'https://holtenbronxnl.github.io/Holtenbronx-Wizard/':
        'https://raw.githubusercontent.com/HoltenbronxNL/Holtenbronx-Wizard/main/',
    'https://holtenbronxnl.github.io/xstraem/':
        'https://raw.githubusercontent.com/HoltenbronxNL/xstraem/main/',
}

# Eigen pakketten die niet in de Kodi-mirror staan.
EXTRA_PACKAGES = [
    ('plugin.video.xstraem', '3.7.0', {
        'all': 'https://holtenbronxnl.github.io/Holtenbronx-Wizard/kodi/'
               'plugin.video.xstraem/plugin.video.xstraem-3.7.0.zip',
    }),
    ('repository.xstraem', '1.0.0', {
        'all': 'https://holtenbronxnl.github.io/xstraem/kodi/'
               'repository.xstraem/repository.xstraem-1.0.0.zip',
    }),
    ('plugin.program.aivpn', '1.0.0', {
        'all': 'https://holtenbronxnl.github.io/Holtenbronx-Wizard/kodi/'
               'plugin.program.aivpn/plugin.program.aivpn-1.0.0.zip',
    }),
]

# Pakketten die in de wizard-zip zitten en zo offline kunnen worden geinstalleerd.
LOCAL_PACKAGES = {
    'plugin.program.aivpn': 'plugin.program.aivpn-1.0.0.zip',
}

MANIFEST = os.path.join(aether.ADDON_PATH, 'resources', 'lib', 'ai_manifest.json')


def _known(addon_id=SKIN_ID):
    """True als de add-on bij Kodi bekend is (database)."""
    return aether._known(addon_id)


def _load_manifest():
    packages = []
    try:
        with open(MANIFEST, encoding='utf-8') as handle:
            data = json.load(handle)
        for item in data.get('packages', []):
            packages.append((item['id'], item.get('version', ''),
                             item.get('paths', {})))
    except Exception as exc:
        xbmc.log('[Holtenbronx Wizard] ai_manifest.json niet leesbaar: %s' % exc,
                 xbmc.LOGERROR)
    packages.extend(EXTRA_PACKAGES)
    return packages


PACKAGES = _load_manifest()
NEEDED = tuple(addon_id for addon_id, _ver, _paths in PACKAGES)


def _platform_key():
    """Bepaal de platformmap op de Kodi-mirror (bv. windows-x86_64)."""
    import platform

    machine = platform.machine().lower()
    is_arm = (machine in ('aarch64', 'arm64') or 'arm' in machine)

    if xbmc.getCondVisibility('System.Platform.Android'):
        return 'android-aarch64' if machine in ('aarch64', 'arm64') else 'android-armv7'
    if xbmc.getCondVisibility('System.Platform.OSX'):
        return 'osx-arm64' if is_arm else 'osx-x86_64'
    if (os.name == 'nt' or xbmc.getCondVisibility('System.Platform.Windows')
            or xbmc.getCondVisibility('System.Platform.UWP')):
        arch = os.environ.get('PROCESSOR_ARCHITECTURE', '').lower()
        if arch in ('arm64', 'aarch64') or is_arm:
            return 'windows-arm64'
        if arch in ('x86', 'i386', 'i686') or machine in ('x86', 'i386', 'i686'):
            return 'windows-i686'
        return 'windows-x86_64'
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
    return MIRROR_BASE + rel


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
        zpath = os.path.join(aether.TEMP, '%s.zip' % addon_id)
        if not _download_with_fallback(url, zpath):
            return False

    digest = hashlib.md5(addon_id.encode()).hexdigest()[:8]
    stage = os.path.join(aether.TEMP, 'ai_pkg_%s' % digest)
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
    return aether._wait_known(addon_id)


def _installed_version(addon_id):
    result = aether._rpc('Addons.GetAddonDetails',
                         {'addonid': addon_id, 'properties': ['version']})
    addon = result.get('result', {}).get('addon') or {}
    return addon.get('version') or ''


def _install_addon(addon_id, version, paths, force=False):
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

    stage = os.path.join(aether.TEMP, 'ai_config')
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
                return False
    return copied > 0


def _set_weather():
    aether._rpc('Settings.SetSettingValue',
                {'setting': 'weather.addon', 'value': 'weather.openmeteo'})


def install(silent=False, force=False):
    """Volledige installatie: skin, add-ons, Xstraem en Nederlandse instellingen."""
    aether.QUIET = bool(silent)

    for folder in (aether.TEMP, aether.ADDONS, aether.USERDATA):
        aether._ensure_dir(folder)

    if not silent:
        if not xbmcgui.Dialog().yesno(
                'Holtenbronx Wizard',
                '%s-build installeren?' % BUILD_NAME,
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

        progress.update(72, 'Build-instellingen toepassen...')
        if not _apply_config():
            progress.close()
            aether.QUIET = False
            return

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


def fresh_install(silent=False):
    """Verwijder alleen de AI-build en installeer die daarna volledig opnieuw.

    Xstraem-accounts, je mediabibliotheek en bronnen blijven behouden.
    """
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
        target = os.path.join(aether.ADDONS, addon_id)
        if os.path.isdir(target):
            shutil.rmtree(target, ignore_errors=True)
    for relative in ('addon_data/' + SKIN_ID,
                     'addon_data/script.skinshortcuts'):
        target = os.path.join(aether.USERDATA, relative)
        if os.path.isdir(target):
            shutil.rmtree(target, ignore_errors=True)

    xbmc.executebuiltin('UpdateLocalAddons')
    xbmc.sleep(1500)

    install(silent=True, force=True)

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
