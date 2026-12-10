"""Facebook, the DNL Page (user 2026-12-10): a finished video goes up on the Page when it goes public on YouTube.

Same keys file as Instagram (instagram.KEYS): the Page token (Facebook Login, does not expire) with pages_manage_posts,
"page_id", and "facebook": true once that permission was granted. No flag = not connected; nothing is posted.

A 9:16 video of 3-90 s goes up as a Reel (start, send the file, finish = publish); anything else (the 16:9 anchor
videos) as a Page video. The video id is kept by the caller once the file is sent, so a retry never posts twice."""
import json
import pathlib
import time
import urllib.request
import uuid

from instagram import VERSION, Refused, call, keys

GRAPH = f"https://graph.facebook.com/{VERSION}"
REEL_S = (3, 90)                                                    # Facebook Reels: 9:16, 3 to 90 seconds
WAIT_S, POLL_S = 900, 10


def connected():
    k = keys()
    return bool(k and k.get("facebook") and k.get("page_id"))


def is_reel(width, height, seconds):
    return width * 16 == height * 9 and REEL_S[0] <= seconds <= REEL_S[1]


def reel_upload(video, log=print):
    """Start a Reel and send the file -> its video id (not published yet)."""
    k = keys()
    s = call("POST", f"{GRAPH}/{k['page_id']}/video_reels", {"upload_phase": "start"},
             {"Authorization": f"Bearer {k['token']}"})
    size = pathlib.Path(video).stat().st_size
    with open(video, "rb") as fh:
        r = call("POST", f"https://rupload.facebook.com/video-upload/{VERSION}/{s['video_id']}", data=fh.read(),
                 headers={"Authorization": f"OAuth {k['token']}", "offset": "0", "file_size": str(size)}, timeout=900)
    if not r.get("success"):
        raise Refused(f"Facebook did not take the video: {str(r)[:200]}")
    log(f"facebook: reel {s['video_id']} sent, {size / 1e6:.1f} MB")
    return s["video_id"]


def reel_publish(vid, text):
    k = keys()
    r = call("POST", f"{GRAPH}/{k['page_id']}/video_reels", {"upload_phase": "finish", "video_id": vid,
             "video_state": "PUBLISHED", "description": text, "is_ai_generated": "true"},
             {"Authorization": f"Bearer {k['token']}"})
    if not r.get("success"):
        raise Refused(f"Facebook did not publish the Reel: {str(r)[:200]}")


def page_video(video, title, text, log=print):
    """A Page video (not a Reel), sent in one request -> its video id (published)."""
    k = keys()
    b = uuid.uuid4().hex
    head = "".join(f'--{b}\r\nContent-Disposition: form-data; name="{n}"\r\n\r\n{v}\r\n'
                   for n, v in (("title", title), ("description", text), ("published", "true"))).encode()
    body = head + (f'--{b}\r\nContent-Disposition: form-data; name="source"; filename="video.mp4"\r\n'
                   "Content-Type: video/mp4\r\n\r\n").encode() + pathlib.Path(video).read_bytes() + f"\r\n--{b}--\r\n".encode()
    r = call("POST", f"https://graph-video.facebook.com/{VERSION}/{k['page_id']}/videos", data=body, timeout=1800,
             headers={"Authorization": f"Bearer {k['token']}", "Content-Type": f"multipart/form-data; boundary={b}"})
    log(f"facebook: page video {r['id']} sent, {len(body) / 1e6:.1f} MB")
    return r["id"]


def wait(vid, log=print):
    """Until Facebook has processed and published the video -> its link."""
    k = keys()
    auth = {"Authorization": f"Bearer {k['token']}"}
    end = time.monotonic() + WAIT_S
    while True:
        s = call("GET", f"{GRAPH}/{vid}", {"fields": "status,permalink_url"}, auth)
        st = s.get("status") or {}
        if st.get("video_status") in ("error", "upload_failed", "expired") or "error" in (
                (st.get("processing_phase") or {}).get("status"), (st.get("publishing_phase") or {}).get("status")):
            raise Refused(f"Facebook could not process the video: {json.dumps(st)[:200]}")
        if st.get("video_status") == "ready" and (st.get("publishing_phase") or {}).get("status", "complete") in ("complete", "completed"):
            link = s.get("permalink_url") or f"/{vid}"
            url = link if link.startswith("http") else f"https://www.facebook.com{link}"
            log(f"facebook: published {vid} {url}")
            return url
        if time.monotonic() > end:
            raise Refused("Facebook is still processing the video after 15 minutes. Post again later.")
        time.sleep(POLL_S)


if __name__ == "__main__":                                          # python3 facebook.py: can the token post on the Page?
    k = keys()
    auth = {"Authorization": f"Bearer {k['token']}"}
    print(call("GET", f"{GRAPH}/{k['page_id']}", {"fields": "name"}, auth))
    print(call("GET", f"{GRAPH}/debug_token", {"input_token": k["token"]}, auth)["data"].get("scopes"))
