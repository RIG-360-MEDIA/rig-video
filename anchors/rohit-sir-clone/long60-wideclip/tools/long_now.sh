#!/bin/bash
# 60 s long-form test (2026-12-04): same pause/restore as d1_now.sh, renders long1204.py.
cd ~/anchor-studio/rohit_voice_1128
LOG=likeness_1130/../long_1204/run_long60.log; echo "start $(date -u +%H:%M:%S) UTC" > $LOG
EXTRA=""
for u in mesh-llm.service collect-video-worker.timer; do systemctl --user is-active --quiet $u && EXTRA="$EXTRA $u"; done
echo "extra units active before: $EXTRA" >> $LOG
# backup: bring the extras back in 150 min even if this script dies
[ -n "$EXTRA" ] && systemd-run --user --unit=long60-restore --on-active=200min systemctl --user start $EXTRA >> $LOG 2>&1
systemctl --user stop collect-video-worker.timer collect-video-worker.service mesh-llm.service >> $LOG 2>&1
sleep 10; nvidia-smi --query-gpu=memory.used --format=csv,noheader >> $LOG
python3 long1204.py --pause >> $LOG 2>&1
echo "render exit $? $(date -u +%H:%M:%S)" >> $LOG
[ -n "$EXTRA" ] && systemctl --user start $EXTRA >> $LOG 2>&1
systemctl --user stop long60-restore.timer >> $LOG 2>&1
sleep 20
echo "--- release check $(date -u +%H:%M:%S)" >> $LOG
pgrep -af "ComfyUI-v038/main.py" >> $LOG || echo "no ComfyUI of ours left" >> $LOG
nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader >> $LOG
for u in mesh-llm.service collect-video-worker.timer ollama-robin.service pt-worker-box-gpu.service collect-ollama.service vo-vision.service; do echo "$u $(systemctl --user is-active $u)" >> $LOG; done
echo "ALL DONE" >> $LOG
