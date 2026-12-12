#!/usr/bin/env bash
# t8 end of a RIG-Video deploy. The deploy key from t7 (~/.ssh/rigvideo_deploy_t8) is forced to this script in
# ~/.ssh/authorized_keys:  command="/home/trijya-8/vision/deploy_recv.sh",restrict ssh-ed25519 ... rigvideo-deploy@t7
# stdin: a tar of the repo's hosts/t8 (vision/, systemd/). Installs them, keeps vision-llm enabled for boot and restarts
# it only when its start script changed; keeps the night watch timer on. Nothing else on t8 is touched.
set -euo pipefail
# Also the GPU hold from t7's footage searches (user 2026-12-12): "gpuhold take|give ID" runs ~/vision/gpuhold.sh.
if [[ "${SSH_ORIGINAL_COMMAND:-}" =~ ^gpuhold\ (take|give)\ ([A-Za-z0-9_.-]+)$ ]]; then
  exec "$HOME/vision/gpuhold.sh" "${BASH_REMATCH[1]}" "${BASH_REMATCH[2]}"
fi
[ "${SSH_ORIGINAL_COMMAND:-deploy}" = deploy ] || { echo "only: deploy, gpuhold take|give ID" >&2; exit 2; }
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
tar -xzf - -C "$T"
ch=$(rsync -a --itemize-changes "$T/vision/" "$HOME/vision/" | grep -v '^\.' || true)
rsync -a "$T/systemd/" "$HOME/.config/systemd/user/"
echo "$ch"
systemctl --user daemon-reload
systemctl --user enable -q vision-llm
systemctl --user enable --now -q rigvideo-nightwatch.timer          # night watch over t7 (nightwatch.sh)
systemctl --user enable --now -q rigvideo-gpuhold-sweep.timer       # gives the GPU back if a holding job is gone
systemctl --user enable --now -q rigvideo-vision-watch.timer        # restarts vision-llm when it stops answering
if echo "$ch" | grep -q vision_serve.sh || ! systemctl --user is-active -q vision-llm; then
  systemctl --user restart vision-llm
fi
echo "t8 ok"
