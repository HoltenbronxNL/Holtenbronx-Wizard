# -*- coding: utf-8 -*-
"""Installatie van de Aether-build (Arctic Fuse 3) voor Kodi 22.

De wizard installeert de skin met de bijbehorende add-ons uit de officiele
jurialmunkey-repository en past daarna de Nederlandse build-instellingen toe.
Er worden geen zenders, streams of accountgegevens meegeleverd.
"""

import hashlib
import os
import shutil
import zipfile

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs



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
SKIN_ID = 'skin.arctic.fuse.3'
REPO_ID = 'repository.jurialmunkey'
REPO_ZIP_URL = ('https://jurialmunkey.github.io/repository.jurialmunkey/'
                'repository.jurialmunkey-3.7.zip')
CONFIG_ZIP = 'aether-config.zip'
USER_AGENT = 'Holtenbronx-Wizard/1.3'

_JURIAL = ('https://raw.githubusercontent.com/jurialmunkey/'
           'repository.jurialmunkey/master/%s/zips/%s/%s-%s.zip')
_OFFICIAL = 'https://mirrors.kodi.tv/addons/omega/%s/%s-%s.zip'

# Vaste pakketten met exacte versies. Rechtstreeks downloaden is betrouwbaarder
# dan Kodi's InstallAddon, dat op een verse installatie met een lege
# repository-index meerdere foutmeldingen kan geven.
PACKAGES = [
    ('script.module.jurialmunkey',
     _JURIAL % ('omega', 'script.module.jurialmunkey',
                'script.module.jurialmunkey', '0.2.39')),
    ('script.module.infotagger',
     _JURIAL % ('omega', 'script.module.infotagger',
                'script.module.infotagger', '0.1.0')),
    ('script.skinvariables',
     _JURIAL % ('omega', 'script.skinvariables', 'script.skinvariables', '2.3.19')),
    ('script.texturemaker',
     _JURIAL % ('omega', 'script.texturemaker', 'script.texturemaker', '0.2.11')),
    ('script.module.addon.signals',
     _OFFICIAL % ('script.module.addon.signals', 'script.module.addon.signals',
                  '0.0.6%2Bmatrix.1')),
    ('script.module.qrcode',
     _OFFICIAL % ('script.module.qrcode', 'script.module.qrcode',
                  '6.1.0%2Bmatrix.3')),
    ('plugin.video.themoviedb.helper',
     _JURIAL % ('omega', 'plugin.video.themoviedb.helper',
                'plugin.video.themoviedb.helper', '6.22.8')),
    ('resource.font.inter.unicode',
     _JURIAL % ('repo', 'resource.font.inter.unicode',
                'resource.font.inter.unicode', '0.0.2')),
    ('resource.images.arctic.splash',
     _JURIAL % ('repo', 'resource.images.arctic.splash',
                'resource.images.arctic.splash', '1.1.4')),
    ('resource.images.studios.coloured',
     _OFFICIAL % ('resource.images.studios.coloured',
                  'resource.images.studios.coloured', '0.0.24')),
    ('resource.images.weathericons.white',
     _OFFICIAL % ('resource.images.weathericons.white',
                  'resource.images.weathericons.white', '0.0.6')),
    (SKIN_ID,
     _JURIAL % ('piers', SKIN_ID, SKIN_ID, '3.7.2')),
]

ADDON_PATH = xbmcaddon.Addon(ADDON_ID).getAddonInfo('path')
KODI_HOME = xbmcvfs.translatePath('special://home')
ADDONS = os.path.join(KODI_HOME, 'addons')
USERDATA = xbmcvfs.translatePath('special://profile')
TEMP = _resolve_temp()

NEEDED = tuple(addon_id for addon_id, _url in PACKAGES)


QUIET = False


def _error_box(title, message, detail=''):
    """Foutmelding alleen tonen bij handmatige acties; nooit bij automatische."""
    if QUIET:
        xbmc.log('[Holtenbronx Wizard] %s %s %s' % (title, message, detail), xbmc.LOGERROR)
        return
    if detail:
        xbmcgui.Dialog().ok(title, message, detail)
    else:
        xbmcgui.Dialog().ok(title, message)


def _reload_skin():
    """Herlaad de skin pas nadat de plugin netjes is afgesloten."""
    xbmc.executebuiltin('AlarmClock(holtenbronxreload,ReloadSkin(),00:02,silent)')


def is_uwp():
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
            if 'WindowsApps' in path or 'XboxGames' in path:
                return True
    except Exception:
        pass
    return False


def _kodi_executable():
    """Pad naar de Kodi-applicatie, of None als dat niet te bepalen is."""
    if os.name != 'nt':
        return None
    path = os.path.join(xbmcvfs.translatePath('special://xbmc/'), 'kodi.exe')
    return path if os.path.isfile(path) else None


def _ps_quote(value):
    """Zet een pad veilig tussen enkele aanhalingstekens voor PowerShell."""
    return "'%s'" % value.replace("'", "''")


def _restart_helper(executable):
    """Schrijf helpers die na het afsluiten de skinkeuze herstellen en starten.

    Kodi valt tijdens dezelfde sessie terug op Estuary als de skin opnieuw is
    geplaatst en schrijft die terugval bij het afsluiten naar guisettings.xml.
    De helper wacht daarom tot Kodi weg is, zet de skinkeuze goed en start Kodi
    daarna opnieuw.
    """
    gui = os.path.join(USERDATA, 'guisettings.xml')
    ps1 = os.path.join(TEMP, 'holtenbronx-restart.ps1')
    ps_lines = [
        "$ErrorActionPreference = 'Stop'",
        "$gui = %s" % _ps_quote(gui),
        "$text = [IO.File]::ReadAllText($gui)",
        "$pattern = '<setting id=\"lookandfeel\\.skin\"[^>]*>[^<]*</setting>'",
        "$value = '<setting id=\"lookandfeel.skin\">%s</setting>'" % SKIN_ID,
        "[IO.File]::WriteAllText($gui, [regex]::Replace($text, $pattern, $value))",
        "Start-Process -FilePath %s -WorkingDirectory %s" % (
            _ps_quote(executable), _ps_quote(os.path.dirname(executable))),
    ]
    with open(ps1, 'w', encoding='utf-8-sig') as handle:
        handle.write('\r\n'.join(ps_lines) + '\r\n')

    cmd = os.path.join(TEMP, 'holtenbronx-restart.cmd')
    cmd_lines = [
        '@echo off',
        # ping werkt, anders dan timeout, ook zonder console.
        'ping -n 12 127.0.0.1 >nul',
        'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%s"' % ps1,
    ]
    try:
        encoding = 'mbcs'
        with open(cmd, 'w', encoding=encoding, newline='\r\n') as handle:
            handle.write('\r\n'.join(cmd_lines) + '\r\n')
    except UnicodeError:
        with open(cmd, 'w', encoding='utf-8', newline='\r\n') as handle:
            handle.write('\r\n'.join(cmd_lines) + '\r\n')

    # Start de cmd verborgen via WScript.Shell; os.startfile gebruikt
    # ShellExecute en heeft geen _winapi.CreateProcess nodig.
    vbs = os.path.join(TEMP, 'holtenbronx-restart.vbs')
    vbs_lines = [
        'Set sh = CreateObject("WScript.Shell")',
        'sh.Run """%s""", 0, False' % cmd.replace('"', '""'),
    ]
    try:
        encoding = 'mbcs'
        with open(vbs, 'w', encoding=encoding, newline='\r\n') as handle:
            handle.write('\r\n'.join(vbs_lines) + '\r\n')
    except UnicodeError:
        with open(vbs, 'w', encoding='utf-8', newline='\r\n') as handle:
            handle.write('\r\n'.join(vbs_lines) + '\r\n')
    return vbs


def restart_kodi():
    """Herstart Kodi betrouwbaar na een geslaagde installatie.

    Kodi's eigen RestartApp sluit het programma soms af zonder het opnieuw te
    starten. Op Windows neemt daarom eerst een losse helper over: die wacht tot
    Kodi echt afgesloten is, zet de skinkeuze goed en start Kodi opnieuw.
    Lukt dat niet, dan volgt een terugval op RestartApp. Deze functie gooit
    nooit een fout door: een mislukte herstart mag de installatie niet breken.
    """
    try:
        if is_uwp():
            xbmc.log('[Holtenbronx Wizard] Xbox/UWP: herstart via RestartApp',
                     xbmc.LOGINFO)
            xbmc.executebuiltin('RestartApp')
            return True
        executable = _kodi_executable()
        if executable:
            try:
                helper = _restart_helper(executable)
                # Geen subprocess: Kodi's Windows-Python mist soms
                # _winapi.CreateProcess, waardoor subprocess.Popen faalt.
                startfile = getattr(os, 'startfile', None)
                if startfile:
                    startfile(helper)
                else:
                    xbmc.executebuiltin('System.Exec("%s")' % helper)
                xbmc.sleep(500)
                xbmc.executebuiltin('Quit')
                return True
            except Exception as exc:
                xbmc.log('[Holtenbronx Wizard] herstart-helper mislukt: %s' % exc,
                         xbmc.LOGWARNING)
        xbmc.executebuiltin('RestartApp')
        return False
    except Exception as exc:
        xbmc.log('[Holtenbronx Wizard] herstart mislukt: %s' % exc,
                 xbmc.LOGWARNING)
        return False


def _rpc(method, params=None):
    """Kleine JSON-RPC helper die nooit een exception doorlaat."""
    import json
    payload = {'jsonrpc': '2.0', 'method': method, 'id': 1}
    if params is not None:
        payload['params'] = params
    try:
        return json.loads(xbmc.executeJSONRPC(json.dumps(payload)))
    except Exception as exc:
        return {'error': {'message': str(exc)}}


def _error(result):
    err = result.get('error')
    if not err:
        return ''
    if isinstance(err, dict):
        return str(err.get('message') or err)
    return str(err)


def _known(addon_id):
    r = _rpc('Addons.GetAddonDetails', {'addonid': addon_id,
                                        'properties': ['enabled']})
    return bool(r.get('result', {}).get('addon'))


def _on_disk(addon_id):
    """Controleer of de add-on echt op schijf staat (niet alleen in de DB)."""
    return os.path.isfile(os.path.join(ADDONS, addon_id, 'addon.xml'))


def _wait_known(addon_id, tries=40):
    for _ in range(tries):
        if _known(addon_id):
            return True
        xbmc.executebuiltin('UpdateLocalAddons')
        xbmc.sleep(500)
    return False


def _enable(addon_id):
    if not _known(addon_id):
        return False
    _rpc('Addons.SetAddonEnabled', {'addonid': addon_id, 'enabled': True})
    return True


def _ensure_dir(path):
    """Maak een map aan als ze nog niet bestaat.

    Op de Xbox bestaat special://temp (de cache-map) vaak nog niet wanneer
    de wizard start; zonder deze stap faalt elk open() met Errno 2."""
    try:
        os.makedirs(path, exist_ok=True)
        return True
    except Exception as exc:
        xbmc.log('[Holtenbronx Wizard] map aanmaken mislukt (%s): %s'
                 % (path, exc), xbmc.LOGERROR)
        _error_box('Holtenbronx Wizard',
                   'De tijdelijke map kon niet worden aangemaakt:\n%s' % path,
                   str(exc))
        return False


def _download(url, dest):
    """Download naar dest. Geeft True bij succes."""
    import urllib.request

    if not _ensure_dir(os.path.dirname(dest)):
        return False
    tmp = dest + '.part'
    try:
        req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
        with urllib.request.urlopen(req, timeout=120) as response:
            with open(tmp, 'wb') as handle:
                shutil.copyfileobj(response, handle)
        if os.path.getsize(tmp) < 1024:
            raise ValueError('bestand is te klein')
        shutil.move(tmp, dest)
        return True
    except Exception as exc:
        _error_box('Holtenbronx Wizard',
                            'Downloaden mislukt:\n%s' % exc)
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False


def _long_path(path):
    """Maak een pad geschikt voor >260 tekens op Windows.

    Deep paden op de Xbox UWP-cache overtreden het
    Windows MAX_PATH (260 tekens) => Errno 2/3. De
    long-path prefix accepted paden tot ca. 32k tekens.
    """
    if os.name != 'nt':
        return path
    absolute = os.path.abspath(path)
    if absolute.startswith('\\\\?\\'):
        return absolute
    return '\\\\?\\' + absolute


def _extract_zip(zpath, dest):
    """Unpack een zip, ook als interne paden langer zijn dan 260 tekens."""
    with zipfile.ZipFile(zpath) as zf:
        if os.name != 'nt':
            zf.extractall(dest)
            return
        for info in zf.infolist():
            name = info.filename.replace('/', os.sep)
            target = os.path.join(dest, name)
            if info.filename.endswith('/'):
                os.makedirs(_long_path(target), exist_ok=True)
                continue
            parent = os.path.dirname(target)
            if parent:
                os.makedirs(_long_path(parent), exist_ok=True)
            with zf.open(info) as source, open(_long_path(target), 'wb') as out:
                shutil.copyfileobj(source, out)



def _extract(zpath, dest):
    if not zpath or not os.path.isfile(zpath):
        _error_box('Holtenbronx Wizard',
                   'Het zip-bestand bestaat niet (meer):\n%s' % (zpath or '(leeg pad)'))
        return False
    if os.path.isdir(dest):
        shutil.rmtree(dest, ignore_errors=True)
    if not _ensure_dir(dest):
        return False
    try:
        _extract_zip(zpath, dest)
        return True
    except Exception as exc:
        _error_box('Holtenbronx Wizard',
                   'Zip kon niet worden uitgepakt:\n%s\n(pad: %s)' % (exc, zpath))
        return False


def _install_repo(force=False):
    """Zorg dat de jurialmunkey-repository in Kodi staat."""
    if not force and _on_disk(REPO_ID) and _known(REPO_ID):
        _enable(REPO_ID)
        return True

    zpath = os.path.join(TEMP, 'repository.jurialmunkey.zip')
    if not _download(REPO_ZIP_URL, zpath):
        return False

    stage = os.path.join(TEMP, 'aether_repo')
    if not _extract(zpath, stage):
        return False

    src = os.path.join(stage, REPO_ID)
    if not os.path.isdir(src):
        _error_box('Holtenbronx Wizard',
                            'De repository-zip heeft een onbekende inhoud.')
        return False

    dst = os.path.join(ADDONS, REPO_ID)
    if os.path.isdir(dst):
        shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst, dirs_exist_ok=True)

    if not _wait_known(REPO_ID):
        _error_box('Holtenbronx Wizard',
                            'Kodi ziet de repository nog niet. Herstart Kodi '
                            'en probeer het opnieuw.')
        return False
    _enable(REPO_ID)
    return True


def _install_package(addon_id, url):
    """Download een pakket en plaats het rechtstreeks in de add-ons-map."""
    zpath = os.path.join(TEMP, '%s.zip' % addon_id)
    if not _download(url, zpath):
        return False

    stage = os.path.join(TEMP, 'aether_pkg_%s' % hashlib.md5(addon_id.encode()).hexdigest()[:8])
    if not _extract(zpath, stage):
        return False

    src = os.path.join(stage, addon_id)
    if not os.path.isfile(os.path.join(src, 'addon.xml')):
        found = None
        for root, _dirs, files in os.walk(stage):
            if 'addon.xml' in files:
                found = root
                break
        if not found:
            _error_box('Holtenbronx Wizard',
                                'Pakket %s heeft geen addon.xml.' % addon_id)
            return False
        src = found

    dst = os.path.join(ADDONS, addon_id)
    if os.path.isdir(dst):
        shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst, dirs_exist_ok=True)
    return _wait_known(addon_id)


def _install_addon(addon_id, force=False):
    """Installeer een add-on uit de vaste pakketlijst, of schakel hem in."""
    if not force and _on_disk(addon_id):
        if _known(addon_id):
            _enable(addon_id)
            return True
        # Wel op schijf, nog niet in de database (bijv. na een handmatige kopie).
        xbmc.executebuiltin('UpdateLocalAddons')
        if _wait_known(addon_id, tries=20):
            _enable(addon_id)
            return True
    urls = dict(PACKAGES)
    if addon_id not in urls:
        return False
    if not _install_package(addon_id, urls[addon_id]):
        return False
    _enable(addon_id)
    return True


def _apply_config(zpath=None):
    """Kopieer de build-instellingen naar het Kodi-profiel.

    zpath: optioneel extern zip-pad (bijv. vers gedownload in temp). Op de
    Xbox is de add-on-map soms niet beschrijfbaar, dus dan niet daarheen
    kopieren maar direct uit temp unpacken.
    """
    if not zpath:
        zpath = os.path.join(ADDON_PATH, 'resources', CONFIG_ZIP)
    if not os.path.isfile(zpath):
        _error_box('Holtenbronx Wizard',
                            'Het build-pakket ontbreekt (%s).' % CONFIG_ZIP)
        return False

    stage = os.path.join(TEMP, 'aether_config')
    if not _extract(zpath, stage):
        return False

    copied = 0
    for root, _dirs, files in os.walk(stage):
        for name in files:
            src = os.path.join(root, name)
            rel = os.path.relpath(src, stage)
            dst = os.path.join(USERDATA, rel)
            parent = os.path.dirname(dst)
            if parent and not os.path.isdir(parent):
                os.makedirs(parent)
            try:
                shutil.copyfile(src, dst)
                copied += 1
            except Exception as exc:
                _error_box('Holtenbronx Wizard',
                                    'Kopieeren mislukt (%s):\n%s' % (rel, exc))
                return False
    return copied > 0


def install(silent=False, force=False):
    """Volledige installatie: skin, add-ons en Nederlandse build-instellingen.

    Met force=True worden alle pakketten opnieuw uitgepakt, ook als Kodi ze
    nog als geinstalleerd beschouwt. Dat is nodig na een schone installatie.
    """
    global QUIET
    QUIET = bool(silent)

    # Op de Xbox (Kodi 22) bestaat special://temp soms nog niet. Zorg dat
    # alle mappen die we gebruiken altijd bestaan voordat we beginnen.
    for folder in (TEMP, ADDONS, USERDATA):
        _ensure_dir(folder)

    if not silent:
        if not xbmcgui.Dialog().yesno(
                'Holtenbronx Wizard',
                'Aether-build (Arctic Fuse 3) installeren?',
                'De skin en benodigde add-ons worden geinstalleerd en de '
                'Nederlandse menu-indeling wordt toegepast.'):
            return

    progress = xbmcgui.DialogProgressBG() if silent else xbmcgui.DialogProgress()
    progress.create('Holtenbronx Wizard', 'Voorbereiden...')

    try:
        progress.update(10, 'Repository controleren...')
        if not _install_repo(force=force):
            progress.close()
            return

        total = len(NEEDED)
        for index, addon_id in enumerate(NEEDED, 1):
            pct = 10 + int(index * 60.0 / total)
            progress.update(pct, 'Installeren: %s' % addon_id)
            if not silent and progress.iscanceled():
                progress.close()
                return
            if not _install_addon(addon_id, force=force):
                progress.close()
                _error_box(
                    'Holtenbronx Wizard',
                    'Add-on %s kon niet worden geinstalleerd.' % addon_id,
                    'Controleer je internetverbinding en probeer het opnieuw.')
                return

        progress.update(75, 'Build-instellingen toepassen...')
        if not _apply_config():
            progress.close()
            return

        progress.update(88, 'Add-ons inschakelen...')
        for addon_id in NEEDED:
            _enable(addon_id)
        _enable(REPO_ID)

        progress.update(95, 'Skin activeren...')
        result = _rpc('Settings.SetSettingValue',
                      {'setting': 'lookandfeel.skin', 'value': SKIN_ID})
        if _error(result):
            progress.close()
            _error_box('Holtenbronx Wizard',
                                'De skin is geinstalleerd maar kon niet worden '
                                'geactiveerd.',
                                _error(result))
            return

        progress.close()
        _reload_skin()
        if silent:
            return
        if xbmcgui.Dialog().yesno('Holtenbronx Wizard',
                                  'Aether-build staat klaar.',
                                  'Kodi nu herstarten om alles netjes te laden?'):
            restart_kodi()
    except Exception as exc:
        try:
            progress.close()
        except Exception:
            pass
        import traceback
        xbmc.log('[Holtenbronx Wizard] installatiefout: %s\n%s' % (exc, traceback.format_exc()), xbmc.LOGERROR)
        _error_box('Holtenbronx Wizard',
                   'Onverwachte fout tijdens de installatie:\n%s' % exc)
    finally:
        QUIET = False


def restore(zpath=None):
    """Alleen de Nederlandse menu-indeling en huidige skin opnieuw toepassen."""
    if not _known(SKIN_ID):
        _error_box('Holtenbronx Wizard',
                            'De Arctic Fuse 3-skin is nog niet geinstalleerd.',
                            'Kies eerst: Aether-build installeren.')
        return
    if not _apply_config(zpath=zpath):
        return
    _rpc('Settings.SetSettingValue',
         {'setting': 'lookandfeel.skin', 'value': SKIN_ID})
    _reload_skin()
    xbmcgui.Dialog().notification('Holtenbronx Wizard',
                                  'Menu en instellingen hersteld',
                                  xbmcgui.NOTIFICATION_INFO, 4000)


def _backup_build():
    """Maak een kleine back-up van alleen de build-instellingen (geen accounts)."""
    import datetime

    folder = xbmcvfs.translatePath('special://home/backups/holtenbronx')
    if not _ensure_dir(folder):
        raise RuntimeError('back-upmap kon niet worden aangemaakt: %s' % folder)
    name = 'aether-backup-%s.zip' % datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    zpath = os.path.join(folder, name)
    roots = (
        os.path.join(USERDATA, 'addon_data', 'skin.arctic.fuse.3'),
        os.path.join(USERDATA, 'addon_data', 'script.skinvariables'),
    )
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as zf:
        for root in roots:
            if not os.path.isdir(root):
                continue
            for path, _dirs, files in os.walk(root):
                for filename in files:
                    full = os.path.join(path, filename)
                    arc = os.path.relpath(full, USERDATA).replace(os.sep, '/')
                    zf.write(full, arc)
    return zpath


def fresh_install(silent=False):
    """Verwijder alleen de build en installeer die daarna volledig opnieuw.

    Xstraem, je provideraccount, je mediabibliotheek en je bronnen blijven
    behouden. Vooraf wordt een back-up van de build-instellingen gemaakt.
    """
    if not silent:
        choice = xbmcgui.Dialog().yesno(
            'Holtenbronx Wizard - Fresh install',
            'De build wordt eerst verwijderd en daarna opnieuw geinstalleerd.',
            'Er wordt een back-up gemaakt. Je IPTV-account, mediabibliotheek '
            'en bronnen blijven behouden. Doorgaan?')
        if not choice:
            return

    try:
        backup = _backup_build()
    except Exception as exc:
        _error_box('Holtenbronx Wizard', 'Back-up maken mislukt:\n%s' % exc)
        return

    # Schakel terug naar de standaardskin en wacht tot die echt actief is,
    # zodat de oude build veilig verwijderd kan worden.
    _rpc('Settings.SetSettingValue',
         {'setting': 'lookandfeel.skin', 'value': 'skin.estuary'})
    xbmc.executebuiltin('ReloadSkin()')
    for _ in range(20):
        xbmc.sleep(500)
        current = _rpc('Settings.GetSettingValue',
                       {'setting': 'lookandfeel.skin'})
        if current.get('result', {}).get('value') == 'skin.estuary':
            break
    xbmc.sleep(1000)

    for addon_id, _url in PACKAGES:
        target = os.path.join(ADDONS, addon_id)
        if os.path.isdir(target):
            shutil.rmtree(target, ignore_errors=True)
    for relative in ('addon_data/skin.arctic.fuse.3',
                     'addon_data/script.skinvariables'):
        target = os.path.join(USERDATA, relative)
        if os.path.isdir(target):
            shutil.rmtree(target, ignore_errors=True)

    # Laat Kodi de verwijderde mappen vergeten; anders slaat de installatie
    # ze over omdat de add-on-database ze nog kent.
    xbmc.executebuiltin('UpdateLocalAddons')
    xbmc.sleep(1500)

    # De gewone installatie zet alle pakketten weer terug en activeert de skin.
    install(silent=True, force=True)

    if not _known(SKIN_ID):
        _error_box('Holtenbronx Wizard',
                   'De schone installatie is niet volledig gelukt.',
                   'Controleer je internetverbinding en probeer het opnieuw.')
        return

    if silent:
        return

    # Kodi kan een skin die tijdens dezelfde sessie opnieuw is geplaatst niet
    # altijd direct laden en valt dan terug op Estuary. Een herstart lost dat
    # op; de skinkeuze staat al opgeslagen.
    xbmcgui.Dialog().ok(
        'Holtenbronx Wizard',
        'De schone installatie is klaar.',
        'Kodi wordt nu herstart om de build te laden. Back-up: %s' % backup)
    restart_kodi()

