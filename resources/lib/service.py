"""Background service: keeps a playing Pathé Thuis stream alive.

While one of our streams plays it sends the heartbeat the web player sends
every minute, stops when another device takes the stream over, and stores
the playback position on the ticket so other devices can resume.
"""

import json
import time

import xbmc
import xbmcgui

from . import api as pathe
from .kodiutils import PLAYING_PROPERTY, addon, get_token, log

HEARTBEAT_INTERVAL = 60


class Session:
    """One playing stream."""

    def __init__(self, ticket_id, url):
        self.ticket_id = ticket_id
        self.url = url
        self.api = pathe.Api(get_token())
        self.position = None  # not observed yet
        self.paused = False
        self.lost = False  # another device took the stream
        self.last_beat = time.monotonic()

    def call(self, what, func, *args):
        try:
            return func(*args)
        except Exception as exc:  # never let a network error kill the service
            log("%s failed: %r" % (what, exc), xbmc.LOGWARNING)
            return None

    def save(self):
        # Once another device has the stream, the position is its to keep.
        if self.position is not None and not self.lost:
            self.call("Saving position", self.api.save_progress, self.ticket_id, self.position)

    def tick(self, player):
        self.position = max(0, player.getTime())
        paused = bool(xbmc.getCondVisibility("Player.Paused"))
        if paused and not self.paused:
            self.save()
        if self.paused and not paused:
            # Like the web player, the minute starts over after a pause.
            self.last_beat = time.monotonic()
        self.paused = paused

        if not paused and time.monotonic() - self.last_beat >= HEARTBEAT_INTERVAL:
            self.last_beat = time.monotonic()
            ok = self.call("Heartbeat", self.api.heartbeat, self.ticket_id, self.position)
            if ok is False:
                # Another device took the stream. Stop rather than pause:
                # carrying on here needs a freshly issued ticket, which
                # starting the film again gets.
                self.lost = True
                player.stop()
                xbmcgui.Dialog().notification(
                    "Pathé Thuis",
                    addon().getLocalizedString(30023),
                    xbmcgui.NOTIFICATION_WARNING,
                    10000,
                )


def announced():
    """The stream the plugin last handed to Kodi, or None."""
    raw = xbmcgui.Window(10000).getProperty(PLAYING_PROPERTY)
    try:
        state = json.loads(raw) if raw else None
    except ValueError:
        return None
    if isinstance(state, dict) and state.get("ticket") and isinstance(state.get("url"), str):
        return state
    return None


def is_playing(player, url):
    try:
        return player.isPlayingVideo() and player.getPlayingFile() == url
    except RuntimeError:  # playback stopped between the two calls
        return False


def step(player, session):
    """Advance by one tick; returns the session to carry on with."""
    if session is None:
        state = announced()
        if state and is_playing(player, state["url"]):
            log("Tracking ticket %s" % state["ticket"])
            return Session(state["ticket"], state["url"])
        return None
    if is_playing(player, session.url):
        try:
            session.tick(player)
        except RuntimeError:  # playback stopped mid-tick
            pass
        return session
    log("Ticket %s stopped" % session.ticket_id)
    session.save()
    return None


def run():
    monitor = xbmc.Monitor()
    player = xbmc.Player()
    session = None
    while not monitor.waitForAbort(1):
        try:
            session = step(player, session)
        except Exception as exc:  # keep the service alive whatever happens
            log("Unexpected error: %r" % exc, xbmc.LOGERROR)
            session = None
    if session is not None:
        session.save()
