#!/bin/bash
# RIG-Video's GPU hold on a shared box (t3, t8) (user 2026-12-12): while one of our jobs works on this box, the other
# teams' GPU services listed in gpuhold.units (next to this script) are stopped; when our last job is done they start
# again. t7 is held for the whole night window instead (server/nightgpu.py); t3 and t8 only per job.
#   gpuhold.sh take ID   our job ID starts (or is still working: a refresh); the first holder stops the listed units
#   gpuhold.sh give ID   our job ID is done; the last holder starts again exactly what was stopped
#   gpuhold.sh sweep     timer (every 5 min): a holder not refreshed for 90 min is gone (t7 died): give its turn back
#   gpuhold.sh status
set -u
D=$HOME/.rigvideo-hold; HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$D/holders"
exec 9>"$D/lock"; flock 9
log() { echo "$(date -u +%FT%TZ) $*" >> "$D/log"; }
units() { grep -vE '^\s*(#|$)' "$HERE/gpuhold.units" 2>/dev/null; }
pause() {
  [ -e "$D/paused" ] && return
  : > "$D/paused"
  for u in $(units); do
    if systemctl --user is-active -q "$u"; then systemctl --user stop "$u" && echo "$u" >> "$D/paused" && log "stopped $u"; fi
  done
}
restore() {
  [ -e "$D/paused" ] || return
  for u in $(cat "$D/paused"); do systemctl --user start "$u" && log "started $u"; done
  rm -f "$D/paused"
}
case "${1:-}" in
  take)  [[ "${2:-}" =~ ^[A-Za-z0-9_.-]+$ ]] || { echo "usage: gpuhold.sh take ID" >&2; exit 2; }
         touch "$D/holders/$2"; pause; log "take $2" ;;
  give)  [[ "${2:-}" =~ ^[A-Za-z0-9_.-]+$ ]] || { echo "usage: gpuhold.sh give ID" >&2; exit 2; }
         rm -f "$D/holders/$2"; log "give $2"
         [ -z "$(ls -A "$D/holders")" ] && restore ;;
  sweep) find "$D/holders" -type f -mmin +90 -print -delete | sed 's|.*/|stale holder |' | while read -r l; do log "$l"; done
         [ -z "$(ls -A "$D/holders")" ] && restore ;;
  status) echo "holders: $(ls "$D/holders" | tr '\n' ' ')"; echo "paused: $(tr '\n' ' ' < "$D/paused" 2>/dev/null)" ;;
  *) echo "usage: gpuhold.sh take|give ID | sweep | status" >&2; exit 2 ;;
esac
exit 0
