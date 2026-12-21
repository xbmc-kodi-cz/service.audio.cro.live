import sys

import xbmcplugin, xbmcgui
from service import api_url, pastdays, futudays, LANG, addon, addonname, fanart, dictfile, favfile, favscript
from service import jsonrequest, xmlrequest, get_date_range, create_m3u,  get_stations, convert
from service import log
from json import load, dump, loads, dumps
from datetime import datetime as dt
from datetime import timedelta as td
from datetime import timezone as tz
from os.path import isfile, getmtime, join
from xml.etree import ElementTree
from itertools import groupby
from email.utils import parsedate_to_datetime
import czech_sort

MIN_DATE = dt.min.replace(tzinfo=tz.utc)
from urllib.parse import parse_qsl, quote, urlencode

params = dict(parse_qsl(sys.argv[2].lstrip('?'), keep_blank_values = True))
method = params.get('method')
handle = int(sys.argv[1])
__url__ = sys.argv[0]


def write_playlist(filepath):
    stations = get_stations()
    if not stations:
        return "ERROR 1"
    create_m3u(stations, filepath)
    return "1"

def write_epg(filepath):
    stations = get_stations()
    if not stations:
        return "ERROR 1"
    epg = []
    for d in get_date_range(pastdays, futudays):
        url = api_url + "schedule/day/" + d + ".json"
        jsondata = jsonrequest(url)
        if jsondata and 'data' in jsondata:
            epg.append(jsondata['data'])
    if epg:
        stats = [(i[0],i[1]) for i in stations]
        convert(stats, epg, filepath)
        return "1"
    return "ERROR 2"

def timestr(t):
    T = t.index('T')
    return t[T + 1:T + 6]


def to_seconds(timestr):
    seconds= 0
    for part in timestr.split(':'):
        try:
            seconds= seconds*60 + int(part, 10)
        except:
            return 0
    return seconds
 

def get_poddata():
    data = xmlrequest("https://api.mujrozhlas.cz/rss/podcasts.rss")
    tree = ElementTree.fromstring(data)
    if isfile(dictfile):
        with open(dictfile, "r") as read_file:
            imagedata = load(read_file)
            log(imagedata)
    else:
        imagedata = None
    poddata = []
    for item in tree.iter('item'):
        link = item.find('link').text
        if link is not None:
            poditem = {}
            poditem['link'] = link
            poditem['title'] = item.find('title').text if item.find('title').text is not None else "???"
            poditem['description'] = item.find('description').text if item.find('description').text is not None else "???"
            if imagedata is not None and link in imagedata:
                poditem['image'] = imagedata[link]
            poddata.append(poditem)
    poddata.sort(key = lambda x: czech_sort.key(x['title'][0]))
    return poddata

def addContext(li, title):
    if isfile(favfile):
        try:
            with open(favfile, "r") as read_file:
                favdata = load(read_file)
        except:
            favdata = []
    else:
        favdata = []
    if title in favdata:
        label = LANG(30209)
        action = "remove"
    else:
        label = LANG(30208)
        action = "add"
    cm = [(label, "RunScript({},{},{})".format(favscript, '"{}"'.format(title), action)),]
    li.addContextMenuItems(cm)


if method in ('epg', 'playlist'):
    message = 'ERROR 0'
    try:
        if method == 'epg':
            message = write_epg(params.get('output'))
        elif method == 'playlist':
            message = write_playlist(params.get('output'))
    except Exception as e:
        message = str(e)
    xbmcplugin.addDirectoryItem(handle, quote(message), xbmcgui.ListItem())
    xbmcplugin.endOfDirectory(handle, succeeded = True)

elif method == 'groups':
    poddata = get_poddata()
    key = params.get('key')
    grps = [list(ele) for i, ele in groupby(poddata, lambda x: x['title'][0])]
    grp = [i for i in grps if i[0]['title'][0]==key][0]
    for i in grp:
        title = i['title']
        li = xbmcgui.ListItem(title, path = i['link'], offscreen=True)
        li.setArt({'fanart':fanart, 'icon':i['image'] if 'image' in i else 'DefaultFolder.png'})
        vinfo = li.getVideoInfoTag()
        vinfo.setPlot(i['description'])
        minfo = li.getMusicInfoTag()
        minfo.setTitle(title)
        minfo.setArtist(i['description'])
        minfo.setAlbum(i['description'])

        addContext(li, title)
        if i['link'].endswith(".rss"):
            play_url = f"{sys.argv[0]}?method=play_rss&path={quote(i['link'])}&title={quote(title)}&desc={quote(i['description'])}"
            xbmcplugin.addDirectoryItem(handle, play_url, li, isFolder=True)
        else:    
            li.setProperty('IsPlayable', 'true')
            play_url = f"{sys.argv[0]}?method=play_podcast&path={quote(i['link'])}&title={quote(title)}&desc={quote(i['description'])}&id={quote('podcast3')}"
            xbmcplugin.addDirectoryItem(handle, play_url, li, isFolder=False)
    xbmcplugin.endOfDirectory(handle, succeeded = True)

elif method == 'podcastsub':
    poddata = get_poddata()
    subname = params.get('subname')
    if isfile(favfile):
        try:
            with open(favfile, "r") as read_file:
                favdata = load(read_file)
        except:
            favdata = []
    else:
        favdata = []
    if len(favdata) and subname == 'favorites':
        for i in poddata:
            title = i['title']
            if title in favdata:
                li = xbmcgui.ListItem(title, path = i['link'], offscreen=True)
                li.setArt({'fanart':fanart, 'icon':i['image'] if 'image' in i else 'DefaultFolder.png'})
                vinfo = li.getVideoInfoTag()
                vinfo.setPlot(i['description'])
                minfo = li.getMusicInfoTag()
                minfo.setTitle(title)
                minfo.setArtist(i['description'])
                minfo.setAlbum(i['description'])
                minfo.setComment(i['description'])

                addContext(li, title)
                play_url = f"{sys.argv[0]}?method=play_rss&path={quote(i['link'])}&title={quote(title)}&desc={quote(i['description'])}&id={quote('podcast')}"
                xbmcplugin.addDirectoryItem(handle, play_url, li, isFolder=True)
    if subname == 'all':
        for i in poddata:
            title = i['title']
            li = xbmcgui.ListItem(title, path = i['link'], offscreen=True)
            li.setArt({'fanart':fanart, 'icon':i['image'] if 'image' in i else 'DefaultFolder.png'})
            vinfo = li.getVideoInfoTag()
            vinfo.setPlot(i['description'])
            minfo = li.getMusicInfoTag()
            minfo.setTitle(title)
            minfo.setArtist(i['description'])
            minfo.setAlbum(i['description'])
            addContext(li, title)
            play_url = f"{sys.argv[0]}?method=play_rss&path={quote(i['link'])}&title={quote(title)}&desc={quote(i['description'])}&id={quote('podcast2')}"
            xbmcplugin.addDirectoryItem(handle, play_url, li, isFolder=True)

    elif subname == 'groups': # Grouping by first letter
        grps = [list(ele) for i, ele in groupby(poddata, lambda x: x['title'][0])]
        for gr in grps:
            key=gr[0]['title'][0]
            url = __url__ + '?' + urlencode({'method': 'groups', 'key': key})
            li = xbmcgui.ListItem(key, offscreen=True)
            li.setArt({'fanart':fanart})
            xbmcplugin.addDirectoryItem(handle, url, li, isFolder = True)
    xbmcplugin.endOfDirectory(handle, cacheToDisc = False)

elif method == 'folder':
    foldername = params.get('foldername')
    if foldername == 'podcasts':
        url = __url__ + '?' + urlencode({'method': 'podcastsub', 'subname': 'all'})
        li = xbmcgui.ListItem(LANG(30211), offscreen=True)
        li.setArt({'fanart':fanart})
        xbmcplugin.addDirectoryItem(handle, url, li, isFolder = True)
        url = __url__ + '?' + urlencode({'method': 'podcastsub', 'subname': 'groups'})
        li = xbmcgui.ListItem('A - Ž', offscreen=True)
        li.setArt({'fanart':fanart})
        xbmcplugin.addDirectoryItem(handle, url, li, isFolder = True)
        if isfile(favfile):
            try:
                with open(favfile, "r") as read_file:
                    favdata = load(read_file)
            except:
                favdata = []
        else:
            favdata = []
        if len(favdata):
            url = __url__ + '?' + urlencode({'method': 'podcastsub', 'subname': 'favorites'})
            li = xbmcgui.ListItem(LANG(30210), offscreen=True)
            li.setArt({'fanart':fanart})
            xbmcplugin.addDirectoryItem(handle, url, li, isFolder = True)
        xbmcplugin.endOfDirectory(handle, cacheToDisc = False)
    else:
        xbmcgui.Window(10000).setProperty('cro_live_just_loaded', foldername)
        stations = get_stations()
        if not stations:
            exit
        jsondata = jsonrequest("https://api.rozhlas.cz/data/v2/schedule/now.json")
        if jsondata and 'data' in jsondata:
            data = jsondata['data']
            stnames = data.keys() 
            listing = []
            for st in stations:
                if st[2] == 'regional' and foldername == 'allover':
                    continue
                elif st[2] in ('allover', 'webradio') and foldername == 'regional':
                    continue
                if st[0] in stnames:
                    stdata = data[st[0]][0]
                    list_item = xbmcgui.ListItem("{} » [COLOR=FF00FFF0]{}[/COLOR] « {}-{}".format(st[1], stdata['title'], timestr(stdata['since']), timestr(stdata['till'])), path=st[3], offscreen=True)
                    plot = stdata['description'] if stdata['description'] else stdata['title']
                    vinfo = list_item.getVideoInfoTag()
                    vinfo.setPlot(plot)
                    thumb = stdata['edition']['asset'] if 'asset' in stdata['edition'] else st[4]
                    icon = st[4]
                    list_item.setArt({'icon' : icon, 'thumb' : thumb, 'fanart':fanart})
                    list_item.setProperties({'IsPlayable':'false'})
                    url = __url__ + '?' + urlencode({'method': 'play', 'path':st[3], 'station':st[1], 'title':stdata['title'], 'thumb':thumb, 'since':stdata['since'],'till':stdata['till'], 'desc':plot, 'genre':'Test011','id':stdata['station']})#NEW
                    is_folder = False
                    listing.append((url, list_item, is_folder))
                else:
                    list_item = xbmcgui.ListItem(st[1], path=st[3])
                    vinfo = list_item.getVideoInfoTag()
                    vinfo.setPlot(st[1])
                    minfo = list_item.getMusicInfoTag()
                    minfo.setTitle(st[1])
                    thumb = st[4]
                    list_item.setArt({'thumb' : thumb, 'fanart':fanart})
                    list_item.setProperties({'IsPlayable':'false'})
                    url = __url__ + '?' + urlencode({'method': 'play', 'path':st[3], 'station':st[1], 'thumb':thumb})
                    is_folder = False
                    listing.append((url, list_item, is_folder))
        xbmcplugin.addDirectoryItems(handle, listing, len(listing))
        xbmcplugin.endOfDirectory(handle, cacheToDisc = False)

elif method == 'play':
    
    path = params.get('path')
    station = params.get('station')
    thumb = params.get('thumb')
    li = xbmcgui.ListItem(path = path)
    if 'title' in params:
        title = params.get('title')
        since = params.get('since')
        till = params.get('till')
        description = params.get('desc')
        label = "{} » [COLOR=FF00FFF0]{}[/COLOR] « {}-{}".format(station, title, timestr(since), timestr(till))
        li.setLabel(label)
        duration = (dt.fromisoformat(till)-dt.fromisoformat(since)).total_seconds()
        vinfo = li.getVideoInfoTag()
        vinfo.setPlot(description)
        minfo = li.getMusicInfoTag()
        minfo.setTitle(label)
        minfo.setArtist(description)
        minfo.setAlbum("DUMMY")
        minfo.setDuration(int(duration))
    else:
        log("====================== params = {}".format(repr(params)), False)
        title = '#####'
        since = '2026-01-01T00:00:00+01:00'
        till = '2026-01-01T00:00:01+01:00'
        li.setLabel(station)
        minfo = li.getMusicInfoTag()
        minfo.setTitle(station)        

    li.setArt({'thumb' : thumb, 'fanart':fanart})
    li.setIsFolder(False)
    
    separator = '&' if '?' in path else '?'
    marked_path = f"{path}{separator}source=cro_live"
    
    show_data = {
    'id': params.get('id'),
    'since': params.get('since'),
    'till': params.get('till'),
    'st_name': station,
    'title': title
    }
    json_data = dumps(show_data)
    xbmcgui.Window(10000).setProperty('cro_live.show_data', json_data)
    xbmc.Player().play(marked_path, li)
    del li

elif method == 'play_podcast':
    path = params.get('path')
    li = xbmcgui.ListItem(path = path)
    title = params.get('title')
    duration = params.get('duration')
    channel = params.get('channel')
    icon = params.get('icon')
    description = params.get('desc')
    label = "{} » [COLOR=FF00FFF0]{}[/COLOR] « {}".format(channel, title, duration)
    li.setLabel(label)
    vinfo = li.getVideoInfoTag()
    vinfo.setPlot(description)
    minfo = li.getMusicInfoTag()
    minfo.setTitle(label)
    minfo.setArtist(description)
    minfo.setDuration(to_seconds(duration))
    li.setArt({'icon' : icon, 'thumb' : icon})
    li.setIsFolder(False)
    xbmcplugin.setResolvedUrl(handle, True, li)
    del li

elif method == 'play_rss':
    path = params.get('path')
    data = xmlrequest(path)
    ns = {'itunes': "http://www.itunes.com/dtds/podcast-1.0.dtd"}
    tree = ElementTree.fromstring(data)
    subtree = tree.find('channel')
    channel = subtree.find('title').text
    img = subtree.find('image')
    icon = img.find('url').text
    icon = subtree.findtext('./image/url')
    if not icon:
        itunes_img = subtree.find('./itunes:image', ns)
        if itunes_img is not None:
            icon = itunes_img.attrib.get('href')
    poddata = []
    for item in subtree.iter('item'):
        encl = item.find('enclosure')
        link = encl.get('url')
        if link is not None:
            poditem = {}
            poditem['link'] = link
            poditem['pubdate'] = parsedate_to_datetime(item.find('pubDate').text) if item.find('pubDate').text is not None else MIN_DATE
            poditem['title'] = item.find('title').text if item.find('title').text is not None else "???"
            poditem['description'] = item.find('.//itunes:summary', ns).text if item.find('.//itunes:summary', ns).text is not None else "???"
            poditem['duration'] = item.find('.//itunes:duration', ns).text if item.find('.//itunes:duration', ns).text is not None else "???"
            poddata.append(poditem)
    poddata.sort(key = lambda x: x['pubdate'], reverse=False)

    if poddata:
        items = []
        num = 0
        for item in poddata:
                    num += 1
                    label = "{} » [COLOR=FF00FFF0]{}[/COLOR] « {}".format(channel, item.get('title'), item.get('duration'))
                    list_item = xbmcgui.ListItem(label, path=item.get('link'), offscreen=True)
                    description = item.get('description')
                    title = item.get('title')
                    minfo = list_item.getMusicInfoTag()
                    minfo.setAlbum(description)
                    minfo.setComment(description)
                    minfo.setTitle(channel)
                    minfo.setArtist(title)
                    vinfo = list_item.getVideoInfoTag()
                    vinfo.setPlot(description)
                    list_item.setArt({'icon' : icon},{'thumb' : icon})
                    list_item.setProperties({'IsPlayable':'true'})
                    play_url = f"{sys.argv[0]}?method=play_podcast&path={quote(item.get('link'))}&title={quote(title)}&desc={quote(description)}&icon={quote(icon)}&channel={quote(channel)}&duration={quote(item.get('duration'))}"
                    is_folder = False
                    items.append((play_url, list_item, is_folder))
        xbmcplugin.addDirectoryItems(handle, items, len(items))
        xbmcplugin.endOfDirectory(handle, cacheToDisc = False)
   
else: # Main menu
    url = __url__ + '?' + urlencode({'method': 'folder', 'foldername': 'podcasts'})
    li = xbmcgui.ListItem(LANG(30205), offscreen=True)
    li.setArt({'fanart':fanart})
    xbmcplugin.addDirectoryItem(handle, url, li, isFolder = True)

    url = __url__ + '?' + urlencode({'method': 'folder', 'foldername': 'allover'})
    li = xbmcgui.ListItem(LANG(30206), offscreen=True)
    li.setArt({'fanart':fanart})
    xbmcplugin.addDirectoryItem(handle, url, li, isFolder = True)

    url = __url__ + '?' + urlencode({'method': 'folder', 'foldername': 'regional'})
    li = xbmcgui.ListItem(LANG(30207), offscreen=True)
    li.setArt({'fanart':fanart})
    xbmcplugin.addDirectoryItem(handle, url, li, isFolder = True)

    xbmcplugin.endOfDirectory(handle, cacheToDisc = False)

#Image dict creating 
if not isfile(dictfile) or (dt.now() - dt.fromtimestamp(getmtime(dictfile))) > td(hours = 7 * 24):
    data = xmlrequest("https://api.mujrozhlas.cz/rss/podcasts.rss")
    tree = ElementTree.fromstring(data)
    imagedict = {}
    for item in tree.iter('item'):
        link = item.find('link').text
        if link is not None:
            tmpdata = xmlrequest(link)
            if tmpdata is None:
                continue
            root = ElementTree.fromstring(tmpdata)
            image = None
            if root:
                channel = root.find('channel')
                if channel:
                    image = channel.find('image')
                    if image:
                        image = image.find('url').text
            if image is not None:
                imagedict[link] = image
    with open(dictfile, "w") as outfile:
        dump(imagedict, outfile)

