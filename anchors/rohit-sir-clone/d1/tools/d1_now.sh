#!/bin/bash
# D1 now (user go 2026-12-04): pause mesh-llm + Collect video worker on top of gpu.pause's four, render wide:d1 with FFN chunks, put everything back.
cd ~/anchor-studio/rohit_voice_1128
LOG=likeness_1130/run_d1c.log; echo "start $(date -u +%H:%M:%S) UTC" > $LOG
EXTRA=""
for u in mesh-llm.service collect-video-worker.timer; do systemctl --user is-active --quiet $u && EXTRA="$EXTRA $u"; done
echo "extra units active before: $EXTRA" >> $LOG
# backup: bring the extras back in 150 min even if this script dies
[ -n "$EXTRA" ] && systemd-run --user --unit=d1c-restore --on-active=150min systemctl --user start $EXTRA >> $LOG 2>&1
systemctl --user stop collect-video-worker.timer collect-video-worker.service mesh-llm.service >> $LOG 2>&1
sleep 10; nvidia-smi --query-gpu=memory.used --format=csv,noheader >> $LOG
FFN_CHUNKS=4 python3 render1130.py wide:d1 --pause >> $LOG 2>&1
echo "render exit $? $(date -u +%H:%M:%S)" >> $LOG
[ -n "$EXTRA" ] && systemctl --user start $EXTRA >> $LOG 2>&1
systemctl --user stop d1c-restore.timer >> $LOG 2>&1
sleep 20
echo "--- release check $(date -u +%H:%M:%S)" >> $LOG
pgrep -af "ComfyUI-v038/main.py" >> $LOG || echo "no ComfyUI of ours left" >> $LOG
nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader >> $LOG
for u in mesh-llm.service collect-video-worker.timer ollama-robin.service pt-worker-box-gpu.service collect-ollama.service vo-vision.service; do echo "$u $(systemctl --user is-active $u)" >> $LOG; done
echo "ALL DONE" >> $LOG
