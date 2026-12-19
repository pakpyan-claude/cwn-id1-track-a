#!/usr/bin/env python3
"""Closed-loop serving benchmark for CoolerCheck's YOLO HTTP endpoint.

Example (run on the GPU host after selecting the matching NGINX config):
  AI_API_KEY=... python ai/loadgen/loadgen.py \
    --nonce cy85i013nsye --tag hw-1a-cy85i0 \
    --manifest hidden_eval/manifest.csv --images hidden_eval \
    --config c3 --raw results/serving/loadgen_raw.jsonl \
    --summary results/serving/summary.json

Each invocation benchmarks one deployed configuration. Run it once per c1,
c2, and c3 deployment; the raw file is appended so all runs can be combined.

Failover (after c3, same raw/summary files):
  AI_API_KEY=... python ai/loadgen/loadgen.py --config failover \
    --nonce cy85i013nsye --manifest hidden_eval/manifest.csv --images hidden_eval \
    --stop-cmd 'pkill -f "uvicorn server:app .*--port 82"' \
    --restart-cmd 'bash ai/serve/start_gpu1.sh'
  N_f = max(1, floor(c3 capacity x 0.5)) read from summary.json (or --n-users).
  90 s without warm-up; --stop-cmd runs at second 30; --restart-cmd runs after
  second 90. Writes results/serving/failover_timeline.json and summary["failover"].
"""

from __future__ import annotations

import argparse
import asyncio
import subprocess
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_LEVELS = (1, 2, 4, 8, 16, 32, 48, 64, 96, 128, 192, 256)
TIMEOUT_SECONDS = 60
WARMUP_SECONDS = 10
MEASURE_SECONDS = 60


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def read_ids(manifest: Path) -> list[str]:
    with manifest.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or "id" not in reader.fieldnames:
            raise ValueError(f"manifest must contain an 'id' column: {manifest}")
        ids = [str(row["id"]).strip() for row in reader if row.get("id")]
    if not ids:
        raise ValueError(f"manifest contains no IDs: {manifest}")
    if len(ids) != len(set(ids)):
        raise ValueError("manifest contains duplicate IDs")
    return ids


def ordered_ids(ids: list[str], nonce: str) -> list[str]:
    return sorted(ids, key=lambda item_id: hashlib.sha256(f"{nonce}:{item_id}".encode()).hexdigest())


def image_path(image_root: Path, item_id: str) -> Path:
    candidate = image_root / item_id
    if candidate.is_file():
        return candidate
    # Manifests commonly store extensionless IDs while hidden_eval files have
    # an image suffix. Resolve only an exact stem match to avoid fuzzy ordering.
    matches = [path for path in image_root.glob(f"{item_id}.*") if path.is_file()]
    if len(matches) != 1:
        raise FileNotFoundError(f"expected one image for manifest id {item_id!r} in {image_root}")
    return matches[0]


def multipart_payload(path: Path) -> tuple[bytes, str]:
    content = path.read_bytes()
    boundary = f"----CoolerCheck{uuid.uuid4().hex}"
    filename = path.name.replace('"', "")
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + content + f"\r\n--{boundary}--\r\n".encode()
    return body, boundary


def do_request(url: str, api_key: str, path: Path, timeout: float) -> dict[str, Any]:
    body, boundary = multipart_payload(path)
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json",
        },
    )
    start = time.time()
    result: dict[str, Any] = {
        "t_start": utc_now(),
        "t_first": None,
        "t_end": None,
        "status": 0,
        "request_id": None,
        "x_upstream": None,
        "error": None,
    }
    try:
        try:
            response = urllib.request.urlopen(request, timeout=timeout)
        except urllib.error.HTTPError as exc:
            response = exc
        result["status"] = int(response.code)
        result["request_id"] = response.headers.get("X-Request-Id")
        result["x_upstream"] = response.headers.get("X-Upstream")
        result["t_first"] = utc_now()
        payload = response.read()
        result["t_end"] = utc_now()
        if result["status"] != 200:
            result["error"] = f"HTTP {result['status']}"
        else:
            try:
                json.loads(payload)
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                result["error"] = f"invalid JSON response: {exc}"
    except Exception as exc:  # connection errors and socket timeouts
        result["error"] = f"{type(exc).__name__}: {exc}"
        if isinstance(exc, TimeoutError):
            result["error"] = "timeout"
    finally:
        # Include local upload/processing time if the request failed before a
        # response body could be read; timestamps remain UTC for checker use.
        if result["error"] and result["t_end"] is None and time.time() - start >= timeout:
            result["error"] = "timeout"
    return result


def nearest_rank(values: list[float], quantile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(quantile * len(ordered)) - 1)]


def append_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as target:
        for row in rows:
            target.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        target.flush()
        os.fsync(target.fileno())


async def run_level(
    *, config: str, n_users: int, ids: list[str], image_root: Path,
    url: str, key: str, tag: str, timeout: float, raw_path: Path,
    slo_ms: float, run_number: int,
) -> dict[str, Any]:
    level_epoch = time.time()
    level_start = utc_now()
    begin_measure = level_epoch + WARMUP_SECONDS
    end_measure = begin_measure + MEASURE_SECONDS
    stop_launching = end_measure
    rows: list[dict[str, Any]] = []
    rows_lock = asyncio.Lock()

    async def user_loop(user: int) -> None:
        j = 0
        while time.time() < stop_launching:
            item_id = ids[(user + j) % len(ids)]
            j += 1
            path = image_path(image_root, item_id)
            result = await asyncio.to_thread(do_request, url, key, path, timeout)
            row = {
                "tag": tag,
                "request_id": result["request_id"],
                "x_upstream": result["x_upstream"],
                "status": result["status"],
                "error": result["error"],
                "config": config,
                "n": n_users,
                "run": run_number,
                "user": user,
                "item_id": item_id,
                "level_start": level_start,
                "t_start": result["t_start"],
                "t_first": result["t_first"],
                "t_end": result["t_end"],
            }
            async with rows_lock:
                rows.append(row)

    tasks = [asyncio.create_task(user_loop(user)) for user in range(n_users)]
    await asyncio.gather(*tasks)
    append_jsonl(raw_path, rows)

    counted = []
    for row in rows:
        started = datetime.fromisoformat(row["t_start"].replace("Z", "+00:00")).timestamp()
        if begin_measure <= started < end_measure:
            counted.append(row)
    errors = sum(row["error"] is not None or row["status"] != 200 for row in counted)
    successes = [row for row in counted if row["error"] is None and row["status"] == 200]
    latencies = []
    for row in successes:
        if row["t_end"]:
            started = datetime.fromisoformat(row["t_start"].replace("Z", "+00:00")).timestamp()
            ended = datetime.fromisoformat(row["t_end"].replace("Z", "+00:00")).timestamp()
            latencies.append((ended - started) * 1000)
    error_rate = (errors / len(counted) * 100) if counted else 100.0
    p95 = nearest_rank(latencies, 0.95)
    passed = p95 is not None and p95 <= slo_ms and error_rate < 1.0
    return {
        "n": n_users,
        "run": run_number,
        "requests": len(counted),
        "errors": errors,
        "error_rate_pct": round(error_rate, 4),
        "p95_ms": round(p95, 3) if p95 is not None else None,
        "throughput_rps": round(len(successes) / MEASURE_SECONDS, 4),
        "pass": passed,
    }


def to_epoch(value: str) -> float:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def run_shell(command: str) -> None:
    completed = subprocess.run(command, shell=True, check=False)
    print(f"[failover] $ {command} -> exit {completed.returncode}", flush=True)


async def failover(args: argparse.Namespace, n_users: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """C4: closed-loop N_f users for 90 s, stop the GPU 1 group at second 30."""
    ids = ordered_ids(read_ids(args.manifest), args.nonce)
    asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(max_workers=n_users + 8))
    t0_epoch = time.time()
    t0_utc = utc_now()
    end_epoch = t0_epoch + args.failover_duration
    rows: list[dict[str, Any]] = []
    stop_info: dict[str, Any] = {}

    async def user_loop(user: int) -> None:
        j = 0
        while time.time() < end_epoch:
            item_id = ids[(user + j) % len(ids)]
            j += 1
            result = await asyncio.to_thread(do_request, args.url, args.api_key, image_path(args.images, item_id), args.timeout)
            rows.append({
                "tag": args.tag, "request_id": result["request_id"], "x_upstream": result["x_upstream"],
                "status": result["status"], "error": result["error"], "config": "failover",
                "n": n_users, "run": args.run, "user": user, "item_id": item_id,
                "level_start": t0_utc, "t_start": result["t_start"],
                "t_first": result["t_first"], "t_end": result["t_end"],
            })

    async def stopper() -> None:
        await asyncio.sleep(max(0.0, t0_epoch + args.stop_at - time.time()))
        stop_info["epoch"] = time.time()
        stop_info["utc"] = utc_now()
        print(f"[failover] t={stop_info['epoch'] - t0_epoch:.2f}s stop GPU 1 group", flush=True)
        await asyncio.to_thread(run_shell, args.stop_cmd)

    print(f"[failover] N_f={n_users} for {args.failover_duration:.0f}s, stop at {args.stop_at:.0f}s", flush=True)
    await asyncio.gather(stopper(), *(user_loop(user) for user in range(n_users)))
    restart_utc = None
    if args.restart_cmd:
        restart_utc = utc_now()
        await asyncio.to_thread(run_shell, args.restart_cmd)
    rows.sort(key=lambda row: row["t_start"])
    append_jsonl(args.raw, rows)

    stop_rel = stop_info["epoch"] - t0_epoch
    buckets = {"0_30": [0, 0], "30_40": [0, 0], "40_90": [0, 0]}  # [errors, stream_broken]
    for row in rows:
        start_rel = to_epoch(row["t_start"]) - t0_epoch
        end_rel = to_epoch(row["t_end"]) - t0_epoch if row["t_end"] else None
        if start_rel < 30 and not (end_rel is not None and end_rel <= stop_rel):
            key = "30_40"  # started before the stop but still in flight when it happened
        elif start_rel < 30:
            key = "0_30"
        elif start_rel < 40:
            key = "30_40"
        else:
            key = "40_90"
        if row["error"] is not None or row["status"] != 200:
            buckets[key][0] += 1
    result = {
        "n_users": n_users,
        "requests": len(rows),
        "errors_0_30": buckets["0_30"][0],
        "errors_30_40": buckets["30_40"][0],
        "errors_40_90": buckets["40_90"][0],
        "pass": buckets["40_90"][0] == 0,
    }
    timeline = {
        "tag": args.tag,
        "t0_utc": t0_utc,
        "stop_utc": stop_info["utc"],
        "restart_utc": restart_utc,
        "stopped_upstreams": [value.strip() for value in args.stopped_upstreams.split(",") if value.strip()],
        "n_users": n_users,
    }
    return result, timeline


async def benchmark(args: argparse.Namespace) -> dict[str, Any]:
    ids = ordered_ids(read_ids(args.manifest), args.nonce)
    levels = tuple(int(value) for value in args.levels.split(","))
    if not levels or any(value < 1 for value in levels) or tuple(sorted(levels)) != levels:
        raise ValueError("--levels must be an ascending comma-separated list of positive integers")
    # asyncio.to_thread uses the default executor (min(32, cpu + 4) threads), which
    # would silently cap the number of concurrent users. Size it for the top level.
    asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(max_workers=max(levels) + 8))
    results: list[dict[str, Any]] = []
    consecutive_failures = 0
    for n_users in levels:
        print(f"[{args.config}] N={n_users}: warm-up {WARMUP_SECONDS}s + measure {MEASURE_SECONDS}s", flush=True)
        result = await run_level(
            config=args.config,
            n_users=n_users,
            ids=ids,
            image_root=args.images,
            url=args.url,
            key=args.api_key,
            tag=args.tag,
            timeout=args.timeout,
            raw_path=args.raw,
            slo_ms=args.slo_ms,
            run_number=args.run,
        )
        results.append(result)
        print(f"[{args.config}] N={n_users} p95={result['p95_ms']}ms error={result['error_rate_pct']}% pass={result['pass']}", flush=True)
        consecutive_failures = 0 if result["pass"] else consecutive_failures + 1
        if consecutive_failures >= 2:
            break
    capacity = max((item["n"] for item in results if item["pass"]), default=0)
    return {"capacity": capacity, "levels": results}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", choices=("c1", "c2", "c3", "failover"), required=True)
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--tag", default=os.getenv("STUDENT_TAG", "hw-1a-cy85i0"))
    parser.add_argument("--manifest", type=Path, required=True, help="hidden_eval/manifest.csv")
    parser.add_argument("--images", type=Path, required=True, help="directory containing hidden_eval images")
    parser.add_argument("--url", default="http://127.0.0.1:8080/v1/predict?model=trained")
    parser.add_argument("--api-key", default=os.getenv("AI_API_KEY"), help="defaults to AI_API_KEY")
    parser.add_argument("--raw", type=Path, default=Path("results/serving/loadgen_raw.jsonl"))
    parser.add_argument("--summary", type=Path, default=Path("results/serving/summary.json"))
    parser.add_argument("--levels", default=",".join(map(str, DEFAULT_LEVELS)))
    parser.add_argument("--run", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=TIMEOUT_SECONDS)
    parser.add_argument("--slo-ms", type=float, default=1000.0)
    parser.add_argument("--n-users", type=int, default=0, help="failover: N_f (default from summary c3 capacity)")
    parser.add_argument("--stop-cmd", default='pkill -f "uvicorn server:app .*--port 82"',
                        help="failover: shell command that stops every GPU 1 process (ports 82xx)")
    parser.add_argument("--restart-cmd", default="", help="failover: shell command run after the 90 s window")
    parser.add_argument("--stopped-upstreams", default="127.0.0.1:8201,127.0.0.1:8202,127.0.0.1:8203,127.0.0.1:8204")
    parser.add_argument("--stop-at", type=float, default=30.0)
    parser.add_argument("--failover-duration", type=float, default=90.0)
    parser.add_argument("--timeline", type=Path, default=Path("results/serving/failover_timeline.json"))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.api_key:
        print("error: provide --api-key or AI_API_KEY", file=sys.stderr)
        return 2
    if args.run < 1 or args.timeout <= 0 or args.slo_ms <= 0:
        print("error: --run, --timeout, and --slo-ms must be positive", file=sys.stderr)
        return 2
    try:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        summary = {}
        if args.summary.exists():
            try:
                summary = json.loads(args.summary.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                summary = {}
        if args.config == "failover":
            n_users = args.n_users or max(1, int((summary.get("c3") or {}).get("capacity", 0) * 0.5))
            config_result, timeline = asyncio.run(failover(args, n_users))
            args.timeline.parent.mkdir(parents=True, exist_ok=True)
            args.timeline.write_text(json.dumps(timeline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"[failover] {json.dumps(config_result)}", flush=True)
        else:
            config_result = asyncio.run(benchmark(args))
        summary["slo"] = {"p95_ms": args.slo_ms, "error_rate_pct_lt": 1.0}
        summary[args.config] = config_result
        args.summary.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 0
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
