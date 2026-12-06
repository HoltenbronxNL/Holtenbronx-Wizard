# -*- coding: utf-8 -*-
"""Hoofdmenu en aansturing van de NOVA Wizard."""

import xbmcgui

import installer
import maintenance
from buildinfo import BUILD_NAME, BUILD_VERSION


def _about():
    xbmcgui.Dialog().ok(
        'NOVA Wizard',
        '%s build %s' % (BUILD_NAME, BUILD_VERSION),
        'Open-source wizard (GPL-3.0).\n'
        'Installeert de NOVA Kodi-build (skin + Xstraem) en voert onderhoud uit.')


def run():
    d = xbmcgui.Dialog()
    items = [
        'Installeer %s-build' % BUILD_NAME,
        'Onderhoud',
        'Over NOVA Wizard',
    ]
    while True:
        c = d.select('NOVA Wizard', items)
        if c < 0:
            return
        if c == 0:
            installer.install()
        elif c == 1:
            maintenance.menu()
        elif c == 2:
            _about()
