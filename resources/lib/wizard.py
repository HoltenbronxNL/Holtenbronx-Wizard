# -*- coding: utf-8 -*-
"""Hoofdmenu en aansturing van de Holtenbronx Wizard."""

import xbmc
import xbmcgui

import aether
import ai
import diggz
import installer
import maintenance
import updater
from buildinfo import BUILD_NAME, BUILD_VERSION

TITLE = 'Holtenbronx Wizard %s' % BUILD_VERSION


def _about():
    xbmcgui.Dialog().ok(
        TITLE,
        'Builds: AI Holtenbronx (Arctic Zephyr Martian, Kodi 22 én 21.2), '
        'Aether (Arctic Fuse 3) en %s.' % BUILD_NAME,
        'Open-source wizard (GPL-3.0): installeert een Kodi-build en voert '
        'onderhoud uit. Zonder zenders of streams; die stel je zelf in.')


def _expert_settings():
    d = xbmcgui.Dialog()
    items = [
        'Build-URL aanpassen',
        'Update-URL aanpassen',
        'Auto-restart uitschakelen',
        'Terug',
    ]
    while True:
        c = d.select('Expert Instellingen', items)
        if c < 0:
            return
        if c == 0:
            url = d.ask("Build-URL", "Voer de nieuwe URL in (bijv. .zip pad):")
            if url:
                _set_setting('build_url', url)
        elif c == 1:
            url = d.ask("Update-URL", "Voer de nieuwe URL in:")
            if url:
                _set_setting('update_base_url', url)
        elif c == 2:
            val = d.ask("Auto-restart", "Zet 'true' om aan, 'false' om uit:")
            if val:
                _set_setting('auto_restart', val)
        elif c == 3:
            return

def _set_setting(setting, value):
    import json
    payload = {'jsonrpc': '2.0', 'method': 'Settings.SetSettingValue', 'id': 1, 'params': {'setting': setting, 'value': value}}
    xbmc.executeJSONRPC(json.dumps(payload))

def run():
    # Check of de builds al aanwezig zijn voor dynamische tekst
    ai_status = "bijwerken" if ai._known(ai.SKIN_ID) else "installeren"
    aether_status = "bijwerken" if aether._known(aether.SKIN_ID) else "installeren"
    nova_status = "bijwerken" if installer._addon_known('skin.nova') else "installeren"

    ai_variant = ai.target_label()
    items = [
        f'AI Holtenbronx-build {ai_status} ({ai_variant}, Arctic Zephyr Martian)',
        'AI Holtenbronx: menu en instellingen herstellen',
        'AI Holtenbronx: fresh install (schoon opnieuw)',
        f'Aether-build {aether_status} (Arctic Fuse 3)',
        'Aether: menu en instellingen herstellen',
        f'NOVA-build {nova_status}',
        'NOVA herstellen (favorieten, skin en Xstraem)',
        'Onderhoud',
        'Diggz add-ons',
        'Expert instellingen',
        'Over deze wizard (versie %s)' % BUILD_VERSION,
    ]
    d = xbmcgui.Dialog()
    while True:
        c = d.select(TITLE, items)
        if c < 0:
            return
        if c == 0:
            ai.install()
        elif c == 1:
            ai.restore()
        elif c == 2:
            ai.fresh_install()
        elif c == 3:
            aether.install()
        elif c == 4:
            aether.restore()
        elif c == 5:
            installer.install()
        elif c == 6:
            installer.restore_nova()
        elif c == 7:
            maintenance.menu()
        elif c == 8:
            diggz.menu()
        elif c == 9:
            _expert_settings()
        elif c == 10:
            _about()


