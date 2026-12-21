#!/usr/bin/env bash
# Track A (CoolerCheck) on the rented 2-GPU machine. Run each step from the local machine:
#   ssh ... 'bash -s' -- <step> < ai/ops/remote_a.sh
# Secrets come on stdin (one line) and are never written into the repository:
#   recorder : GH_EVIDENCE_TOKEN      setup : ROBOFLOW_API_KEY      serve : AI_API_KEY
# Steps (in order, see RUNBOOK-A.md):
#   recorder        clone evidence-live, PHASE=setup, start recorder.py (FIRST job on the machine)
#   setup           packages, repo, hidden_eval, torch check (True 2), prepare_data.py
#   serve <c1|c2|c3> api_key.conf + NGINX config + the matching ai/serve processes
#   feed <id> <rate> dashboard feed on 127.0.0.1:8090 (timelapse via ssh tunnel)
set -euo pipefail
STEP="${1:?step}"; shift || true
TAG=hw-1a-cy85i0
NONCE=cy85i013nsye
REPO=https://github.com/pakpyan-claude/cwn-id1-track-a.git
APP=~/hw/app
export DEBIAN_FRONTEND=noninteractive

case "$STEP" in
recorder)
  read -r GH_EVIDENCE_TOKEN
  command -v git >/dev/null || { apt-get update -qq && apt-get install -y -qq git >/dev/null; }
  [ -d ~/evidence ] || git clone -q --branch evidence-live --single-branch \
      "https://x-access-token:${GH_EVIDENCE_TOKEN}@github.com/pakpyan-claude/cwn-id1-track-a.git" ~/evidence
  unset GH_EVIDENCE_TOKEN
  mkdir -p ~/hw/results ~/evidence/evidence/live/timelapse/frames
  echo setup > ~/hw/PHASE
  test "$(sha256sum ~/recorder.py | cut -d' ' -f1)" = 954d3c36115e00a9f0d90f5f1024283e3d6addc6126e3ac0ead50517545d4f3a
  IID="${1:-}"
  cd ~ && setsid nohup python3 recorder.py --nonce "$NONCE" --examinee 1a --repo ~/evidence \
      --watch ~/hw/results --phase-file ~/hw/PHASE ${IID:+--instance-id "$IID"} < /dev/null > ~/recorder.log 2>&1 &
  echo "recorder pid $!"; sleep 20; head -5 ~/recorder.log
  ;;
setup)
  read -r ROBOFLOW_API_KEY; export ROBOFLOW_API_KEY
  test "$(cat ~/hw/PHASE)" = setup
  apt-get update -qq && apt-get install -y -qq curl nginx libgl1 libglib2.0-0 ffmpeg unzip >/dev/null
  service nginx stop >/dev/null 2>&1 || true
  pip install -q "ultralytics==8.4.248" fastapi "uvicorn[standard]" python-multipart aiohttp requests \
      roboflow pillow matplotlib 2>&1 | tail -2
  [ -d ~/repo ] || git clone -q "$REPO" ~/repo
  ln -sfn ~/repo/hw/app "$APP"
  [ -d ~/hidden_eval ] || { unzip -q ~/hidden_eval_p10_coolercheck.zip -d ~ && ls ~/hidden_eval | wc -l; }
  python3 -c "import torch;print(torch.cuda.is_available(), torch.cuda.device_count())" | tee /dev/stderr | grep -qx "True 2"
  cd "$APP" && python3 ai/train/prepare_data.py
  unset ROBOFLOW_API_KEY
  ls -la ~/hw/results/train/
  ;;
serve)
  CFG="${1:?c1|c2|c3}"
  read -r AI_API_KEY
  printf '"Bearer %s" 1;\n' "$AI_API_KEY" > /etc/nginx/api_key.conf && chmod 600 /etc/nginx/api_key.conf
  mkdir -p ~/hw/results/serving
  pkill -f "uvicorn server:app" || true; nginx -s quit 2>/dev/null || true; sleep 3
  set -a; . ~/hw/results/train/serve.env; set +a
  cd "$APP/ai/serve"
  case "$CFG" in
    c1) CUDA_VISIBLE_DEVICES=0 GPU_ID=0 YOLO_DEVICE=0 MAX_BATCH=1 setsid nohup uvicorn server:app --host 127.0.0.1 --port 8101 --workers 1 < /dev/null > /tmp/serve_8101.log 2>&1 & ;;
    c2) for p in 8101 8102 8103 8104; do CUDA_VISIBLE_DEVICES=0 GPU_ID=0 YOLO_DEVICE=0 setsid nohup uvicorn server:app --host 127.0.0.1 --port $p --workers 1 < /dev/null > /tmp/serve_$p.log 2>&1 & done ;;
    c3) setsid nohup bash start_c3.sh < /dev/null > /tmp/serve_c3.log 2>&1 & ;;
  esac
  nginx -t -c "$APP/ai/serve/nginx_$CFG.conf" && nginx -c "$APP/ai/serve/nginx_$CFG.conf"
  for i in $(seq 1 60); do curl -sf -o /dev/null http://127.0.0.1:8080/healthz && break; sleep 2; done
  curl -s -D - -o /dev/null http://127.0.0.1:8080/healthz | grep -iE "^HTTP|^x-upstream"
  ;;
feed)
  pkill -f "ai/ops/feed.py" || true
  setsid nohup python3 "$APP/ai/ops/feed.py" --instance-id "${1:-}" --rate "${2:-0}" < /dev/null > ~/feed.log 2>&1 &
  sleep 1; curl -s http://127.0.0.1:8090/dashboard/metrics.json; echo
  ;;
*) echo "unknown step $STEP"; exit 2 ;;
esac
