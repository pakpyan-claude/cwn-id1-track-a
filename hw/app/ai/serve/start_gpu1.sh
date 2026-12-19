#!/usr/bin/env bash
# Restart only the GPU 1 group (ports 8201-8204) after the failover window (C4).
# Same environment as start_c3.sh; processes run detached so loadgen can return.
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"
MAX_BATCH="${MAX_BATCH:-32}"; BATCH_WAIT_MS="${BATCH_WAIT_MS:-5}"; IMGSZ="${IMGSZ:-960}"
CONF_THRESHOLD="${CONF_THRESHOLD:-0.25}"
BEST_MODEL="${BEST_MODEL:-$SCRIPT_DIR/../train/runs/detect/train/weights/best.pt}"
BASELINE_MODEL="${BASELINE_MODEL:-$(dirname -- "$BEST_MODEL")/baseline.pt}"
export MAX_BATCH BATCH_WAIT_MS IMGSZ CONF_THRESHOLD BEST_MODEL BASELINE_MODEL
for port in 8201 8202 8203 8204; do
  CUDA_VISIBLE_DEVICES=1 GPU_ID=1 YOLO_DEVICE=0 \
    nohup uvicorn server:app --host 127.0.0.1 --port "$port" --workers 1 > "/tmp/serve_$port.log" 2>&1 &
done
echo "GPU 1 group restarted on 8201-8204"
