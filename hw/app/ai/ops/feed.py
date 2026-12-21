#!/usr/bin/env python3
"""Dashboard feed on the rented machine (Live Training Dashboard, evidence step 4).

  nohup python3 ~/hw/app/ai/ops/feed.py --instance-id <id> --rate 0.498 > ~/feed.log 2>&1 &

Listens on 127.0.0.1:8090 only; the local machine reaches it through
`ssh -L 8090:127.0.0.1:8090`. Read-only, stdlib only. Serves:

  /dashboard/nvidia-smi.json   /usr/bin/nvidia-smi, read on each request
  /dashboard/metrics.json      phase (~/hw/PHASE), short commit of ~/evidence, instance id,
                               hourly rate, machine uptime
  /dashboard/train-log.csv     ~/hw/results/train/train-log.csv
  /dashboard/val-log.csv       ~/hw/results/train/val-log.csv
  /dashboard/baseline_predictions.jsonl, /dashboard/predictions.jsonl
                               ~/hw/results/quality/
Missing files answer 404 (the dashboard shows "waiting").
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOME = Path.home()
RESULTS = HOME / "hw" / "results"
FILES = {
    "/dashboard/train-log.csv": RESULTS / "train" / "train-log.csv",
    "/dashboard/val-log.csv": RESULTS / "train" / "val-log.csv",
    "/dashboard/baseline_predictions.jsonl": RESULTS / "quality" / "baseline_predictions.jsonl",
    "/dashboard/predictions.jsonl": RESULTS / "quality" / "predictions.jsonl",
}
ARGS: argparse.Namespace


def gpus() -> dict:
    out = subprocess.run(
        ["/usr/bin/nvidia-smi", "--query-gpu=index,utilization.gpu,memory.used,memory.total,temperature.gpu",
         "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10, check=True).stdout
    rows = []
    for line in out.strip().splitlines():
        i, util, used, total, temp = [v.strip() for v in line.split(",")]
        rows.append({"index": int(i), "utilization": int(util), "memory_used_mib": int(used),
                     "memory_total_mib": int(total), "temperature_c": int(temp)})
    return {"gpus": rows, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def metrics() -> dict:
    phase_file = HOME / "hw" / "PHASE"
    phase = phase_file.read_text().strip() if phase_file.is_file() else "setup"
    commit = subprocess.run(["git", "-C", str(HOME / "evidence"), "rev-parse", "--short", "HEAD"],
                            capture_output=True, text=True).stdout.strip() or None
    try:  # age of PID 1 = since the container (instance) started; /proc/uptime is the host's
        up = float(subprocess.run(["ps", "-o", "etimes=", "-p", "1"], capture_output=True, text=True).stdout)
    except (OSError, ValueError):  # not Linux (local test)
        up = 0.0
    return {"phase": phase, "commit": commit, "instance_id": ARGS.instance_id,
            "instance_status": "running", "hourly_rate": ARGS.rate,
            "uptime": f"{int(up // 3600)}h {int(up % 3600 // 60):02d}m",
            "instance_updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        try:
            if path == "/dashboard/nvidia-smi.json":
                self.send(200, json.dumps(gpus()).encode(), "application/json")
            elif path == "/dashboard/metrics.json":
                self.send(200, json.dumps(metrics()).encode(), "application/json")
            elif path in FILES and FILES[path].is_file():
                self.send(200, FILES[path].read_bytes(), "text/plain; charset=utf-8")
            else:
                self.send(404, b"not found", "text/plain")
        except Exception as exc:  # keep serving; the dashboard shows the error line
            self.send(500, str(exc).encode(), "text/plain")

    def send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args) -> None:
        pass


def main() -> None:
    global ARGS
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8090)
    p.add_argument("--instance-id", default=None)
    p.add_argument("--rate", type=float, default=None, help="$/h shown on the dashboard")
    ARGS = p.parse_args()
    ThreadingHTTPServer(("127.0.0.1", ARGS.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
