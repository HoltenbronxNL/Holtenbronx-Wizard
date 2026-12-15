#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Maak build/ai-config.zip en resources/ai-config.zip vanuit build/ai-src."""

import os
import shutil
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, 'build', 'ai-src')
OUT = os.path.join(REPO, 'build', 'ai-config.zip')
BUNDLED = os.path.join(REPO, 'resources', 'ai-config.zip')


def main():
    if os.path.isfile(OUT):
        os.remove(OUT)
    count = 0
    with zipfile.ZipFile(OUT, 'w', zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(SRC):
            dirs[:] = sorted(d for d in dirs if d != '__pycache__')
            for name in sorted(files):
                if name.endswith('.pyc'):
                    continue
                full = os.path.join(root, name)
                arc = os.path.relpath(full, SRC).replace(os.sep, '/')
                zf.write(full, arc)
                count += 1
    shutil.copy2(OUT, BUNDLED)
    print('ai-config.zip: %d bestanden, %d bytes' % (count, os.path.getsize(OUT)))
    print('gekopieerd naar', BUNDLED)


if __name__ == '__main__':
    main()
