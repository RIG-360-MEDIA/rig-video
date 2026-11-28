#!/bin/bash
# The footage repo's yt-dlp. Node 22: yt-dlp 2026.10+ marks node 20 unsupported (JS challenge solver off).
# Direct first. Through Cloudflare WARP (warp-proxy.service, userspace wireproxy, 127.0.0.1:18091) only when YouTube
# refuses the office IP (2026-11-25: LOGIN_REQUIRED for every client) and the tunnel really reaches YouTube.
# 2026-11-28: the block was gone, but the tunnel kept dropping (193 failed handshakes in 45 min) and every download
# that went into it stalled ~175 s; a clip check spent 20 of its 33 min downloading. Direct: 4-13 s a video.
# RV_YTDLP_REAL / RV_YTDLP_NODE / RV_WARP_PROXY: for tests only (tests/test_ytdlp_wrapper.py).
Y=${RV_YTDLP_REAL:-$HOME/anchor-studio/repos/social_verifier/.venv/bin/yt-dlp}
NODE=${RV_YTDLP_NODE:-$HOME/.nvm/versions/node/v22.23.5/bin/node}
W=${RV_WARP_PROXY:-socks5h://127.0.0.1:18091}
err=$(mktemp)
trap 'rm -f "$err"' EXIT
"$Y" --js-runtimes "node:$NODE" "$@" 2>"$err"
rc=$?
cat "$err" >&2
if [ $rc -ne 0 ] && grep -qiE "sign in to confirm|login_required|not a bot|HTTP Error 429" "$err" &&
   [ "$(curl -s -m4 -o /dev/null -w "%{http_code}" -x "$W" https://www.youtube.com/generate_204)" = 204 ]; then
  echo "ytdlp_node: YouTube refused the direct download, retrying through WARP" >&2
  "$Y" --js-runtimes "node:$NODE" --proxy "$W" "$@"
  exit $?
fi
exit $rc
