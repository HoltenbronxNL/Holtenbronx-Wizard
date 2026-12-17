#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Zet de AI skinshortcuts-JSON (script.skinshortcuts 3.x / Kodi 22) om naar
het klassieke .DATA.xml + .properties formaat voor script.skinshortcuts 2.x
op Kodi 21 (Omega). Beide formaten staan daarna in ai-config.zip.
"""

import json
import os
import re
import unicodedata
import xml.etree.ElementTree as ET

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, 'build', 'ai-src', 'addon_data', 'script.skinshortcuts')
SKIN_ID = 'skin.arctic.zephyr.martian'
JSON_FILE = os.path.join(SRC, SKIN_ID + '.userdata.json')
XML_OUT = os.path.join(SRC, SKIN_ID + '-mainmenu.DATA.xml')
PROPS_OUT = os.path.join(SRC, SKIN_ID + '.properties')

REPLACE1 = re.compile(r"[']+")
REPLACE2 = re.compile(r'[^-a-z0-9]+')
REMOVE = re.compile(r'-{2,}')


def slugify(text):
    text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode('ascii')
    text = text.lower()
    text = REPLACE1.sub('', text)
    text = REPLACE2.sub('-', text)
    text = REMOVE.sub('-', text).strip('-')
    return text


def addon_label_id(action):
    """Nabootsing van DataFunctions._get_addon_label_id()."""
    try:
        if action.startswith('RunAddOn(') and ',' not in action:
            return action[9:-1]
        if action.startswith('RunScript(') and ',' not in action:
            return action[10:-1]
        if 'plugin://' in action and '?' not in action:
            return action[15:-1].split(',')[1].replace('"', '')[9:]
    except Exception:
        return None
    return None


def label_id(label, action):
    nice = slugify(label.replace(' ', '').lower())
    addon = addon_label_id(action)
    return addon if addon is not None else nice


def widget_props(item, main_label):
    props = dict(item.get('properties') or {})
    path = props.get('widgetPath', '')
    target = props.get('widgetTarget', '')
    wtype = props.get('widgetType', '')
    aspect = props.get('widgetAspect', 'Poster')
    limit = props.get('widgetLimit', '')
    name = item.get('label') or main_label
    if path == 'favourites://':
        widget = 'Favourites'
    elif path in ('Systeminfo', 'Settings'):
        widget = path.lower()
    elif path.startswith('Weather'):
        widget = 'weather'
        path = 'Weather'
        wtype = wtype or 'weather'
        target = target or ''
        aspect = 'Square'
    elif path.startswith('pvr://'):
        widget = 'Library'
    elif path.startswith('plugin://'):
        widget = 'Addon'
    else:
        widget = 'Addon'
    entries = [
        ('widget', widget),
        ('widgetName', name),
        ('widgetPath', path),
        ('widgetAspect', aspect),
    ]
    if wtype:
        entries.append(('widgetType', wtype))
    if target:
        entries.append(('widgetTarget', target))
    if limit:
        entries.append(('widgetLimit', limit))
    return entries


def main():
    with open(JSON_FILE, encoding='utf-8') as handle:
        data = json.load(handle)
    menus = data.get('menus') or {}
    main = menus.get('mainmenu') or {}
    items = sorted(main.get('items') or [], key=lambda it: it.get('position', 0))

    root = ET.Element('shortcuts')
    properties = []
    for item in items:
        name = item.get('name', '')
        label = item.get('label', name)
        actions = item.get('actions') or []
        action = actions[0].get('action', '') if actions else 'noop'
        icon = item.get('icon') or 'DefaultShortcut.png'
        visible = item.get('visible') or ''

        shortcut = ET.SubElement(root, 'shortcut')
        ET.SubElement(shortcut, 'label').text = label
        ET.SubElement(shortcut, 'label2').text = 'AI Holtenbronx'
        ET.SubElement(shortcut, 'defaultID').text = name
        ET.SubElement(shortcut, 'icon').text = icon
        ET.SubElement(shortcut, 'thumb')
        ET.SubElement(shortcut, 'action').text = action
        if visible:
            ET.SubElement(shortcut, 'visible').text = visible

        lid = label_id(label, action)
        widgets = (menus.get(name + '.widgets') or {}).get('items') or []
        if widgets:
            for prop, value in widget_props(widgets[0], label):
                properties.append(['mainmenu', lid, prop, value])

    tree = ET.ElementTree(root)
    try:
        ET.indent(tree, space='    ')
    except Exception:
        pass
    tree.write(XML_OUT, encoding='utf-8', xml_declaration=True)
    with open(PROPS_OUT, 'w', encoding='utf-8') as handle:
        json.dump(properties, handle, indent=4, ensure_ascii=False)
    print('geschreven:', XML_OUT)
    print('geschreven:', PROPS_OUT, '(%d properties)' % len(properties))
    print('labelIDs:', [label_id(it.get('label', it.get('name', '')),
                                 ((it.get('actions') or [{}])[0].get('action', '')))
                        for it in items])


if __name__ == '__main__':
    main()
