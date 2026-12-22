#!/bin/bash
# t7, every minute (rigvideo-keepalive.timer): the site and its public link are never left down (owner 2026-12-22, after
# other GPU jobs stopped them and did not start them again: nights of 12-16..20 lost).
# To stop the site on purpose: touch ~/.config/rigvideo/keepalive.off first (and remove it afterwards).
MISSES=$HOME/.rigvideo-keepalive-misses
up() { systemctl --user is-active -q "$1"; }
start() { echo "keepalive: $1 was not running: starting it"; systemctl --user start "$1"; }

up rigvideo-api || { start rigvideo-api; rm -f "$MISSES"; }
[ ! -s "$HOME/.config/rigvideo/tunnel.token" ] || up rigvideo-tunnel || start rigvideo-tunnel

# The clip checker takes GPU memory and anchor renders pause it, so only in the hour before the night window. A hold's
# start condition on it still applies.
[ "${KA_HOUR:-$(TZ=Asia/Kolkata date +%H)}" != 00 ] || up vo-vision || start vo-vision

# running but not answering five checks in a row: restart (KillMode=process: jobs at work keep going)
if ! up rigvideo-api || curl -sf -m 15 http://100.72.225.89:8770/api/health | grep -q '"ok":true'; then
  rm -f "$MISSES"
else
  n=$(( $(cat "$MISSES" 2>/dev/null || echo 0) + 1 ))
  echo "$n" > "$MISSES"
  if [ "$n" -ge 5 ]; then
    echo "keepalive: rigvideo-api did not answer $n checks in a row: restarting it"
    rm -f "$MISSES"; systemctl --user restart rigvideo-api
  fi
fi
exit 0
