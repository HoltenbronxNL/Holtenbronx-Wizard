# -*- coding: utf-8 -*-
"""NOS Nieuws voor Kodi: Nederlandse nieuws- en nieuwsvideo's via de NOS-feeds."""

import html
import os
import re
import sys
from urllib.parse import parse_qsl, quote, urlencode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

import xbmcaddon
import xbmcgui
import xbmcplugin

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
      'Holtenbronx-NOS-Nieuws/1.0')
FEEDS = [
    ('videos', 'NOS Video', 'nosnieuwsvideo'),
    ('algemeen', 'NOS Nieuws', 'nosnieuwsalgemeen'),
    ('binnenland', 'Binnenland', 'nosnieuwsbinnenland'),
    ('buitenland', 'Buitenland', 'nosnieuwsbuitenland'),
    ('economie', 'Economie', 'nosnieuwseconomie'),
    ('tech', 'Tech', 'nosnieuwstech'),
    ('politiek', 'Politiek', 'nosnieuwspolitiek'),
    ('opmerkelijk', 'Opmerkelijk', 'nosnieuwsopmerkelijk'),
]
HLS_RE = re.compile(
    r'"mimetype"\s*:\s*"application/vnd\.apple\.mpegurl"\s*,\s*'
    r'"url"\s*:\s*"([^"]+)"')
HLS_FALLBACK_RE = re.compile(
    r'https://resolver\.streaming\.api\.nos\.nl/stream\?[^"\\]+'
    r'profile=hls_unencrypted[^"\\]*')


def _addon_path():
    try:
        return xbmcaddon.Addon().getAddonInfo('path')
    except Exception:
        return os.path.dirname(os.path.abspath(__file__))


def _fetch(url, timeout=20):
    req = Request(url, headers={
        'User-Agent': UA,
        'Accept-Language': 'nl-NL,nl;q=0.9',
        'Accept': 'application/rss+xml, application/xml, text/xml, text/html, */*',
    })
    with urlopen(req, timeout=timeout) as response:
        return response.read()


def _clean(text):
    text = html.unescape(text or '')
    text = re.sub(r'<[^>]+>', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def _decode_url(url):
    url = url.replace('\\u0026', '&').replace('\\/', '/')
    return html.unescape(url)


def _stream_url(article_url):
    page = _fetch(article_url).decode('utf-8', 'ignore')
    match = HLS_RE.search(page) or HLS_FALLBACK_RE.search(page)
    if not match:
        return None
    return _decode_url(match.group(1) if match.groups() else match.group(0))


def _entry_art(item):
    thumb = ''
    enclosure = item.find('enclosure')
    if enclosure is not None:
        thumb = enclosure.get('url') or ''
    fanart = os.path.join(_addon_path(), 'fanart.jpg')
    art = {'fanart': fanart, 'icon': os.path.join(_addon_path(), 'icon.png')}
    if thumb:
        art['thumb'] = thumb
        art['icon'] = thumb
    return art


def _feed_items(feed_name):
    data = _fetch('https://feeds.nos.nl/%s' % feed_name)
    root = ET.fromstring(data)
    items = []
    for item in root.findall('./channel/item'):
        title = _clean(item.findtext('title', ''))
        link = (item.findtext('link', '') or '').strip()
        desc = _clean(item.findtext('description', ''))
        duration = _clean(item.findtext('{http://www.itunes.com/dtds/podcast-1.0.dtd}duration', ''))
        if not title or not link:
            continue
        items.append({
            'title': title,
            'link': link,
            'desc': desc,
            'duration': duration,
            'art': _entry_art(item),
        })
    return items


def _plugin_url(base, **params):
    return base + '?' + urlencode(params)


def _show_menu(handle, base):
    for key, label, _feed in FEEDS:
        li = xbmcgui.ListItem(label=label)
        path = os.path.join(_addon_path(), 'icon.png')
        li.setArt({'icon': path, 'thumb': path,
                   'fanart': os.path.join(_addon_path(), 'fanart.jpg')})
        xbmcplugin.addDirectoryItem(
            handle, _plugin_url(base, mode='list', feed=key), li, isFolder=True)
    xbmcplugin.setPluginCategory(handle, 'NOS Nieuws')
    xbmcplugin.setContent(handle, 'videos')
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)


def _show_list(handle, base, feed_key):
    feed = next((f for f in FEEDS if f[0] == feed_key), FEEDS[0])
    title = feed[1]
    feed_name = feed[2]
    try:
        items = _feed_items(feed_name)
    except Exception as exc:
        xbmcgui.Dialog().notification('NOS Nieuws', 'Feed niet bereikbaar: %s' % exc,
                                      xbmcgui.NOTIFICATION_WARNING, 4000)
        items = []
    for item in items:
        li = xbmcgui.ListItem(label=item['title'])
        li.setArt(item['art'])
        info = {'title': item['title'], 'plot': item['desc'], 'mediatype': 'video',
                'mediatype': 'video'}
        if item['duration']:
            info['duration'] = item['duration']
        li.setInfo('video', info)
        li.setProperty('IsPlayable', 'true')
        target = _plugin_url(base, mode='play', link=item['link'],
                             title=item['title'], desc=item['desc'])
        xbmcplugin.addDirectoryItem(handle, target, li, isFolder=False)
    xbmcplugin.setPluginCategory(handle, title)
    xbmcplugin.setContent(handle, 'videos')
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)


def _play(handle, params):
    link = params.get('link', '')
    title = params.get('title', 'NOS Nieuws')
    desc = params.get('desc', '')
    stream = None
    if link:
        try:
            stream = _stream_url(link)
        except Exception as exc:
            xbmcgui.Dialog().notification('NOS Nieuws', 'Video niet bereikbaar: %s' % exc,
                                          xbmcgui.NOTIFICATION_WARNING, 4000)
    if stream:
        li = xbmcgui.ListItem(path=stream)
        li.setMimeType('application/vnd.apple.mpegurl')
        li.setContentLookup(False)
        li.setProperty('IsPlayable', 'true')
        xbmcplugin.setResolvedUrl(handle, True, li)
    else:
        if desc:
            xbmcgui.Dialog().ok(title, desc)
        else:
            xbmcgui.Dialog().notification('NOS Nieuws', 'Geen video bij dit artikel.',
                                          xbmcgui.NOTIFICATION_INFO, 3000)
        xbmcplugin.setResolvedUrl(handle, False, xbmcgui.ListItem())


def main():
    base = sys.argv[0]
    handle = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].lstrip('-').isdigit() else -1
    query = sys.argv[2] if len(sys.argv) > 2 else ''
    params = dict(parse_qsl(query.lstrip('?'), keep_blank_values=True))
    mode = params.get('mode', 'menu')
    if mode == 'list':
        _show_list(handle, base, params.get('feed', 'videos'))
    elif mode == 'play':
        _play(handle, params)
    else:
        _show_menu(handle, base)


if __name__ == '__main__':
    main()
