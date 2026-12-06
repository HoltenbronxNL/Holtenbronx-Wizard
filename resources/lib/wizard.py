# -*- coding: utf-8 -*-
"""Hoofdmenu en aansturing van de Holtenbronx Wizard."""

import xbmcgui

import installer
import maintenance
from buildinfo import BUILD_NAME, BUILD_VERSION


def _about():
    xbmcgui.Dialog().ok(
        'Holtenbronx Wizard',
        '%s build %s' % (BUILD_NAME, BUILD_VERSION),
        'Open-source wizard (GPL-3.0).\n'
        'Installeert de NOVA Kodi-build (skin + Xstraem) en voert onderhoud uit.')


def run():
    d = xbmcgui.Dialog()
    items = [
        'Installeer %s-build' % BUILD_NAME,
        'Onderhoud',
        'Over Holtenbronx Wizard',
    ]
    while True:
        c = d.select('Holtenbronx Wizard', items)
        if c < 0:
            return
        if c == 0:
            installer.install()
        elif c == 1:
            maintenance.menu()
        elif c == 2:
            _about()
