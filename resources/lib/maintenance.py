# -*- coding: utf-8 -*-
"""Onderhoudstaken van de Holtenbronx Wizard."""

import os
import shutil

import xbmcgui
import xbmcvfs

KODI_HOME = xbmcvfs.translatePath('special://home')
ADDONS = os.path.join(KODI_HOME, 'addons')
USERDATA = xbmcvfs.translatePath('special://profile')


def _human(size):
    size = float(size)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if size < 1024.0 or unit == 'GB':
            return '%.1f %s' % (size, unit)
        size /= 1024.0
    return '%.1f GB' % size


def _dir_size(path):
    total = 0
    if not os.path.isdir(path):
        return 0
    for dirpath, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(dirpath, f))
            except Exception:
                pass
    return total


def _wipe(path, label):
    if not os.path.isdir(path):
        xbmcgui.Dialog().ok('Holtenbronx Wizard', '%s is al leeg of bestaat niet.' % label)
        return
    size = _dir_size(path)
    for name in os.listdir(path):
        fp = os.path.join(path, name)
        try:
            if os.path.isdir(fp):
                shutil.rmtree(fp, ignore_errors=True)
            else:
                os.remove(fp)
        except Exception:
            pass
    xbmcgui.Dialog().ok('Holtenbronx Wizard', '%s opgeschoond.\n%s vrijgemaakt.' % (label, _human(size)))


def clear_packages():
    _wipe(os.path.join(ADDONS, 'packages'), 'Pakketten (addons/packages)')


def clear_thumbnails():
    _wipe(os.path.join(USERDATA, 'Thumbnails'), 'Thumbnails')


def clear_cache():
    _wipe(xbmcvfs.translatePath('special://temp'), 'Cache (temp)')


def menu():
    d = xbmcgui.Dialog()
    items = [
        'Pakketten opschonen (addons/packages)',
        'Thumbnails opschonen (afbeeldingen)',
        'Cache opschonen (temp)',
        'Alles opschonen',
        '‹ Terug',
    ]
    while True:
        c = d.select('Holtenbronx Wizard · Onderhoud', items)
        if c < 0 or c == 4:
            return
        if c == 0:
            clear_packages()
        elif c == 1:
            clear_thumbnails()
        elif c == 2:
            clear_cache()
        elif c == 3:
            clear_packages()
            clear_thumbnails()
            clear_cache()
