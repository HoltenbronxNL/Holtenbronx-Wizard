# -*- coding: utf-8 -*-
"""Holtenbronx Wizard - entry point.

Ondersteunt ook aanroepen zonder menu, bijvoorbeeld vanuit een snelkoppeling:
  plugin://plugin.program.novawizard/?action=ai
  plugin://plugin.program.novawizard/?action=ai&silent=1
  plugin://plugin.program.novawizard/?action=ai&target=21&silent=1
  plugin://plugin.program.novawizard/?action=ai-fresh
  plugin://plugin.program.novawizard/?action=ai-restore
  plugin://plugin.program.novawizard/?action=install        (Aether)
  plugin://plugin.program.novawizard/?action=fresh          (Aether)
  plugin://plugin.program.novawizard/?action=restore        (Aether)
  plugin://plugin.program.novawizard/?action=update
  plugin://plugin.program.novawizard/?action=restart
"""
import os
import sys
import urllib.parse

import xbmcplugin

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'resources', 'lib'))

import aether  # noqa: E402
import ai  # noqa: E402
import diggz  # noqa: E402
import updater  # noqa: E402
import wizard  # noqa: E402

HANDLE = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].lstrip('-').isdigit() else -1


def _params():
    if len(sys.argv) > 2 and sys.argv[2]:
        return dict(urllib.parse.parse_qsl(sys.argv[2].lstrip('?')))
    return {}


def _close_directory():
    """Sluit de pluginmap netjes af, ook als er geen items zijn."""
    if HANDLE >= 0:
        try:
            xbmcplugin.endOfDirectory(HANDLE, succeeded=True, cacheToDisc=False)
        except Exception:
            pass


def main():
    params = _params()
    action = params.get('action')
    if action == 'ai':
        ai.install(silent=params.get('silent') == '1',
                   target=params.get('target'))
    elif action == 'ai-fresh':
        ai.fresh_install(silent=params.get('silent') == '1',
                         target=params.get('target'))
    elif action == 'ai-restore':
        ai.restore()
    elif action == 'install':
        aether.install(silent=params.get('silent') == '1')
    elif action == 'fresh':
        aether.fresh_install(silent=params.get('silent') == '1')
    elif action == 'restore':
        aether.restore()
    elif action == 'update':
        updater.update_once(dry_run=params.get('dry_run') == '1')
    elif action == 'restart':
        aether.restart_kodi()
    elif action == 'diggz':
        diggz.menu()
    else:
        wizard.run()
    _close_directory()


if __name__ == '__main__':
    main()
