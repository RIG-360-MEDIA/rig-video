"""Instagram, the DNL account (user 2026-12-10): a finished video goes up as a Reel when it goes public on YouTube.

The account's keys live in one file on the machine, never in the repo (RIGVIDEO_INSTAGRAM, default
~/.config/rigvideo/instagram.json): {"user_id": "...", "token": "...", "host": "graph.instagram.com" | "graph.facebook.com"}.
graph.instagram.com = Instagram Login (a 60-day token, refreshed here once a week); graph.facebook.com = Facebook Login
(a Page token, which does not expire). No file = not connected; nothing is posted.

A Reel is posted in three calls: make a container (the video is sent from this machine, resumable upload), wait until
Instagram has processed it, publish it. The container id is kept by the caller, so a retry never publishes twice."""
import datetime as dt
import json
import os
import pathlib
import time
import urllib.error
import urllib.parse
import urllib.request

VERSION = "v27.0"
KEYS = pathlib.Path(os.environ.get("RIGVIDEO_INSTAGRAM", "~/.config/rigvideo/instagram.json")).expanduser()
CAPTION_MAX = 2200                                                  # Instagram's caption limit
WAIT_S, POLL_S = 600, 10                                            # processing a Reel takes a minute or two
REFRESH_DAYS = 7


class Refused(RuntimeError):
    """Instagram said no; the message is Instagram's own, without any key."""


def keys():
    try:
        k = json.loads(KEYS.read_text())
    except (OSError, ValueError):
        return None
    return k if k.get("user_id") and k.get("token") else None


def connected():
    return keys() is not None


def call(method, url, params=None, headers=None, data=None, timeout=120):
    """One Graph API call -> its JSON. Errors carry Instagram's message, never the token."""
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read()).get("error") or {}
            msg = err.get("error_user_msg") or err.get("message") or str(e)
        except ValueError:
            msg = str(e)
        raise Refused(f"Instagram refused it ({e.code}): {msg[:300]}") from None


def fresh(k, log=print):
    """Instagram Login tokens live 60 days: refresh one that is a week old (the refreshed token is saved)."""
    if k.get("host", "graph.instagram.com") != "graph.instagram.com":
        return k
    at = k.get("refreshedAt")
    if at and dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(at) < dt.timedelta(days=REFRESH_DAYS):
        return k
    try:
        r = call("GET", "https://graph.instagram.com/refresh_access_token",
                 {"grant_type": "ig_refresh_token", "access_token": k["token"]})
    except Refused as e:                                            # a token under a day old cannot be refreshed yet
        log(f"instagram: token not refreshed ({e})")
        return k
    k = {**k, "token": r["access_token"], "refreshedAt": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    tmp = KEYS.with_suffix(".tmp")
    tmp.write_text(json.dumps(k, indent=1))
    os.chmod(tmp, 0o600)
    tmp.replace(KEYS)
    log("instagram: token refreshed")
    return k


def caption(title, description):
    text = f"{title}\n\n{description}".strip()
    return text if len(text) <= CAPTION_MAX else text[:CAPTION_MAX - 3].rsplit(" ", 1)[0] + "..."


def container(video, text, log=print):
    """Make the Reel's container and send the video to it -> the container id."""
    k = fresh(keys(), log)
    base = f"https://{k.get('host', 'graph.instagram.com')}/{VERSION}"
    auth = {"Authorization": f"Bearer {k['token']}"}
    c = call("POST", f"{base}/{k['user_id']}/media", headers=auth,
             params={"media_type": "REELS", "upload_type": "resumable", "caption": text, "share_to_feed": "true",
                     "is_ai_generated": "true"})                    # our anchors and voices are AI: Meta labels the Reel
    size = pathlib.Path(video).stat().st_size
    with open(video, "rb") as fh:
        r = call("POST", c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{VERSION}/{c['id']}", data=fh.read(),
                 headers={"Authorization": f"OAuth {k['token']}", "offset": "0", "file_size": str(size)}, timeout=900)
    if not r.get("success", True):
        raise Refused(f"Instagram did not take the video: {str(r)[:200]}")
    log(f"instagram: container {c['id']} made, {size / 1e6:.1f} MB sent")
    return c["id"]


def publish(cid, log=print):
    """Wait until Instagram has processed the container, publish it -> {"id", "url"}."""
    k = keys()
    base = f"https://{k.get('host', 'graph.instagram.com')}/{VERSION}"
    auth = {"Authorization": f"Bearer {k['token']}"}
    end = time.monotonic() + WAIT_S
    while True:
        s = call("GET", f"{base}/{cid}", {"fields": "status_code,status"}, auth)
        if s.get("status_code") in ("FINISHED", "PUBLISHED"):
            break
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            raise Refused(f"Instagram could not process the video: {s.get('status') or s.get('status_code')}")
        if time.monotonic() > end:
            raise Refused("Instagram is still processing the video after 10 minutes. Post again later.")
        time.sleep(POLL_S)
    m = call("POST", f"{base}/{k['user_id']}/media_publish", {"creation_id": cid}, auth)
    url = call("GET", f"{base}/{m['id']}", {"fields": "permalink"}, auth).get("permalink")
    log(f"instagram: published {m['id']} {url}")
    return {"id": m["id"], "url": url}


if __name__ == "__main__":                                          # python3 instagram.py whoami: is the token good?
    import sys
    k = keys()
    if not k:
        sys.exit(f"not connected: no keys in {KEYS}")
    print(call("GET", f"https://{k.get('host', 'graph.instagram.com')}/{VERSION}/{k['user_id']}",
               {"fields": "username" if k.get("host", "graph.instagram.com") == "graph.instagram.com" else "username,name"},
               {"Authorization": f"Bearer {k['token']}"}))
