#!/usr/bin/env bash
# RIG-Video night watch on trijya-8 (rigvideo-nightwatch.timer, every 2 min; acts 23:50-07:10 IST only). User 2026-12-08:
# on 12-08 t7 went down at 03:21 IST and stayed off until someone switched it on at 10:00 (0 videos). From another box,
# this checks that t7 and our model servers are up through the night and fixes what it can:
#   - t7 off (its Windows and its Linux side both unreachable for 3 checks in a row): wake it (wake-on-LAN from this
#     machine's Windows, on t7's office network), again every 15 min while it stays down. A t7 that hangs while still
#     powered cannot be woken: the log says so; it needs someone to press reset.
#   - our vision model on t8 (vision-llm) not running: start it.
#   - anything else wrong (API not answering, its job loop dead, t7's vision model or t3 unreachable): logged.
# It never touches other teams' services. Log: ~/vision/nightwatch/log.txt; last check: ~/vision/nightwatch/status.json.
set -uo pipefail
S=${NW_STATE:-$HOME/vision/nightwatch}; mkdir -p "$S"
T7=${NW_T7:-100.72.225.89}; T7W=${NW_T7_WIN:-100.99.123.49}; T7W_PORT=${NW_T7_WIN_PORT:-2200}; T3=${NW_T3:-100.99.155.88}
SSH_PORT=${NW_SSH_PORT:-22}
PS=${NW_POWERSHELL:-/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe}
MAC=${NW_T7_MAC:-74,56,3C,4E,A8,3C}; BCAST=${NW_BCAST:-192.168.29.255}
hm=${NW_NOW:-$(TZ=Asia/Kolkata date +%H%M)}; hm=$((10#$hm))
[ "$hm" -ge 2350 ] || [ "$hm" -lt 710 ] || exit 0

log() { echo "$(TZ=Asia/Kolkata date '+%F %T') $*" >> "$S/log.txt"; }
up() { timeout 5 bash -c "</dev/tcp/$1/$2" 2>/dev/null; }
count() { local n; n=$(( $(cat "$S/$1" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$S/$1"; echo "$n"; }

win=no; up "$T7W" "$T7W_PORT" && win=yes
lin=no; up "$T7" "$SSH_PORT" && lin=yes
health=$(curl -s -m 10 "http://$T7:8770/api/health" || true)
api=no; echo "$health" | grep -q '"ok":true' && api=yes
loop=no; echo "$health" | grep -q '"monitor":true' && loop=yes
vis7=no; curl -s -m 10 -o /dev/null "http://$T7:11620/health" && vis7=yes
t3=no; up "$T3" "$SSH_PORT" && t3=yes
vis8=no; systemctl --user is-active -q vision-llm && vis8=yes

if [ $win = no ] && [ $lin = no ]; then
    n=$(count down)
    last=$(cat "$S/woke_at" 2>/dev/null || echo 0)
    if [ "$n" -ge 3 ] && [ $(( $(date +%s) - last )) -ge 900 ]; then
        "$PS" -NoProfile -Command "\$m=[byte[]]($(echo "$MAC" | sed 's/[0-9A-Fa-f][0-9A-Fa-f]/0x&/g')); \$p=[byte[]](,0xFF*6)+(\$m*16);
            \$u=New-Object Net.Sockets.UdpClient; \$u.EnableBroadcast=\$true;
            foreach(\$port in 9,7){foreach(\$i in 1..3){[void]\$u.Send(\$p,\$p.Length,'$BCAST',\$port)}}; \$u.Close()" >/dev/null 2>&1 \
            && log "t7 down for $n checks: wake-on-LAN sent" || log "t7 down for $n checks: wake-on-LAN FAILED to send"
        date +%s > "$S/woke_at"
        [ "$last" != 0 ] && log "t7 still down after an earlier wake: it may be hung while powered; it needs a reset by hand"
    else
        log "t7 unreachable ($n in a row)"
    fi
else
    [ -f "$S/down" ] && log "t7 reachable again (Windows $win, Linux $lin)"
    rm -f "$S/down" "$S/woke_at"
    [ $lin = no ] && log "t7: Windows is up but its Linux side is not"
    [ $lin = yes ] && [ $api = no ] && log "t7: RIG-Video API not answering"
    [ $api = yes ] && [ $loop = no ] && log "t7: API up but its job loop is not running"
    [ $lin = yes ] && [ $vis7 = no ] && log "t7: vision model (vo-vision :11620) not answering"
fi
[ $t3 = no ] && log "t3 unreachable (script and voice models)"
if [ $vis8 = no ]; then
    systemctl --user start vision-llm && log "t8: vision-llm was not running; started" || log "t8: vision-llm would not start"
fi
printf '{"at":"%s","t7_windows":"%s","t7_linux":"%s","api":"%s","job_loop":"%s","t7_vision":"%s","t3":"%s","t8_vision":"%s"}\n' \
    "$(TZ=Asia/Kolkata date '+%F %T')" $win $lin $api $loop $vis7 $t3 $vis8 > "$S/status.json"
exit 0
