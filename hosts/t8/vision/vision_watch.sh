#!/bin/bash
# t8: restart vision-llm (RIG-Video's footage judge, :11610) when it stops answering twice in a row (timer, every 5 min).
# 2026-12-12 night: footage searches could not reach it for 3.5 h. (A frozen WSL stops this too: t7 then uses Groq.)
S=$HOME/.rigvideo-vision-watch
systemctl --user is-active -q vision-llm || exit 0                 # stopped on purpose (or starting): not ours to judge
if curl -sf -m 20 http://100.95.0.11:11610/health | grep -q ok; then rm -f "$S"; exit 0; fi
if [ -e "$S" ]; then
  echo "$(date -u +%FT%TZ) vision-llm not answering twice: restart" >> "$HOME/vision/watch.log"
  rm -f "$S"; systemctl --user restart vision-llm
else
  touch "$S"
fi
