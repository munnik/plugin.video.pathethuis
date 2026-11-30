"""Directory listings, login and stream resolving."""

import json
import sys
from datetime import datetime
from urllib.parse import parse_qsl, quote, urlencode

import xbmc
import xbmcgui
import xbmcplugin

from . import api as pathe
from .kodiutils import (
    PLAYING_PROPERTY,
    addon,
    get_token,
    log,
    provisioned_token_file,
    set_token,
)

POSTER_SIZE = (500, 750)
FANART_SIZE = (1920, 1080)


class Plugin:
    def __init__(self, argv):
        self.base = argv[0]
        self.handle = int(argv[1])
        self.params = dict(parse_qsl(argv[2].lstrip("?")))
        self.api = pathe.Api(get_token())

    def text(self, string_id):
        return addon().getLocalizedString(string_id)

    def url(self, **params):
        return "%s?%s" % (self.base, urlencode(params))

    def run(self):
        action = self.params.get("action")
        if action == "play":
            self.play(self.params["ticket"])
        elif action == "login":
            self.login()
        else:
            self.root()

    # -- listings ---------------------------------------------------------

    def add_action(self, string_id, action):
        item = xbmcgui.ListItem(self.text(string_id))
        xbmcplugin.addDirectoryItem(self.handle, self.url(action=action), item, isFolder=False)

    def root(self):
        movies = None
        if self.api.token:
            try:
                movies = self.api.library()
            except pathe.AuthError:
                xbmcgui.Dialog().ok("Pathé Thuis", self.text(30019))
            except Exception as exc:  # network trouble, unexpected response
                log("Loading the library failed: %r" % exc, xbmc.LOGERROR)
                xbmcgui.Dialog().notification("Pathé Thuis", str(exc), xbmcgui.NOTIFICATION_ERROR)
                xbmcplugin.endOfDirectory(self.handle, succeeded=False)
                return

        if movies is None:
            # A token entered here would lose to the provisioned one.
            if not provisioned_token_file():
                self.add_action(30010, "login")
        else:
            for movie in movies:
                try:
                    self.add_movie(movie)
                except Exception as exc:  # one odd entry must not hide the rest
                    log("Skipping film with unexpected data: %r" % exc, xbmc.LOGWARNING)
            if not movies:
                xbmcgui.Dialog().notification("Pathé Thuis", self.text(30020))
        xbmcplugin.setContent(self.handle, "movies")
        # Listings depend on the account and on resume positions.
        xbmcplugin.endOfDirectory(self.handle, cacheToDisc=False)

    def add_movie(self, movie):
        tickets = movie.get("tickets") or []
        if not tickets:
            return
        ticket = tickets[0]
        runtime = int(movie.get("length") or 0) * 60

        plot = movie.get("intro") or movie.get("teaser") or ""
        expires = format_expiry(ticket.get("expires"))
        if ticket.get("editionSaleType") == "TVOD" and expires:
            plot = "[B]%s[/B]\n\n%s" % (self.text(30025) % expires, plot)

        item = xbmcgui.ListItem(movie.get("name") or "")
        item.setProperty("IsPlayable", "true")
        item.setArt(
            {
                "poster": pathe.image_url(movie.get("thumb"), *POSTER_SIZE),
                "thumb": pathe.image_url(movie.get("thumb"), *POSTER_SIZE),
                "fanart": pathe.image_url(movie.get("background"), *FANART_SIZE),
            }
        )
        tag = item.getVideoInfoTag()
        tag.setMediaType("movie")
        tag.setTitle(movie.get("name") or "")
        tag.setOriginalTitle(movie.get("originalTitle") or "")
        tag.setPlot(plot)
        if movie.get("year"):
            tag.setYear(int(movie["year"]))
        tag.setDuration(runtime)
        tag.setGenres([g["name"] for g in movie.get("genres") or [] if g.get("name")])
        if movie.get("imdbId"):
            tag.setIMDBNumber(movie["imdbId"])
        offset = int(ticket.get("offset") or 0)
        if offset and runtime:
            tag.setResumePoint(offset, runtime)
        xbmcplugin.addDirectoryItem(
            self.handle, self.url(action="play", ticket=ticket["id"]), item, isFolder=False
        )

    # -- account ----------------------------------------------------------

    def login(self):
        """Ask for a session token, check it and store it.

        Logging in with email and password is not offered: the site only
        accepts that together with a browser-generated reCAPTCHA token.
        """
        dialog = xbmcgui.Dialog()
        token = dialog.input(self.text(30010), option=xbmcgui.ALPHANUM_HIDE_INPUT).strip()
        if not token:
            return
        self.api.token = token
        try:
            user = self.api.user() or {}
        except Exception as exc:
            log("Session token rejected: %r" % exc, xbmc.LOGWARNING)
            dialog.ok("Pathé Thuis", self.text(30017) % exc)
            return
        set_token(token)
        dialog.notification("Pathé Thuis", self.text(30016) % (user.get("firstName") or ""))
        xbmc.executebuiltin("Container.Refresh")

    # -- playback ---------------------------------------------------------

    def fail(self, message):
        xbmcgui.Dialog().ok("Pathé Thuis", message)
        xbmcplugin.setResolvedUrl(self.handle, False, xbmcgui.ListItem())

    def play(self, ticket_id):
        import inputstreamhelper

        if not inputstreamhelper.Helper("mpd", drm="com.widevine.alpha").check_inputstream():
            self.fail(self.text(30026))
            return
        try:
            ticket = self.api.ticket(ticket_id)
            stream_url = ticket["stream"]["url"]
            license_url, license_headers = pathe.widevine_license(ticket)
        except pathe.AuthError:
            self.fail(self.text(30019))
            return
        except pathe.ApiError as exc:
            log("Ticket %s failed: %s %s %s" % (ticket_id, exc.status, exc.code, exc.message))
            self.fail(self.text(30022) if exc.code == "invalid_ip" else self.text(30024) % exc)
            return
        except Exception as exc:
            log("Ticket %s failed: %r" % (ticket_id, exc), xbmc.LOGERROR)
            self.fail(self.text(30024) % exc)
            return

        item = xbmcgui.ListItem(path=stream_url)
        item.setMimeType("application/dash+xml")
        item.setContentLookup(False)
        item.setProperty("inputstream", "inputstream.adaptive")
        item.setProperty("inputstream.adaptive.license_type", "com.widevine.alpha")
        # url | request headers | body (the raw challenge) | response (raw)
        item.setProperty(
            "inputstream.adaptive.license_key",
            "|".join([license_url, urlencode(license_headers, quote_via=quote), "R{SSM}", ""]),
        )
        user_agent = urlencode({"User-Agent": pathe.USER_AGENT}, quote_via=quote)
        item.setProperty("inputstream.adaptive.manifest_headers", user_agent)
        item.setProperty("inputstream.adaptive.stream_headers", user_agent)
        subtitles = [
            s["url"]
            for s in ticket["stream"].get("subtitles") or []
            if isinstance(s, dict) and s.get("url")
        ]
        if subtitles:
            item.setSubtitles(subtitles)

        xbmcgui.Window(10000).setProperty(
            PLAYING_PROPERTY, json.dumps({"ticket": ticket.get("id") or ticket_id, "url": stream_url})
        )
        xbmcplugin.setResolvedUrl(self.handle, True, item)


def format_expiry(value):
    """Render a ticket's expiry, which may be a Unix timestamp or a string."""
    if not value:
        return ""
    try:
        return datetime.fromtimestamp(int(value)).strftime("%d-%m-%Y %H:%M")
    except (TypeError, ValueError, OverflowError, OSError):
        return str(value)


def run():
    Plugin(sys.argv).run()
