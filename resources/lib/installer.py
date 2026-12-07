# -*- coding: utf-8 -*-
"""Download en installatie van de NOVA-build."""

import os
import shutil
import urllib.request
import zipfile

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from buildinfo import ADDON_ID, BUILD_NAME, DEFAULT_BUILD_URL, USER_AGENT

ADDON_PATH = xbmcaddon.Addon(ADDON_ID).getAddonInfo('path')
KODI_HOME = xbmcvfs.translatePath('special://home')
ADDONS = os.path.join(KODI_HOME, 'addons')
USERDATA = xbmcvfs.translatePath('special://profile')


def _get_build_url():
    try:
        import xbmcaddon
        url = (xbmcaddon.Addon(ADDON_ID).getSetting('build_url') or '').strip()
        if url:
            return url
    except Exception:
        pass
    return DEFAULT_BUILD_URL


def _copytree(src, dst):
    shutil.copytree(src, dst, dirs_exist_ok=True)


def _copy_file(src, dst):
    dst_dir = os.path.dirname(dst)
    if dst_dir and not os.path.isdir(dst_dir):
        os.makedirs(dst_dir)
    shutil.copyfile(src, dst)


def download(url, dest_dir):
    """Download `url` naar `dest_dir`. Geeft het lokale bestandspad, of None."""
    os.makedirs(dest_dir, exist_ok=True)
    name = url.rsplit('/', 1)[-1].split('?')[0] or 'build.zip'
    dest = os.path.join(dest_dir, name)
    tmp = dest + '.part'

    dp = xbmcgui.DialogProgress()
    dp.create('Holtenbronx Wizard', 'Build downloaden...')

    try:
        req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
        with urllib.request.urlopen(req, timeout=60) as r:
            total = int(r.headers.get('Content-Length') or 0)
            done = 0
            with open(tmp, 'wb') as f:
                while True:
                    chunk = r.read(1 << 16)
                    if not chunk:
                        break
                    f.write(chunk)
                    done += len(chunk)
                    if total:
                        pct = int(done * 100.0 / total)
                        dp.update(pct, 'Build downloaden... (%d%%)' % pct)
                    if dp.iscanceled():
                        dp.close()
                        try:
                            os.remove(tmp)
                        except Exception:
                            pass
                        return None
        shutil.move(tmp, dest)
        dp.update(100, 'Klaar')
        dp.close()
        return dest
    except Exception as exc:
        dp.close()
        try:
            os.remove(tmp)
        except Exception:
            pass
        xbmcgui.Dialog().ok('Holtenbronx Wizard', 'Download mislukt:\n%s' % exc)
        return None


def _rpc(method, params=None):
    import json
    payload = {'jsonrpc': '2.0', 'method': method, 'id': 1}
    if params is not None:
        payload['params'] = params
    try:
        return json.loads(xbmc.executeJSONRPC(json.dumps(payload)))
    except Exception as exc:
        return {'error': str(exc)}


def _addon_known(addon_id):
    r = _rpc('Addons.GetAddonDetails', {
        'addonid': addon_id,
        'properties': ['enabled'],
    })
    return bool(r.get('result', {}).get('addon'))


def _wait_known(addon_id, tries=40):
    """UpdateLocalAddons is async. Wacht tot Kodi de add-on echt kent."""
    for _ in range(tries):
        xbmc.executebuiltin('UpdateLocalAddons')
        if _addon_known(addon_id):
            return True
        xbmc.sleep(500)
    return False


def _enable(addon_id):
    return _rpc('Addons.SetAddonEnabled', {'addonid': addon_id, 'enabled': True})


def _set_setting(setting, value):
    return _rpc('Settings.SetSettingValue', {'setting': setting, 'value': value})


def install():
    # Eerst de meegeleverde build (werkt ook zonder internet); anders downloaden.
    bundled = os.path.join(ADDON_PATH, 'resources', 'nova-build.zip')
    if os.path.isfile(bundled):
        zpath = bundled
    else:
        url = _get_build_url()
        if not url:
            xbmcgui.Dialog().ok('Holtenbronx Wizard', 'Er is geen build-URL ingesteld.')
            return
        zpath = download(url, xbmcvfs.translatePath('special://temp'))
        if not zpath:
            return

    if not xbmcgui.Dialog().yesno(
            'Holtenbronx Wizard',
            '%s-build installeren?' % BUILD_NAME,
            'Skin, Xstraem, favorieten, playlists en instellingen worden geplaatst.'):
        return

    tmp = os.path.join(xbmcvfs.translatePath('special://temp'), 'novawizard_build')
    if os.path.isdir(tmp):
        shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)

    try:
        with zipfile.ZipFile(zpath) as zf:
            zf.extractall(tmp)
    except Exception as exc:
        xbmcgui.Dialog().ok('Holtenbronx Wizard', 'Zip kon niet worden uitgepakt:\n%s' % exc)
        return

    dp = xbmcgui.DialogProgress()
    dp.create('Holtenbronx Wizard', 'NOVA installeren...')

    if not os.path.isfile(os.path.join(tmp, 'skin.nova', 'addon.xml')):
        dp.close()
        xbmcgui.Dialog().ok(
            'Holtenbronx Wizard',
            'De build bevat geen skin.nova. Installatie gestopt.')
        return

    steps = [
        ('skin.nova', 'skin.nova', 'dir'),
        ('plugin.video.xstraem', 'plugin.video.xstraem', 'dir'),
        ('repository.xstraem', 'repository.xstraem', 'dir'),
        ('favourites.xml', 'favourites.xml', 'file'),
        ('skin-settings.xml', os.path.join('addon_data', 'skin.nova', 'settings.xml'), 'file'),
    ]
    for idx, (src_name, rel_dst, kind) in enumerate(steps, 1):
        dp.update(int(idx * 100.0 / (len(steps) + 1)), 'Installeren: %s' % src_name)
        src = os.path.join(tmp, src_name)
        if kind == 'dir':
            if os.path.isdir(src):
                _copytree(src, os.path.join(ADDONS, rel_dst))
        else:
            if os.path.isfile(src):
                _copy_file(src, os.path.join(USERDATA, rel_dst))
        if dp.iscanceled():
            dp.close()
            return

    # Playlists (plat in userdata/playlists)
    play_src = os.path.join(tmp, 'playlists')
    if os.path.isdir(play_src):
        play_dst = os.path.join(USERDATA, 'playlists')
        os.makedirs(play_dst, exist_ok=True)
        for f in os.listdir(play_src):
            if f.endswith('.xsp'):
                _copy_file(os.path.join(play_src, f), os.path.join(play_dst, f))

    dp.update(92, 'Add-ons laten inlezen...')
    skin_known = _wait_known('skin.nova')
    _wait_known('plugin.video.xstraem')

    dp.update(96, 'Add-ons inschakelen...')
    for addon_id in ('repository.xstraem', 'plugin.video.xstraem', 'skin.nova'):
        _enable(addon_id)

    # HTTP-besturing aan (poort 8080, zonder inlog). Geen default="true",
    # anders zet Kodi de waarde bij de volgende start terug.
    _set_setting('services.webserver', True)
    _set_setting('services.webserverport', 8080)
    _set_setting('services.webserverauthentication', False)

    skin_set = None
    if skin_known:
        skin_set = _set_setting('lookandfeel.skin', 'skin.nova')
    dp.close()

    if not skin_known:
        xbmcgui.Dialog().ok(
            'Holtenbronx Wizard',
            'De bestanden staan er, maar Kodi ziet skin.nova nog niet.',
            'Herstart Kodi en kies daarna NOVA bij Interface > Skin.')
        return

    err = (skin_set or {}).get('error')
    if err:
        xbmcgui.Dialog().ok(
            'Holtenbronx Wizard',
            'Bestanden staan er, maar de skin kon niet worden gekozen.',
            str(err))
        return

    if xbmcgui.Dialog().yesno(
            'Holtenbronx Wizard',
            '%s-build is geplaatst. De NOVA-skin staat klaar.' % BUILD_NAME,
            'Kodi nu herstarten om de skin te laden?'):
        xbmc.executebuiltin('RestartApp')
