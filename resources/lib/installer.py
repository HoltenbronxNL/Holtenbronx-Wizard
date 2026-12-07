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


def _set_setting(setting, value_json):
    import json
    body = json.dumps({
        'jsonrpc': '2.0',
        'method': 'Settings.SetSettingValue',
        'params': {'setting': setting, 'value': json.loads(value_json)},
        'id': 1,
    })
    return xbmc.executeJSONRPC(body)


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

    dp.update(100, 'Instellingen toepassen...')

    # 1) Eerst Kodi de nieuwe add-ons laten scannen (zodat skin.nova bekend is)
    xbmc.executebuiltin('UpdateLocalAddons')

    # 2) Nieuwe add-ons inschakelen
    for addon_id in ('repository.xstraem', 'plugin.video.xstraem', 'skin.nova'):
        xbmc.executeJSONRPC(
            '{"jsonrpc":"2.0","method":"Addons.SetAddonEnabled",'
            '"params":{"addonid":"%s","enabled":true},"id":1}' % addon_id)

    # 3) HTTP-besturing aan (poort 8080, zonder inlog)
    _set_setting('services.webserver', 'true')
    _set_setting('services.webserverauthentication', 'false')

    # 4) Skin: NIET afdwingen. De NOVA-skin is een Estuary-fork voor Kodi 21
    #    en kan op Kodi 22 ("Piers") niet laden. Kodi 22 houdt zijn eigen skin.

    dp.close()

    if xbmcgui.Dialog().yesno(
            'Holtenbronx Wizard',
            '%s-build is geïnstalleerd.' % BUILD_NAME,
            'Kodi nu herstarten om de nieuwe skin te laden?'):
        xbmc.executebuiltin('RestartApp')
