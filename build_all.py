#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bouwt ALLES met forward-slash paden (Kodi 'install from zip'-vereiste).

- build/nova-build.zip                (de NOVA-build)
- plugin.program.novawizard-1.2.0.zip  (wizard, met build ingebakken)
- repository.holtenbronx-1.0.0.zip     (de repository)
- repo/ (addons.xml + md5 + zips)
"""
import hashlib
import os
import re
import shutil
import zipfile

REPO = os.path.dirname(os.path.abspath(__file__))
TMP = os.environ.get('TEMP', '/tmp')
SKIP_DIRS = {'__pycache__', '.git'}

SKIN_SRC = r'C:\Users\holte\Documents\NOVA-Kodi-Build\Windows-Backup\skin.nova'
XSTRAEM_ADDON_SRC = r'C:\Users\holte\iptv-player\plugin.video.xstraem'
XSTRAEM_REPO_SRC = r'C:\Users\holte\iptv-player\repository.xstraem'
FAV_SRC = r'C:\Users\holte\Documents\NOVA-Kodi-Build\Portable\favourites.xml'
PLAYLISTS_DIR = r'C:\Users\holte\Documents\NOVA-Kodi-Build\Portable\Playlists'
XSTRAEM_ZIP = r'C:\Users\holte\iptv-player\kodi\plugin.video.xstraem\plugin.video.xstraem-3.7.0.zip'


def _zip_tree(stage, zip_path):
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as z:
        for dp, dns, fns in os.walk(stage):
            dns[:] = [d for d in dns if d not in SKIP_DIRS]
            for fn in fns:
                if fn.endswith('.pyc'):
                    continue
                full = os.path.join(dp, fn)
                arc = os.path.relpath(full, stage).replace(os.sep, '/')
                z.write(full, arc)


def _stage():
    d = os.path.join(TMP, 'nova_build_stage')
    if os.path.isdir(d):
        shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    return d


def _addon_element(xml_path):
    with open(xml_path, encoding='utf-8') as f:
        xml = f.read()
    a = xml.find('<addon')
    b = xml.rfind('</addon>') + len('</addon>')
    return xml[a:b]


_ASPECTS = {
    '4:3': '1.33',
    '3:2': '1.50',
    '16:10': '1.60',
    '17:9': '1.89',
    '16:9': '1.78',
    '21:9': '2.37',
    '19.5:9': '2.16',
    '18:9': '2.00',
}


def _prepare_skin(dest):
    """Kodi 22 leest aspect als decimaal en verwacht xbmc.gui 5.18+."""
    ax = os.path.join(dest, 'addon.xml')
    with open(ax, encoding='utf-8') as f:
        xml = f.read()
    xml = xml.replace('version="1.0.0"', 'version="1.2.0"', 1)
    xml = xml.replace(
        'addon="xbmc.gui" version="5.17.0"',
        'addon="xbmc.gui" version="5.18.0"')
    for old, new in _ASPECTS.items():
        xml = xml.replace('aspect="%s"' % old, 'aspect="%s"' % new)
    with open(ax, 'w', encoding='utf-8', newline='\n') as f:
        f.write(xml)


def build_ai_config_zip():
    """Bouw build/ai-config.zip en resources/ai-config.zip vanuit build/ai-src."""
    src = os.path.join(REPO, 'build', 'ai-src')
    out = os.path.join(REPO, 'build', 'ai-config.zip')
    if os.path.isfile(out):
        os.remove(out)
    _zip_tree(src, out)
    shutil.copy2(out, os.path.join(REPO, 'resources', 'ai-config.zip'))
    return out


def _wizard_version(addon_xml='addon.xml'):
    with open(os.path.join(REPO, addon_xml), encoding='utf-8') as f:
        xml = f.read()
    m = re.search(r'<addon[^>]*version="([^"]+)"', xml)
    return m.group(1) if m else '0.0.0'


def build_build_zip():
    s = _stage()
    skin_dst = os.path.join(s, 'skin.nova')
    shutil.copytree(SKIN_SRC, skin_dst)
    _prepare_skin(skin_dst)
    shutil.copy2(os.path.join(REPO, 'skin-settings.xml'), os.path.join(s, 'skin-settings.xml'))
    shutil.copytree(XSTRAEM_ADDON_SRC, os.path.join(s, 'plugin.video.xstraem'))
    shutil.copytree(XSTRAEM_REPO_SRC, os.path.join(s, 'repository.xstraem'))
    shutil.copy2(FAV_SRC, os.path.join(s, 'favourites.xml'))
    pl = os.path.join(s, 'playlists')
    os.makedirs(pl, exist_ok=True)
    for sub in ('video', 'music'):
        d = os.path.join(PLAYLISTS_DIR, sub)
        if os.path.isdir(d):
            for fn in os.listdir(d):
                if fn.endswith('.xsp'):
                    shutil.copy2(os.path.join(d, fn), os.path.join(pl, fn))
    out = os.path.join(REPO, 'build', 'nova-build.zip')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    _zip_tree(s, out)
    return out


def build_wizard_zip():
    res = os.path.join(REPO, 'resources')
    s = _stage()
    wiz = os.path.join(s, 'plugin.program.novawizard')
    os.makedirs(wiz)
    for n in ('addon.xml', 'default.py', 'service.py', 'LICENSE', 'README.md'):
        shutil.copy2(os.path.join(REPO, n), os.path.join(wiz, n))
    shutil.copytree(res, os.path.join(wiz, 'resources'),
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc', 'nova-build.zip'))
    shutil.copy2(os.path.join(REPO, 'build', 'nova-build.zip'),
                 os.path.join(wiz, 'resources', 'nova-build.zip'))
    out = os.path.join(REPO, 'plugin.program.novawizard-%s.zip' % _wizard_version())
    _zip_tree(s, out)
    return out


def build_wizard_kodi21_zip():
    """Bouw een aparte wizard-zip die altijd het Kodi 21 (Omega)-doel kiest."""
    src = build_wizard_zip()
    out = os.path.join(REPO, 'plugin.program.novawizard-%s-kodi21.zip' % _wizard_version())
    with zipfile.ZipFile(src, 'r') as zin, zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            zout.writestr(item, zin.read(item.filename))
        zout.writestr('plugin.program.novawizard/resources/kodi_target.txt', '21\n')
    os.makedirs(os.path.join(REPO, 'kodi', 'plugin.program.novawizard'), exist_ok=True)
    shutil.copy2(out, os.path.join(REPO, 'kodi', 'plugin.program.novawizard', os.path.basename(out)))
    return out


def build_nosnieuws_zip():
    """Bouw de NOS Nieuws add-on zip (lokaal mee in de wizard)."""
    src = os.path.join(REPO, 'build', 'nosnieuws')
    out = os.path.join(REPO, 'kodi', 'plugin.video.nosnieuws',
                       'plugin.video.nosnieuws-1.0.0.zip')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if os.path.isfile(out):
        os.remove(out)
    _zip_tree(src, out)
    shutil.copy2(out, os.path.join(REPO, 'resources',
                                   'plugin.video.nosnieuws-1.0.0.zip'))
    return out


def build_repository_zip():
    s = _stage()
    shutil.copytree(os.path.join(REPO, 'repository.holtenbronx'),
                    os.path.join(s, 'repository.holtenbronx'))
    ver = _wizard_version(os.path.join('repository.holtenbronx', 'addon.xml'))
    out = os.path.join(REPO, 'repository.holtenbronx-%s.zip' % ver)
    _zip_tree(s, out)
    return out


def build_kodi_feed():
    """Werk kodi/ (de updatefeed) bij: zips, iconen, addons.xml en md5.

    Draai dit na build_wizard_zip en build_repository_zip.
    """
    feed = os.path.join(REPO, 'kodi', 'addons.xml')
    with open(feed, encoding='utf-8') as f:
        body = f.read()
    for aid, src in (('plugin.program.novawizard', REPO),
                     ('repository.holtenbronx', os.path.join(REPO, 'repository.holtenbronx'))):
        ax = os.path.join(src, 'addon.xml')
        name = '%s-%s.zip' % (aid, _wizard_version(ax))
        dst = os.path.join(REPO, 'kodi', aid)
        os.makedirs(dst, exist_ok=True)
        shutil.copy2(os.path.join(REPO, name), os.path.join(dst, name))
        element = _addon_element(ax)
        # Kodi haalt iconen los op, nog voor de add-on is geinstalleerd.
        for path in re.findall(r'<(?:icon|fanart)>([^<]+)<', element):
            os.makedirs(os.path.dirname(os.path.join(dst, path)), exist_ok=True)
            shutil.copy2(os.path.join(src, path), os.path.join(dst, path))
        old = re.compile(r'<addon id="%s".*?</addon>' % re.escape(aid), re.S)
        if old.search(body):
            body = old.sub(lambda _m: element, body, count=1)
        else:
            body = body.replace('</addons>', element + '\n</addons>')
    with open(feed, 'w', encoding='utf-8', newline='\n') as f:
        f.write(body)
    with open(feed + '.md5', 'w', encoding='utf-8') as f:
        f.write(hashlib.md5(body.encode('utf-8')).hexdigest())
    return feed


def build_repo_dir():
    out = os.path.join(REPO, 'repo')
    if os.path.isdir(out):
        shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    wiz_ver = _wizard_version()
    items = [
        ('plugin.program.novawizard', wiz_ver,
         os.path.join(REPO, 'plugin.program.novawizard-%s.zip' % wiz_ver),
         os.path.join(REPO, 'addon.xml')),
        ('plugin.video.xstraem', '3.7.0', XSTRAEM_ZIP,
         os.path.join(XSTRAEM_ADDON_SRC, 'addon.xml')),
    ]
    els = []
    for aid, ver, zp, ax in items:
        d = os.path.join(out, aid)
        os.makedirs(d, exist_ok=True)
        shutil.copy2(zp, os.path.join(d, '%s-%s.zip' % (aid, ver)))
        els.append(_addon_element(ax))
    body = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<addons>\n'
            + '\n'.join(els) + '\n</addons>\n')
    m = os.path.join(out, 'addons.xml')
    with open(m, 'w', encoding='utf-8') as f:
        f.write(body)
    with open(m + '.md5', 'w', encoding='utf-8') as f:
        f.write(hashlib.md5(body.encode('utf-8')).hexdigest())
    return out


if __name__ == '__main__':
    old = os.path.join(REPO, 'plugin.program.novawizard-1.1.0.zip')
    if os.path.isfile(old):
        os.remove(old)
    bundled = os.path.join(REPO, 'resources', 'nova-build.zip')
    if os.path.isfile(bundled):
        os.remove(bundled)
    print('ai config    :', os.path.basename(build_ai_config_zip()))
    print('build zip    :', os.path.basename(build_build_zip()))
    print('wizard zip   :', os.path.basename(build_wizard_zip()))
    print('kodi21 zip   :', os.path.basename(build_wizard_kodi21_zip()))
    print('repository zip:', os.path.basename(build_repository_zip()))
    print('kodi feed    :', build_kodi_feed())
    print('repo dir     :', build_repo_dir())
