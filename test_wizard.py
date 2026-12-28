#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Test-script voor de Holtenbronx Wizard v2.0.1.

Run dit VOOR installatie op je PC om te verifiëren dat de zip intact is.
Dit script controleert:
1. Zip-integriteit (geen corrupte bestanden)
2. Versie-correctheid (moet 1.6.1 zijn)
3. Syntax-check van alle Python-modules
4. Aanwezigheid van kritieke fixes (temp-fallback, long-path, hash-staging, AI-build)

Gebruik: python test_wizard.py
"""

import ast
import hashlib
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

ZIP_PATH = 'plugin.program.novawizard-2.0.1.zip'
KODI21_ZIP = 'plugin.program.novawizard-2.0.1-kodi21.zip'
EXPECTED_VERSION = '2.0.1'


def test_zip_integrity():
    """Controleer dat de zip leesbaar is en alle bestanden bevat."""
    print('[TEST 1] Zip-integriteit...')
    if not os.path.isfile(ZIP_PATH):
        print('  FOUT: %s bestaat niet!' % ZIP_PATH)
        return False

    try:
        z = zipfile.ZipFile(ZIP_PATH)
        bad = z.testzip()
        if bad:
            print('  FOUT: corrupt bestand in zip: %s' % bad)
            return False
        names = z.namelist()
        print('  OK: %d bestanden in zip' % len(names))
        return True
    except Exception as exc:
        print('  FOUT: zip is corrupt: %s' % exc)
        return False


def test_version():
    """Controleer dat de addon-versie klopt."""
    print('[TEST 2] Versie-check...')
    z = zipfile.ZipFile(ZIP_PATH)
    xml = z.read('plugin.program.novawizard/addon.xml').decode()
    m = re.search(r'<addon[^>]*version="([^"]+)"', xml)
    if not m:
        print('  FOUT: geen versie in addon.xml gevonden')
        return False
    ver = m.group(1)
    if ver != EXPECTED_VERSION:
        print('  FOUT: versie %s, verwacht %s' % (ver, EXPECTED_VERSION))
        return False
    print('  OK: versie %s' % ver)
    return True


def test_syntax():
    """Controleer syntax van alle Python-modules."""
    print('[TEST 3] Syntax-check modules...')
    modules = ['aether.py', 'ai.py', 'diggz.py', 'installer.py',
               'maintenance.py', 'updater.py', 'wizard.py']
    z = zipfile.ZipFile(ZIP_PATH)
    for mod in modules:
        try:
            src = z.read('plugin.program.novawizard/resources/lib/%s' % mod).decode()
            ast.parse(src)
            print('  OK: %s' % mod)
        except Exception as exc:
            print('  FOUT: %s heeft syntax-error: %s' % (mod, exc))
            return False
    return True


def test_fixes():
    """Controleer dat kritieke Xbox-fixes aanwezig zijn."""
    print('[TEST 4] Xbox-fixes...')
    z = zipfile.ZipFile(ZIP_PATH)

    # Check 1: temp-fallback in aether.py
    aether = z.read('plugin.program.novawizard/resources/lib/aether.py').decode()
    if '_resolve_temp' not in aether:
        print('  FOUT: _resolve_temp ontbreekt in aether.py')
        return False
    print('  OK: temp-fallback aanwezig')

    # Check 1b: herstart zonder subprocess (Kodi mist soms _winapi.CreateProcess)
    if 'import subprocess' in aether or 'subprocess.Popen(' in aether:
        print('  FOUT: subprocess nog aanwezig in aether.py')
        return False
    print('  OK: herstart zonder subprocess aanwezig')

    # Check 2: long-path extract
    if '_extract_zip' not in aether:
        print('  FOUT: _extract_zip ontbreekt in aether.py')
        return False
    print('  OK: long-path unzip aanwezig')

    # Check 3: hash-staging namen
    if 'hashlib.md5' not in aether:
        print('  FOUT: hash-staging ontbreekt in aether.py')
        return False
    print('  OK: hash-staging aanwezig')

    # Check 4: diagnose in maintenance.py
    maint = z.read('plugin.program.novawizard/resources/lib/maintenance.py').decode()
    if 'def diagnose' not in maint:
        print('  FOUT: diagnose ontbreekt in maintenance.py')
        return False
    print('  OK: diagnose-functie aanwezig')

    # Check 5: NOVA-herstel in installer.py
    inst = z.read('plugin.program.novawizard/resources/lib/installer.py').decode()
    if 'restore_nova' not in inst:
        print('  FOUT: restore_nova ontbreekt in installer.py')
        return False
    print('  OK: NOVA-herstel aanwezig')

    # Check 6: AI-buildmodule en manifest
    ai = z.read('plugin.program.novawizard/resources/lib/ai.py').decode()
    for needle in ('SKIN_ID', 'ai-config.zip', 'def fresh_install', 'def _known', 'plugin.video.xstraem'):
        if needle not in ai:
            print('  FOUT: %s ontbreekt in ai.py' % needle)
            return False
    manifest = json.loads(z.read('plugin.program.novawizard/resources/lib/ai_manifest.json').decode())
    ids = {p['id'] for p in manifest.get('packages', [])}
    for required in ('skin.arctic.zephyr.martian', 'plugin.video.themoviedb.helper',
                     'script.skinshortcuts', 'script.skinvariables',
                     'inputstream.adaptive', 'pvr.iptvsimple'):
        if required not in ids:
            print('  FOUT: %s ontbreekt in ai_manifest.json' % required)
            return False
    if 'script.module.pil' in ids:
        print('  FOUT: script.module.pil hoort niet in manifest (Kodi-provided)')
        return False
    print('  OK: AI-buildmodule en manifest (%d pakketten)' % len(ids))

    # Check 7: AI-configzip in de wizard
    import io
    with zipfile.ZipFile(io.BytesIO(z.read('plugin.program.novawizard/resources/ai-config.zip'))) as cz:
        names = set(cz.namelist())
        for required in ('ai-version.json', 'favourites.xml',
                         'addon_data/skin.arctic.zephyr.martian/settings.xml',
                         'addon_data/script.skinshortcuts/skin.arctic.zephyr.martian.userdata.json',
                         'addon_data/plugin.video.themoviedb.helper/players/xstraem.json'):
            if required not in names:
                print('  FOUT: %s ontbreekt in ai-config.zip' % required)
                return False
        raw_cfg = cz.read('addon_data/script.skinshortcuts/skin.arctic.zephyr.martian.userdata.json').decode()
        data = json.loads(raw_cfg)
        if 'discover.widgets' not in data.get('menus', {}):
            print('  FOUT: AI widgets ontbreken in skinshortcuts-config')
            return False
    print('  OK: ai-config.zip compleet')

    # Check 8: service.py aanwezig (nodig voor auto-install/updates)
    if 'plugin.program.novawizard/service.py' not in z.namelist():
        print('  FOUT: service.py ontbreekt in de wizard-zip')
        return False
    print('  OK: service.py aanwezig')

    # Check 9: AI VPN is uit de build verwijderd en oude installaties worden opgeruimd
    if 'plugin.program.aivpn-1.0.1.zip' in z.namelist():
        print('  FOUT: AI VPN-zip hoort niet meer in de wizard-zip')
        return False
    if 'def _remove_vpn' not in ai or 'plugin.program.aivpn' not in ai:
        print('  FOUT: opruimen van oude AI VPN ontbreekt in ai.py')
        return False
    mainmenu = data.get('menus', {}).get('mainmenu', {}).get('items', [])
    if any(item.get('name') == 'vpn' for item in mainmenu) or 'vpn.widgets' in data.get('menus', {}):
        print('  FOUT: VPN staat nog in het hoofdmenu of widgets')
        return False
    if not any(item.get('label') == 'Verder kijken (Xstraem)'
               for item in data.get('menus', {}).get('discover.widgets', {}).get('items', [])):
        print('  FOUT: Xstraem widget ontbreekt in de build-config')
        return False
    print('  OK: AI VPN verwijderd en Xstraem-widgets aanwezig')

    # Check 10: Kodi 21.2-ondersteuning (Omega-manifest, skin 3.20.13 en
    # klassiek Skin Shortcuts-formaat voor script.skinshortcuts 2.x)
    if 'plugin.program.novawizard/resources/lib/ai_manifest_21.json' not in z.namelist():
        print('  FOUT: ai_manifest_21.json ontbreekt in de wizard-zip')
        return False
    manifest21 = json.loads(z.read(
        'plugin.program.novawizard/resources/lib/ai_manifest_21.json').decode())
    p21 = {p['id']: p for p in manifest21.get('packages', [])}
    if p21.get('skin.arctic.zephyr.martian', {}).get('version') != '3.20.13':
        print('  FOUT: Kodi 21-manifest gebruikt niet skin 3.20.13')
        return False
    if p21.get('plugin.video.themoviedb.helper', {}).get('version') != '5.4.16':
        print('  FOUT: Kodi 21-manifest gebruikt niet TMDb Helper 5.4.16')
        return False
    if 'script.module.simpleeval' not in p21:
        print('  FOUT: script.module.simpleeval ontbreekt in Kodi 21-manifest')
        return False
    for needle in ('ai_manifest_21.json', 'def target_label', 'KODI_MAJOR',
                   'MIRROR_BASE_21'):
        if needle not in ai:
            print('  FOUT: %s ontbreekt in ai.py' % needle)
            return False
    with zipfile.ZipFile(io.BytesIO(z.read('plugin.program.novawizard/resources/ai-config.zip'))) as cz3:
        for required in (
                'addon_data/script.skinshortcuts/skin.arctic.zephyr.martian-mainmenu.DATA.xml',
                'addon_data/script.skinshortcuts/skin.arctic.zephyr.martian.properties'):
            if required not in cz3.namelist():
                print('  FOUT: %s ontbreekt in ai-config.zip' % required)
                return False
        legacy_xml = cz3.read('addon_data/script.skinshortcuts/skin.arctic.zephyr.martian-mainmenu.DATA.xml').decode()
        props = json.loads(cz3.read(
            'addon_data/script.skinshortcuts/skin.arctic.zephyr.martian.properties').decode())
        if not any(row[2] == 'widgetPath' for row in props):
            print('  FOUT: widgetPath ontbreekt in klassieke skin-shortcuts-properties')
            return False
    print('  OK: Kodi 21.2-ondersteuning (Omega + legacy Skin Shortcuts) aanwezig')

    # Check 11: Xbox/UWP-fixes
    if 'def is_uwp()' not in aether or 'RestartApp' not in aether:
        print('  FOUT: UWP-detectie of RestartApp ontbreekt in aether.py')
        return False
    if 'BINARY_ADDONS' not in ai or 'aether.is_uwp()' not in ai:
        print('  FOUT: UWP-over-slag binaire add-ons ontbreekt in ai.py')
        return False
    plat = ai.split('def _platform_key()')[1].split('def _package_url')[0]
    nt_part = plat.split('if is_nt:')[1].split('import platform')[0]
    if 'platform.machine()' in nt_part:
        print('  FOUT: platform.machine() wordt op Windows/Xbox aangeroepen')
        return False
    print('  OK: Xbox/UWP-fixes aanwezig (binaire add-ons, herstart)')
    if not os.path.isfile(KODI21_ZIP):
        # mag ontbreken als alleen de universele zip getest wordt
        print('  WAARSCHUWING: %s ontbreekt (alleen universele zip getest)' % KODI21_ZIP)
    else:
        with zipfile.ZipFile(KODI21_ZIP) as kz:
            if kz.testzip() is not None:
                print('  FOUT: Kodi 21-zip is corrupt')
                return False
            if kz.read('plugin.program.novawizard/resources/kodi_target.txt').decode().strip() != '21':
                print('  FOUT: kodi_target.txt in Kodi 21-zip is niet 21')
                return False
            if 'plugin.program.novawizard/addon.xml' not in kz.namelist():
                print('  FOUT: addon.xml ontbreekt in Kodi 21-zip')
                return False
        print('  OK: aparte Kodi 21-zip aanwezig en geldig')
    # Check 12: Nederlandse nieuws (NOS) i.p.v. Duitse nieuws-add-ons
    if 'plugin.video.nosnieuws' not in ai or '_remove_german_news' not in ai:
        print('  FOUT: NOS Nieuws of opruimen Duitse nieuws-add-ons ontbreekt in ai.py')
        return False
    if 'plugin.program.novawizard/resources/plugin.video.nosnieuws-1.0.0.zip' not in z.namelist():
        print('  FOUT: NOS Nieuws-zip ontbreekt in de wizard-zip')
        return False
    for de in ('plugin.video.ardaktuell', 'plugin.video.ardmediathek_de',
               'plugin.video.sportschau'):
        if de in ids or de in p21:
            print('  FOUT: Duitse nieuws-add-on %s staat nog in manifest' % de)
            return False
    if 'plugin.video.nosnieuws' not in raw_cfg:
        print('  FOUT: NOS Nieuws ontbreekt in de build-menuconfig')
        return False
    for de in ('ardaktuell', 'ardmediathek', 'sportschau'):
        if de in raw_cfg.lower():
            print('  FOUT: Duitse nieuwswidget %s staat nog in config' % de)
            return False
    if 'plugin.video.nosnieuws' not in legacy_xml:
        print('  FOUT: NOS Nieuws ontbreekt in Kodi 21-menu')
        return False
    print('  OK: Nederlandse NOS-nieuws i.p.v. Duitse nieuws-add-ons')


    return True


def test_feed():
    """Controleer dat de updatefeed dezelfde versies aanbiedt als de add-ons."""
    print('[TEST 5] Updatefeed...')
    with open('kodi/addons.xml', 'rb') as f:
        raw = f.read()
    with open('kodi/addons.xml.md5', encoding='utf-8') as f:
        if f.read().strip() != hashlib.md5(raw).hexdigest():
            print('  FOUT: addons.xml.md5 klopt niet')
            return False
    feed = {a.get('id'): a.get('version') for a in ET.fromstring(raw)}
    for source in ('addon.xml', 'repository.holtenbronx/addon.xml'):
        addon = ET.parse(source).getroot()
        aid, ver = addon.get('id'), addon.get('version')
        if feed.get(aid) != ver:
            print('  FOUT: feed biedt %s %s aan, verwacht %s' % (aid, feed.get(aid), ver))
            return False
        with zipfile.ZipFile('kodi/%s/%s-%s.zip' % (aid, aid, ver)) as z:
            if ET.fromstring(z.read('%s/addon.xml' % aid)).get('version') != ver:
                print('  FOUT: verkeerde versie in de zip van %s' % aid)
                return False
            for asset in ('icon', 'fanart'):
                path = addon.findtext('.//assets/' + asset)
                with open('kodi/%s/%s' % (aid, path), 'rb') as f:
                    if f.read() != z.read('%s/%s' % (aid, path)):
                        print('  FOUT: %s van %s wijkt af' % (asset, aid))
                        return False
        print('  OK: %s %s' % (aid, ver))
    return True


def main():
    print('=' * 60)
    print('Holtenbronx Wizard v2.0.1 - Installatie-test')
    print('=' * 60)

    tests = [test_zip_integrity, test_version, test_syntax, test_fixes, test_feed]
    passed = 0
    for test in tests:
        if test():
            passed += 1
        else:
            print('\nTEST MISLUKT — installeer deze zip NIET op Kodi!')
            sys.exit(1)

    print('\n' + '=' * 60)
    print('ALLE %d TESTS PASS — zip is klaar voor installatie' % len(tests))
    print('=' * 60)
    print('\nJe kunt deze zip nu installeren op Kodi via:')
    print('  Instellingen -> Add-ons -> Install from zip file')


if __name__ == '__main__':
    main()
