# Pathé Thuis for Kodi

An unofficial [Kodi](https://kodi.tv) video addon that plays the films you
rented or bought at [pathe-thuis.nl](https://www.pathe-thuis.nl), with your own
account.

It is not affiliated with or endorsed by Pathé Thuis. It talks to the same web
API as the Pathé Thuis website and uses the normal Widevine licence flow
through `inputstream.adaptive`; it does not remove or work around any copy
protection. Pathé can change their website at any time, which may break this
addon, and using an unofficial client may not be in line with their terms of
use.

## Status

Early and only partly tested. Signing in and loading the library are confirmed
to work against the real service. **Playback has not been confirmed yet**: the
stream and licence handling is written from the website's player code and has
not been run against a rented film. Reports, good or bad, are welcome in the
issues.

## What it does

- Lists your films, with poster, plot, rental expiry and resume point.
- Plays them as MPEG-DASH with Widevine through `inputstream.adaptive`.
- Sends the once-a-minute heartbeat the web player sends, and stops playback
  when you start the same film on another device.
- Saves your position to your Pathé Thuis account, so other devices can resume
  where Kodi stopped.

It does not let you browse the catalogue, rent or buy; do that on the website
or in an official app.

## Requirements

- Kodi 21 (Omega).
- A platform on which `inputstream.adaptive` can use Widevine. The
  InputStream Helper addon, installed automatically as a dependency, offers to
  download the Widevine library on first playback.
- A Pathé Thuis account, used from within the EU and without a VPN, as the
  service requires.

## Installing

1. Download `plugin.video.pathethuis-<version>.zip` from the
   [releases page](https://github.com/munnik/plugin.video.pathethuis/releases).
2. In Kodi, allow addons from unknown sources: Settings → System → Add-ons →
   Unknown sources.
3. Settings → Add-ons → Install from zip file, and pick the downloaded file.

GitHub's own "Download ZIP" button does not work for this: Kodi needs the
folder inside the zip to be called `plugin.video.pathethuis`.

## Signing in

The Pathé Thuis login form is protected by reCAPTCHA, which only a browser can
answer, so the addon cannot log in with your email address and password.
Instead you give it the session token your browser received when you logged
in:

1. Log in at <https://www.pathe-thuis.nl> in a desktop browser.
2. Open the developer tools (F12) and look up the cookies of
   `https://www.pathe-thuis.nl`: the Application tab in Chrome, Edge and
   Brave, the Storage tab in Firefox.
3. Copy the value of the cookie named `authenticationToken`.
4. In Kodi, open the addon and choose "Enter session token", or put it in the
   addon's settings under Account.

Typing 32 characters with a remote is no fun; the Kodi web interface and the
official Kodi remote apps let you send text from a keyboard.

Good to know:

- Treat the token like a password: whoever has it can use your account.
- Do not log out on the website in that browser session afterwards, as that
  most likely invalidates the token. Just close the tab.
- The website keeps the cookie for a year. When the token stops working the
  addon tells you, and you repeat the steps above.

### Providing the token from a file

For machines that are set up by configuration management, the addon can read
the token from a file instead. Start Kodi with the environment variable
`PATHE_THUIS_TOKEN_FILE` set to the path of a file that contains only the
token. A token provided this way takes precedence over the one in the
settings, and the "Enter session token" entry is hidden.

## Troubleshooting

The addon logs to the Kodi log with the prefix `[plugin.video.pathethuis]`.
The token is never logged. When reporting a problem, include those lines and
your Kodi version and platform.

## Licence

GPL-3.0-only, see [LICENSE](LICENSE).
