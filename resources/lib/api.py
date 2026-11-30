"""Client for the JSON API behind https://www.pathe-thuis.nl.

This talks to the same same-origin ``/api`` routes the web app uses, and
mirrors its requests. It has no Kodi imports so it can be exercised outside
Kodi.
"""

from urllib.parse import unquote

import requests

BASE_URL = "https://www.pathe-thuis.nl"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/130.0.0.0 Safari/537.36"
)

# The web app identifies itself as "web-1", and as the DRM-specific
# identifier on the calls that issue or keep alive a stream.
DEVICE_DEFAULT = "web-1"
DEVICE_WIDEVINE = "web-widevine-1"
DRM_TYPE = "dash-widevine"

TIMEOUT = 15
PAGE_SIZE = 100


class ApiError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message or code or "HTTP %s" % status)
        self.status = status
        self.code = (code or "").lower()
        self.message = message or ""


class AuthError(ApiError):
    """The session token is missing, expired or revoked."""


def image_url(url, width, height):
    """Fill in the ``[format]`` placeholder of a catalogue image URL."""
    if not url:
        return ""
    url = url.replace("[format]", "%dx%d" % (width, height))
    if url.startswith("http://"):
        url = "https://" + url[len("http://") :]
    return url


def format_position(seconds):
    seconds = max(0, int(seconds))
    return "%02d:%02d:%02d" % (seconds // 3600, seconds % 3600 // 60, seconds % 60)


def widevine_license(ticket):
    """Return ``(license_url, headers)`` for a ticket's stream.

    Tickets come in two shapes: the current DRMtoday one, which carries the
    licence URL and the headers to send with it, and a legacy one that puts a
    token in the query string. In both the request body is the raw CDM
    challenge and the response is the raw licence.
    """
    stream = ticket.get("stream") or {}
    settings = stream.get("drmTodaySettings")
    if settings:
        url = settings["schemes"]["widevine"]["licenseAcquisitionUrl"]
        headers = {h["key"]: h["value"] for h in settings.get("drmTodayHeaders") or []}
        return url, headers
    raw = stream.get("rawData") or {}
    if raw.get("licenseserver") and raw.get("token"):
        return "%s?custom_data=%s" % (raw["licenseserver"], raw["token"]), {}
    raise ApiError(0, "no_license_info", "Ticket has no Widevine licence information")


class Api:
    def __init__(self, token=None):
        self.token = token
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
                "X-Pathe-Device-Identifier": DEVICE_DEFAULT,
            }
        )

    def _csrf_header(self):
        # The site hands out CSRF cookies on its HTML pages, which a browser
        # has loaded before its first API call; the web app echoes the
        # XSRF-TOKEN one in a header on every request.
        if "XSRF-TOKEN" not in self._session.cookies:
            self._session.get(
                BASE_URL + "/over-pathe-thuis",
                headers={"Accept": "text/html"},
                timeout=TIMEOUT,
            )
        token = self._session.cookies.get("XSRF-TOKEN")
        return {"X-XSRF-TOKEN": unquote(token)} if token else {}

    def _request(self, method, path, params=None, form=None, device=None):
        headers = self._csrf_header()
        if self.token:
            headers["X-Pathe-Auth-Session-Token"] = self.token
        if device:
            headers["X-Pathe-Device-Identifier"] = device
        files = None
        if method != "GET":
            # The web app posts FormData, i.e. multipart/form-data.
            files = {k: (None, str(v)) for k, v in (form or {}).items()} or None
        response = self._session.request(
            method,
            BASE_URL + "/api" + path,
            params=params,
            files=files,
            headers=headers,
            timeout=TIMEOUT,
        )
        try:
            data = response.json()
        except ValueError:
            data = None
        if response.status_code >= 400:
            body = data if isinstance(data, dict) else {}
            code = str(body.get("code") or "")
            cls = (
                AuthError
                if response.status_code == 401 or code.upper() == "INVALID_SESSION_TOKEN"
                else ApiError
            )
            raise cls(response.status_code, code, str(body.get("message") or ""))
        return data

    def user(self):
        return self._request("GET", "/users/@me")

    def library(self):
        """All films the user can currently play, each with its tickets."""
        movies = []
        while True:
            page = self._request(
                "GET",
                "/users/@me/activemovies",
                params={"tickets": "include", "offset": len(movies), "pageSize": PAGE_SIZE},
            )
            batch = (page or {}).get("movies") or []
            movies.extend(batch)
            if len(batch) < PAGE_SIZE or len(movies) >= (page.get("count") or 0):
                return movies

    def ticket(self, ticket_id):
        """Issue a Widevine stream for a ticket.

        Calling this also takes the stream over from any other device.
        """
        return self._request(
            "GET",
            "/tickets/%s" % ticket_id,
            params={"drmType": DRM_TYPE},
            device=DEVICE_WIDEVINE,
        )

    def save_progress(self, ticket_id, seconds):
        return self._request("POST", "/tickets/%s" % ticket_id, form={"offset": int(seconds)})

    def heartbeat(self, ticket_id, seconds):
        """Report playback; returns False when another device took the stream."""
        data = self._request(
            "POST",
            "/heartbeats",
            form={
                "ticketId": ticket_id,
                "position": format_position(seconds),
                "buffer_total": 0,
                "buffer_1m": 0,
                "buffer_10m": 0,
            },
            device=DEVICE_WIDEVINE,
        )
        return not (isinstance(data, dict) and data.get("code") == "stream_conflict")
