# -*- coding: utf-8 -*-

from sys import argv
from os.path import isfile, join
from json import load, dump
from xbmc import log, LOGINFO, executebuiltin
from xbmcgui import Dialog
from xbmcaddon import Addon
from xbmcvfs import translatePath


def addon():
    return Addon(id = 'service.audio.cro.live')

addonname   = addon().getAddonInfo('name')
favfile = join(translatePath(addon().getAddonInfo('profile')), 'fav_list.json')

def notify(text):
    icon = addon().getAddonInfo('icon')
    Dialog().notification(addonname, text, icon, 4500)

def LANG(id):
    return addon().getLocalizedString(id)

if isfile(favfile):
    try:
        with open(favfile, "r") as read_file:
            favdata = load(read_file)
    except:
        favdata = []
else:
    favdata = []

if __name__ == '__main__':
    if len(argv) == 3:
        title = argv[1]
        action = argv[2]
        if action == "add":
            if title not in favdata:
                favdata.append(title)
                log('{}: Podcast "{}" byl přidán do Výběru'.format(addonname, title), level = LOGINFO)
                notify(LANG(30212))
        elif action == "remove":
            if title in favdata:
                favdata.remove(title)
                log('{}: Podcast "{}" byl odebrán z Výběru'.format(addonname, title), level = LOGINFO)
                notify(LANG(30213))
                executebuiltin("Container.Refresh")
        with open(favfile, "w") as outfile:
            dump(favdata, outfile)
