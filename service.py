# -*- coding: utf-8 -*-

import xbmc
import xbmcgui
import xbmcaddon

from xml.dom import minidom as miniDom
from codecs import open as codecs_open
from datetime import datetime as dt
from datetime import timedelta as td
from time import time as timetime
from json import loads
from os.path import isfile, getmtime, join
from sys import version_info
from xbmcvfs import translatePath
try:
    from PIL import Image, ImageEnhance
except ImportError as e:
    import sys
    sys.path.append('/storage/.kodi/addons/script.module.pil/lib')
    try:
        from PIL import Image, ImageEnhance
    except ImportError as ee:
        Image = None
        
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.parse import parse_qsl, parse_qs

def addon():
    return xbmcaddon.Addon(id = 'service.audio.cro.live')

addonname   = addon().getAddonInfo('name')
headers = {"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:75.0) Gecko/20100101 Firefox/75.0", "Content-Type":"application/json"}
headers2 = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:75.0) Gecko/20100101 Firefox/75.0', 'Content-Type': 'text/xml; charset=utf-8'}

api_url = "https://api.rozhlas.cz/data/v2/"
stations_url = "https://api.mujrozhlas.cz/stations?page[limit]=50"
codec = int(addon().getSetting('codec'))
quality = int(addon().getSetting('quality'))
flac = addon().getSetting('flac') == 'true'

fanart = translatePath("special://temp/crolivefanart.png")
dictfile  = join(translatePath(addon().getAddonInfo('profile')), 'image_dict.json')
favfile  = join(translatePath(addon().getAddonInfo('profile')), 'fav_list.json')
favscript = join(translatePath(addon().getAddonInfo('path')), 'favorites.py')

pastdays = int(addon().getSetting('pastdays'))
futudays = int(addon().getSetting('futudays'))
val = int(addon().getSetting('period'))
period = 12 * (1 + val) if val < 6 else 0
m3ufile  = join(addon().getSetting('folder'), addon().getSetting('playlist'))
epgfile  = join(addon().getSetting('folder'), addon().getSetting('epg'))


def LANG(id):
    return addon().getLocalizedString(id)

def l_cut(s, ch):
    ix = s.find(ch)
    if ix:
        return s[ix+1:]
    return s

def timestr(t):
    T = t.index('T')
    return t[T + 1:T + 6]

def convertTime(t):
    return t.replace('-', '').replace(':', '').replace('T', '').replace('+', ' +')

def get_date_range(pds, fds):
    base = dt.today()
    return [str((base + td(days = x)).date()).replace('-','/') for x in range(-pds, fds)]

def get_url(data, kind):
    tmp = []
    select = [i for i in data if i['variant'] == kind and i['quality'] != 'flac']
    if select:
        if quality == 2:
            tmp = max(select, key=lambda p: p['bitrate'])
        elif quality == 0:
            tmp = min(select, key=lambda p: p['bitrate'])
        else:           
            select.sort(key=lambda p: p['bitrate'])
            tmp = select[int(len(select)/2)]
    return tmp

def get_links(links):
    res = []
    for l in links:
        if 'quality' in l and 'linkType' in l and 'variant' in l and 'url' in l:
            if l['url'] and l['linkType'] == 'directstream':
               res.append(l)
    tmp = []
    if quality == 2 and flac:
        tmp = [i for i in res if i['quality'] == 'flac']
        if tmp:
            tmp = tmp[0]
    if not tmp and codec == 1:
        tmp = get_url(res, 'aac')
    if not tmp:
        tmp = get_url(res, 'mp3')
    if not tmp and codec == 0:
        tmp = get_url(res, 'aac')
    if tmp:
        return tmp['url']

def get_stations():
    lst = []
    jsondata = jsonrequest(stations_url)
    if jsondata and 'data' in jsondata:
        for i in jsondata['data']:
            if 'type' in i and 'attributes' in i and 'id' in i and i['type'] == 'station':
                attrs = i['attributes']
                icon = attrs['logoIcon'] if 'logoIcon' in attrs else 'special://home/addons/service.audio.cro.live/resources/logos/%s.jpg' % attrs['code']
                if 'code' in attrs and 'shortTitle' in attrs and 'stationType' in attrs and 'audioLinks' in attrs:
                    url = get_links(attrs['audioLinks'])
                    if url is not None:
                        tmp = (attrs['code'], attrs['shortTitle'], attrs['stationType'], url, icon)
                        lst.append(tmp)
    return lst

def create_m3u(lst, outfl = m3ufile):
    num = 1
    txt = '#EXTM3U\n'
    for i in lst:
        group = LANG(30203) if i[2] == 'regional' else LANG(30204)
        txt += '#EXTINF:-1, tvg-chno="%i" tvg-name="%s" tvg-id="%s" tvg-logo="%s" group-title="%s" radio="true", %s\n%s\n' % (num,i[1],"crolive_"+i[0],i[4],group,i[1],i[3])
        num += 1
    f = codecs_open(outfl, 'w', encoding = "utf-8")
    f.write(txt)
    f.close()

def convert(stats, epg, epgfl = epgfile):
    impl = miniDom.getDOMImplementation()
    dcmnt = impl.createDocument(None, u'tv', None)
    root = dcmnt.documentElement
    # create channels
    for stat in stats:
        if stats[0] == "webik":
            continue
        channNode = dcmnt.createElement(u'channel')
        displNode = dcmnt.createElement(u'display-name')
        displText = dcmnt.createTextNode(stat[1])
        displNode.appendChild(displText)
        displNode.setAttribute('lang', 'cs')
        channNode.appendChild(displNode)
        channNode.setAttribute('id', "crolive_"+stat[0])
        root.appendChild(channNode)
    # create programms
    for stat in stats:
        if stat[0] == "webik":
            continue
        # load data of one channel to temporary list
        tmpday = []
        for day in epg:
            if stat[0] in day:
                for item in day[stat[0]]:
                    tmpprog = {}
                    tmpprog['title'] = item['title']
                    tmpprog['description'] = item['description']
                    if 'edition' in item and 'asset' in item['edition']:
                        tmpprog['icon'] = item['edition']['asset']
                    tmpprog['start'] = item['since']
                    tmpprog['stop'] = item['till']
                    tmpday.append(tmpprog)
        # check and repair time continuity
        tmpday2 = []
        flag = False
        for i in range(len(tmpday)):
            if flag:
                flag = False
                continue
            if i < len(tmpday) - 2:
                if tmpday[i]['start'] <= tmpday[i + 1]['start']:
                    if tmpday[i]['stop'] > tmpday[i + 1]['stop']:
                        flag = True
                        tmpday2.append(tmpday[i])
                        continue
                    if tmpday[i]['stop'] > tmpday[i + 1]['start']:
                        flag = True
                        tmpday2.append(tmpday[i])
                        continue
                elif tmpday[i]['start'] >= tmpday[i + 1]['start']:
                    if tmpday[i]['stop'] < tmpday[i + 1]['stop']:
                        flag = True
                        tmpday2.append(tmpday[i+1])
                        continue
                    if tmpday[i]['start'] < tmpday[i + 1]['stop']:
                        flag = True
                        tmpday2.append(tmpday[i + 1])
                        continue

                if tmpday2 and tmpday[i]['start']>=tmpday2[-1]['start'] and tmpday[i]['stop']<=tmpday2[-1]['stop']:
                    continue
            tmpday2.append(tmpday[i])
        for item in tmpday2:
            prgNode = dcmnt.createElement(u'programme')
            titleNode = dcmnt.createElement(u'title')
            titleText = dcmnt.createTextNode(item['title'])
            titleNode.appendChild(titleText)
            titleNode.setAttribute('lang', 'cs')
            prgNode.appendChild(titleNode)
            descNode = dcmnt.createElement(u'desc')
            descText = dcmnt.createTextNode(item['description'])
            descNode.appendChild(descText)
            descNode.setAttribute('lang', 'cs')
            prgNode.appendChild(descNode)
            if 'icon' in item:
                iconNode = dcmnt.createElement(u'icon')
                iconNode.setAttribute('src', item['icon'])
                prgNode.appendChild(iconNode)
            prgNode.setAttribute('start', convertTime(item['start']))
            prgNode.setAttribute('stop', convertTime(item['stop']))
            prgNode.setAttribute('channel', "crolive_"+stat[0])
            root.appendChild(prgNode)
    with codecs_open(epgfl, "w", "utf-8") as out:
        dcmnt.writexml(out, addindent = '    ', newl = '\n', encoding = "utf-8")
        out.close()
    if epgfl != epgfile and tmpday2:
        notify(LANG(30201), True, False)

def log(message, debug = True):
    if debug:
        if addon().getSetting('debug') in (True, 'true'):
            level = xbmc.LOGDEBUG
        else:
            return
    else:
        level = xbmc.LOGINFO
    xbmc.log("%s: %s" % (addonname, message), level = level)



def notify(text, backgr = False, error = False):
    if backgr and addon().getSetting('notif') not in (True, 'true'):
        return
    icon = xbmcgui.NOTIFICATION_ERROR  if error else addon().getAddonInfo('icon')
    xbmcgui.Dialog().notification(addonname, text, icon, 4500)

def xmlrequest(url):
    req = Request(url, headers = headers2)
    try:
        resp = urlopen(req)
        if resp.getcode() == 200:
            html = resp.read()
            return html
    except HTTPError as e:
        log(repr(e.read()))
    except Exception as e:
        log(repr(e))

def jsonrequest(url):
    log(url)
    req = Request(url, headers = headers)
    try:
        resp = urlopen(req)
        if resp.getcode() == 200:
            html = resp.read()
            log(html)
            return loads(html)
    except HTTPError as e:
        log(repr(e.read()))
    except Exception as e:
        log(repr(e))

def run():
    stations = get_stations()
    if not stations:
        return 1
    create_m3u(stations)
    epg = []
    for d in get_date_range(pastdays, futudays):
        url = api_url + "schedule/day/" + d + ".json"
        jsondata = jsonrequest(url)
        if jsondata and 'data' in jsondata:
            epg.append(jsondata['data'])
    if epg:
        stats = [(i[0],i[1]) for i in stations]
        convert(stats, epg)
        return 0
    return 2

home_win = xbmcgui.Window(10000)

class BackgroundService(xbmc.Monitor):

    def __init__(self):
        log('service started', False)
        self.sig_allover = ""
        self.sig_regional = ""
        self.station_map = {}
        self.last_upd = 0
        self.show_data = {}

    def updateStationMap(self):
        crostations = {}
        jsondata = jsonrequest(stations_url)
        if jsondata and 'data' in jsondata:
            for i in jsondata['data']:
                if 'attributes' in i and 'type' in i and i.get('type') == 'station':
                    attrs = i.get('attributes')
                    if 'code' in attrs and 'stationType' in attrs:
                        crostations[attrs.get('code')] = {'stationType':attrs.get('stationType'), 'title':attrs.get('title','#####')}
        self.last_upd = int(timetime())
        self.station_map = crostations

    def get_signature(self, kind):
        new_sig = ""
        jsondata = jsonrequest("https://api.rozhlas.cz/data/v2/schedule/now.json")
        if jsondata and 'data' in jsondata:
            now_data = jsondata['data']
            if (now_data):
                parts = []
                for code, st_info in self.station_map.items():
                    if st_info['stationType'] == kind or (kind == 'allover' and st_info['stationType'] == 'abroad'):
                        epg_list = now_data.get(code, [])
                        epg_item = epg_list[0] if epg_list else {}
                        sig = f"{code}:{st_info['title']}:{epg_item.get('since','')}-{epg_item.get('till','')}"
                        parts.append(sig)
                new_sig = "|".join(sorted(parts))
        return new_sig


    def check_status(self, kind):
        new_sig = self.get_signature(kind)
        if not new_sig:
            return False
        if kind=='allover':
            if new_sig == self.sig_allover:
                return False
            else:
               self.sig_allover = new_sig
               return True
        elif kind=='regional':
            if new_sig == self.sig_regional:
                return False
            else:
               self.sig_regional = new_sig
               return True
        
    def getCurrentStationData(self, st_id):
        jsondata = jsonrequest("https://api.rozhlas.cz/data/v2/schedule/now.json")
        if jsondata and 'data' in jsondata:
            data = jsondata['data']
            if (data):
                station = [value for value in data.values() if value and value[0].get('station') == st_id]
                if station:
                    return station[0][0]

    def update(self):
        res = run()
        note, error = (LANG(30201), False) if not res else (LANG(30202), True)
        notify(note, True, error)

    def tick(self):
        player = xbmc.Player()
        if player.isPlayingAudio():
            url = player.getPlayingFile()
            parsed_url = urlparse(url)
            params = parse_qs(parsed_url.query)
            if 'source' in params and params.get('source')[0] == 'cro_live':
                json_data = home_win.getProperty('cro_live.show_data')
                if json_data:
                    orig_show_data = loads(json_data)
                else:
                    orig_show_data = self.show_data
                try:
                        st_id = orig_show_data['id']
                        st_data = self.getCurrentStationData(st_id)
                        dt_old = dt.fromisoformat(orig_show_data.get('till').replace('Z', '+00:00'))
                        dt_new = dt.fromisoformat(st_data.get('till').replace('Z', '+00:00'))
                        plitem = player.getPlayingItem()
                        pltag = plitem.getMusicInfoTag()
                        pltitle = pltag.getTitle()
                        plartist = pltag.getArtist()
                        plalbum = pltag.getAlbum()
                        if (dt_new > dt_old) or (plalbum == "DUMMY"):
                            stname = orig_show_data.get('st_name')
                            descr = st_data.get('description')
                            show = st_data.get('title')
                            new_title = "{} » [COLOR=FF00FFF0]{}[/COLOR] « {}-{}".format(stname, show, timestr(st_data.get('since')), timestr(st_data.get('till')))
                            mtag = player.getMusicInfoTag()
                            mtitle = mtag.getTitle()
                            if (mtitle=="" or mtitle==pltitle):
                                item = xbmcgui.ListItem()
                                item.setPath(url)
                                item.setLabel(new_title)
                                tag = item.getMusicInfoTag()
                                tag.setArtist(descr if descr else show)
                                tag.setTitle(new_title)
                                player.updateInfoTag(item)
                                
                                home_win.clearProperty('cro_live.show_data')
                                self.show_data = {
                                    'id': st_id,
                                    'since': st_data.get('since'),
                                    'till': st_data.get('till'),
                                    'st_name': stname,
                                    'title': show
                                }
                except:
                    pass

        plugin_name = xbmc.getInfoLabel("Container.PluginName")
        _now = int(timetime())
        if plugin_name == 'service.audio.cro.live':
            folder = xbmc.getInfoLabel("Container.FolderPath")
            params = dict(parse_qsl(l_cut(folder, '?'), keep_blank_values = True))
            if 'foldername' in params:
                foldername = params.get('foldername')
                if foldername != 'podcasts':
                    if _now > (self.last_upd+60):
                        self.updateStationMap()
                    just_loaded = home_win.getProperty('cro_live_just_loaded')
                    if just_loaded == foldername:
                        home_win.clearProperty('cro_live_just_loaded')
                        self.check_status(foldername)
                    elif self.check_status(foldername):
                        xbmc.executebuiltin('Container.Refresh')
        else:
            if _now > (self.last_upd+900):
                self.updateStationMap()
           
        if isfile(epgfile) and isfile(m3ufile):
            tdiff = dt.now() - dt.fromtimestamp(getmtime(epgfile))
            tlimit = td(hours = period)
            if tdiff >= tlimit:
                self.update()
        else:
            self.update()

if __name__ == '__main__':
    if not isfile(fanart):
        if Image is not None:
            _fanart = Image.open(addon().getAddonInfo('fanart'))
            enhancer = ImageEnhance.Contrast(_fanart)
            enhancer.enhance(0.25).save(fanart)
        else:
        	fanart = addon().getAddonInfo('fanart')

    if period:
        monitor = BackgroundService()
        #init station map
        monitor.updateStationMap()
        #init signatures
        monitor.sig_allover = monitor.get_signature('allover')
        monitor.sig_regional = monitor.get_signature('regional')
        while not monitor.abortRequested():
            if monitor.waitForAbort(4):
                break
            monitor.tick()
        log('service stopped', False)
        del monitor
        sys.exit()
