#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bouwt de Holtenbronx Kodi-repository.

Genereert `repo/addons.xml` (+ md5) en plaatst de add-on-zips in `repo/`.
Draai dit opnieuw bij een nieuwe versie van de wizard of Xstraem.
"""
import hashlib
import os
import shutil
import sys

REPO = os.path.dirname(os.path.abspath(__file__))

# Xstraem-zip staat lokaal; indien elders, zet het pad op de regel hieronder.
XSTRAEM_ZIP = os.environ.get(
    'XSTRAEM_ZIP',
    r'C:\Users\holte\iptv-player\kodi\plugin.video.xstraem\plugin.video.xstraem-3.7.0.zip')

# (addon_id, versie, pad naar addon.xml, pad naar instal-zip)
ADDONS = [
    ('plugin.program.novawizard', '1.0.0',
     os.path.join(REPO, 'addon.xml'),
     os.path.join(REPO, 'plugin.program.novawizard-1.0.0.zip')),
    ('plugin.video.xstraem', '3.7.0',
     os.path.join(os.path.dirname(XSTRAEM_ZIP), '..', '..', 'plugin.video.xstraem', 'addon.xml'),
     XSTRAEM_ZIP),
]


def _addon_element(xml_path):
    with open(xml_path, encoding='utf-8') as f:
        xml = f.read()
    start = xml.find('<addon')
    end = xml.rfind('</addon>') + len('</addon>')
    if start < 0 or end <= start:
        raise RuntimeError('geen <addon>-element in %s' % xml_path)
    return xml[start:end]


def main():
    out = os.path.join(REPO, 'repo')
    os.makedirs(out, exist_ok=True)

    elements = []
    for addon_id, version, xml_path, zip_path in ADDONS:
        if not os.path.isfile(zip_path):
            print('WAARSCHUWING: zip niet gevonden: %s' % zip_path, file=sys.stderr)
            continue
        if not os.path.isfile(xml_path):
            print('WAARSCHUWING: addon.xml niet gevonden: %s' % xml_path, file=sys.stderr)
            continue
        d = os.path.join(out, addon_id)
        os.makedirs(d, exist_ok=True)
        shutil.copyfile(zip_path, os.path.join(d, '%s-%s.zip' % (addon_id, version)))
        elements.append(_addon_element(xml_path))

    body = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<addons>\n' + '\n'.join(elements) + '\n</addons>\n')
    manifest = os.path.join(out, 'addons.xml')
    with open(manifest, 'w', encoding='utf-8') as f:
        f.write(body)
    with open(manifest + '.md5', 'w', encoding='utf-8') as f:
        f.write(hashlib.md5(body.encode('utf-8')).hexdigest())
    print('OK: repo/addons.xml (%d bytes, %d add-ons)' % (len(body), len(elements)))


if __name__ == '__main__':
    main()
