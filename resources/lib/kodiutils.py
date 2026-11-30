"""Small helpers shared by the plugin and the service."""

import os

import xbmc
import xbmcaddon

ADDON_ID = "plugin.video.pathethuis"

# Home-window property through which the plugin tells the service which
# ticket belongs to the stream that is about to play.
PLAYING_PROPERTY = ADDON_ID + ".playing"


def addon():
    return xbmcaddon.Addon(ADDON_ID)


def log(message, level=xbmc.LOGINFO):
    xbmc.log("[%s] %s" % (ADDON_ID, message), level)


def provisioned_token_file():
    return os.environ.get("PATHE_THUIS_TOKEN_FILE")


def get_token():
    """The session token: the one provisioned by the system through the file
    named by PATHE_THUIS_TOKEN_FILE in Kodi's environment, else the one
    entered in the addon."""
    path = provisioned_token_file()
    if path:
        try:
            with open(path, encoding="utf-8") as handle:
                token = handle.read().strip()
            if token:
                return token
        except OSError as exc:
            log("Cannot read %s: %s" % (path, exc), xbmc.LOGWARNING)
    return addon().getSetting("token").strip() or None


def set_token(token):
    addon().setSetting("token", token or "")
