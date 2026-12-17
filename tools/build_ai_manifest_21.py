#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bouwt resources/lib/ai_manifest_21.json (Kodi 21.x / Omega) vanuit de
bestaande Kodi 22-manifest en de officiele Omega addons.xml van de Kodi-mirror.

De skin Arctic Zephyr Martian 4.1.13 vereist xbmc.gui 5.18 (Kodi 22). Voor
Kodi 21.2 gebruiken we de compatibele 3.20.13-release (xbmc.gui 5.17).
"""
import gzip
import json
import os
import sys
import urllib.request
import xml.etree.ElementTree as ET

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_MANIFEST = os.path.join(REPO, 'resources', 'lib', 'ai_manifest.json')
OUT = os.path.join(REPO, 'resources', 'lib', 'ai_manifest_21.json')
OMEGA_URL = 'https://mirrors.kodi.tv/addons/omega/addons.xml.gz'
SKIN_ID = 'skin.arctic.zephyr.martian'
SKIN_VERSION = '3.20.13'
SKIN_URL = ('https://github.com/martian89/skin.arctic.zephyr.martian/'
            'releases/download/v%s/skin.arctic.zephyr.martian-%s.zip'
            % (SKIN_VERSION, SKIN_VERSION))

# Voor deze binaries bestaat (nog) geen windows-arm64-build in de Omega-mirror.
# Windows ARM64 draait de x64-build via emulatie; gebruik die als fallback.
EXTRA_PACKAGES = [
    # Verplicht voor script.skinshortcuts 2.x op Kodi 21.
    ('script.module.simpleeval', 'script.skinshortcuts'),
]

NO_WIN_ARM64 = {
    'inputstream.adaptive', 'inputstream.ffmpegdirect', 'inputstream.rtmp',
    'pvr.iptvsimple', 'pvr.plutotv',
}


def omega_versions():
    request = urllib.request.Request(OMEGA_URL, headers={
        'User-Agent': 'Holtenbronx-Wizard/1.6'})
    with urllib.request.urlopen(request, timeout=60) as response:
        raw = response.read()
    if raw[:2] == b'\x1f\x8b':
        raw = gzip.decompress(raw)
    root = ET.fromstring(raw)
    return {addon.get('id'): addon.get('version')
            for addon in root.findall('addon')}


def main():
    versions = omega_versions()
    data = json.load(open(BASE_MANIFEST, encoding='utf-8'))
    packages = []
    missing = []
    changed = []
    base = list(data.get('packages', []))
    for extra_id, before_id in EXTRA_PACKAGES:
        if not any(p.get('id') == extra_id for p in base):
            if extra_id not in versions:
                missing.append(extra_id)
                continue
            entry = {
                'id': extra_id,
                'version': versions[extra_id],
                'paths': {'all': '%s/%s-%s.zip' % (
                    extra_id, extra_id, versions[extra_id])},
            }
            index = next((i for i, p in enumerate(base)
                          if p.get('id') == before_id), len(base))
            base.insert(index, entry)
    for item in base:
        addon_id = item['id']
        version = item.get('version', '')
        paths = dict(item.get('paths', {}))
        if addon_id == SKIN_ID:
            version = SKIN_VERSION
            paths = {'all': SKIN_URL}
        else:
            if addon_id not in versions:
                missing.append(addon_id)
                continue
            omega_version = versions[addon_id]
            if omega_version != version:
                changed.append((addon_id, version, omega_version))
                version = omega_version
                new_paths = {}
                for key in paths:
                    if key == 'all':
                        new_paths[key] = '%s/%s-%s.zip' % (
                            addon_id, addon_id, version)
                    else:
                        new_paths[key] = '%s+%s/%s-%s.zip' % (
                            addon_id, key, addon_id, version)
                for addon_key in list(new_paths):
                    if addon_key == 'windows-arm64' and addon_id in NO_WIN_ARM64:
                        rel = new_paths.get('windows-x86_64')
                        if rel:
                            base = rel.rsplit('/', 1)[-1]
                            new_paths['windows-arm64'] = (
                                '%s+windows-x86_64/%s' % (addon_id, base))
                paths = new_paths
        packages.append({'id': addon_id, 'version': version, 'paths': paths})
    out = {
        'kodi': '21.2',
        'mirror': 'omega',
        'packages': packages,
    }
    with open(OUT, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump(out, handle, indent=2, ensure_ascii=False)
        handle.write('\n')
    print('geschreven:', OUT)
    print('pakketten:', len(packages), 'gewijzigd:', len(changed),
          'ontbreekt:', len(missing))
    for item in changed:
        print('  %s: %s -> %s' % item)
    if missing:
        print('  ONTBREEKT:', ', '.join(missing))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
