#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

MAX_BATCH="${MAX_BATCH:-32}"
BATCH_WAIT_MS="${BATCH_WAIT_MS:-5}"
IMGSZ="${IMGSZ:-960}"
CONF_THRESHOLD="${CONF_THRESHOLD:-0.25}"
BEST_MODEL="${BEST_MODEL:-$SCRIPT_DIR/../train/runs/detect/train/weights/best.pt}"
BASELINE_MODEL="${BASELINE_MODEL:-$(dirname -- "$BEST_MODEL")/baseline.pt}"
export MAX_BATCH BATCH_WAIT_MS IMGSZ CONF_THRESHOLD BEST_MODEL BASELINE_MODEL

pids=()
stop_servers() {
  if ((${#pids[@]})); then
    kill "${pids[@]}" 2>/dev/null || true
    wait "${pids[@]}" 2>/dev/null || true
  fi
}
trap stop_servers EXIT INT TERM

for port in 8101 8102 8103 8104; do
  CUDA_VISIBLE_DEVICES=0 GPU_ID=0 YOLO_DEVICE=0 \
    uvicorn server:app --host 127.0.0.1 --port "$port" --workers 1 &
  pids+=("$!")
done
for port in 8201 8202 8203 8204; do
  CUDA_VISIBLE_DEVICES=1 GPU_ID=1 YOLO_DEVICE=0 \
    uvicorn server:app --host 127.0.0.1 --port "$port" --workers 1 &
  pids+=("$!")
done

# Wait for all of them. Do not exit when one group dies: the failover test (C4)
# stops every GPU 1 process (ports 82xx) while GPU 0 must keep serving.
wait
