#!/bin/bash
# usage: vox_now.sh d1|long — refuses if our ComfyUI is already up or it is inside the RIG-Video night window (00:00-07:00 IST);
# stops mesh-llm + Collect's video timer, pauses the GPU tenants (gpu.pause), renders, restores everything, checks the release.
MODE=$1; cd ~/anchor-studio/rohit_voice_1128; LOG=vox_1207/run_$MODE.log; echo "start $(date -u +%T) UTC" > $LOG
pgrep -f "ComfyUI-v038/main.py" >/dev/null && { echo "ComfyUI :8199 already running - not starting" >> $LOG; exit 1; }
h=$(TZ=Asia/Kolkata date +%H%M); [ "$h" -lt 0700 ] && { echo "inside the night window ($h IST) - not starting" >> $LOG; exit 1; }
EXTRA=""; for u in mesh-llm.service collect-video-worker.timer; do systemctl --user is-active --quiet $u && EXTRA="$EXTRA $u"; done
echo "extra units active before: $EXTRA" >> $LOG
[ -n "$EXTRA" ] && systemd-run --user --unit=vox-$MODE-restore --on-active=130min systemctl --user start $EXTRA >> $LOG 2>&1
systemctl --user stop collect-video-worker.timer collect-video-worker.service mesh-llm.service >> $LOG 2>&1
sleep 10; nvidia-smi --query-gpu=memory.used --format=csv,noheader >> $LOG
python3 ~/rohit_voice_clone/test1207/vox1207.py run $MODE --pause >> $LOG 2>&1
echo "render exit $? $(date -u +%T)" >> $LOG
[ -n "$EXTRA" ] && systemctl --user start $EXTRA >> $LOG 2>&1
systemctl --user stop vox-$MODE-restore.timer >> $LOG 2>&1
sleep 20; echo "--- release check $(date -u +%T)" >> $LOG
pgrep -af "ComfyUI-v038/main.py" >> $LOG || echo "no ComfyUI of ours left" >> $LOG
nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader >> $LOG
for u in mesh-llm.service collect-video-worker.timer ollama-robin.service pt-worker-box-gpu.service collect-ollama.service vo-vision.service; do echo "$u $(systemctl --user is-active $u)" >> $LOG; done
echo "ALL DONE" >> $LOG
