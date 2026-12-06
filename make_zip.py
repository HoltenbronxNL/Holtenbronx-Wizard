#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bouwt de add-on-zips met forward-slash paden (zoals Kodi 'install from zip' vereist)."""
import os
import shutil
import zipfile

REPO = os.path.dirname(os.path.abspath(__file__))
STAGE = os.path.join(os.environ.get('TEMP', '/tmp'), 'novawizard_zips')


def _zip_forward(addon_id, version):
    """Zip de staging-map (STAGE) met forward-slash paden."""
    zp = os.path.join(REPO, '%s-%s.zip' % (addon_id, version))
    with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
        for dp, dns, fns in os.walk(STAGE):
            dns[:] = [d for d in dns if d != '__pycache__']
            for fn in fns:
                if fn.endswith('.pyc'):
                    continue
                full = os.path.join(dp, fn)
                arc = os.path.relpath(full, STAGE).replace(os.sep, '/')
                z.write(full, arc)
    return zp


def main():
    if os.path.isdir(STAGE):
        shutil.rmtree(STAGE, ignore_errors=True)
    os.makedirs(STAGE)

    # 1) de wizard (bronbestanden staan direct in de repo-root)
    wiz = os.path.join(STAGE, 'plugin.program.novawizard')
    os.makedirs(wiz)
    for name in ('addon.xml', 'default.py', 'LICENSE', 'README.md'):
        shutil.copy2(os.path.join(REPO, name), os.path.join(wiz, name))
    shutil.copytree(os.path.join(REPO, 'resources'), os.path.join(wiz, 'resources'),
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    w = _zip_forward('plugin.program.novawizard', '1.1.0')
    print('wizard zip:', os.path.relpath(w, REPO))

    # 2) de repository
    shutil.rmtree(STAGE, ignore_errors=True)
    os.makedirs(STAGE)
    shutil.copytree(os.path.join(REPO, 'repository.holtenbronx'),
                    os.path.join(STAGE, 'repository.holtenbronx'),
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    r = _zip_forward('repository.holtenbronx', '1.0.0')
    print('repository zip:', os.path.relpath(r, REPO))


if __name__ == '__main__':
    main()
