#!/usr/bin/env python3
"""CoolerCheck (problem 10, track A): run the hidden eval set through NGINX (HOMEWORK step C2).

Phase ``eval``, on the rented machine, after ``eval_val.py``:

  AI_API_KEY=... python ai/train/eval_hidden.py --hidden ~/hidden_eval
    * reads hidden_eval/manifest.csv (id, sha256), checks every file's sha256 first
    * sends the 200 images in ORDER (sha256(f"{NONCE}:{id}")), 1 request per image,
      4 at a time, to http://127.0.0.1:8080/v1/predict (NGINX of config 3), no retry
    * round 1 model=baseline -> results/quality/baseline_predictions.jsonl
      round 2 model=trained  -> results/quality/predictions.jsonl
    * failed requests (HTTP != 200, > 60 s, unparsable answer) keep their line with
      answer = null and error set: counted as wrong, never dropped or resent
    * every successful answer must carry train-config.json's conf_threshold and imgsz
    * copies manifest.csv to results/quality/manifest.csv (the only hidden_eval file to commit)

The hidden set has no labels here: lines follow the predictions.jsonl schema without ``truth``.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
from eval_val import HttpClient  # noqa: E402

KEYS = [k for k in C.PRED_KEYS if k != "truth"]


def load_manifest(hidden: Path) -> list[dict[str, Any]]:
    manifest = hidden / "manifest.csv"
    if not manifest.is_file():
        C.die(f"{manifest} not found")
    with manifest.open(newline="", encoding="utf-8") as fh:
        rows = [{"id": r["id"].strip(), "sha256": r["sha256"].strip().lower()} for r in csv.DictReader(fh)]
    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)):
        C.die("manifest.csv has duplicate ids")
    items = []
    for r in rows:
        path = hidden / r["id"]
        if not path.is_file():
            matches = [p for p in hidden.glob(f"{r['id']}.*") if p.is_file()]
            if len(matches) != 1:
                C.die(f"expected one file for id {r['id']!r} in {hidden}")
            path = matches[0]
        if hashlib.sha256(path.read_bytes()).hexdigest() != r["sha256"]:
            C.die(f"sha256 of {path.name} differs from manifest.csv")
        items.append({"id": r["id"], "path": path, "truth": None})
    return items


def order(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(items, key=lambda it: hashlib.sha256(f"{C.NONCE}:{it['id']}".encode()).hexdigest())


def run_round(client: HttpClient, items: list[dict[str, Any]], model: str, out_path: Path,
              conf_threshold: float, imgsz: float, concurrency: int) -> tuple[int, int]:
    partial = out_path.with_name(out_path.name + ".partial")
    lock = threading.Lock()
    errors = mismatches = 0
    lines: dict[str, dict[str, Any]] = {}

    def one(item: dict[str, Any]) -> None:
        nonlocal errors, mismatches
        line = client.call(item, model)
        if line["error"] is None:
            problem = C.config_mismatch(line["raw"], conf_threshold, imgsz, model)
            if problem:
                mismatches += 1
                C.log(f"WARNING {model} {item['id']}: {problem}")
        with lock:
            if line["error"] is not None:
                errors += 1
            lines[item["id"]] = line
            out.write(json.dumps({k: line[k] for k in KEYS}, ensure_ascii=False) + "\n")
            out.flush()
            if len(lines) % 50 == 0:
                C.log(f"{model}: {len(lines)}/{len(items)}")

    with partial.open("w", encoding="utf-8") as out:
        one(items[0])  # alone first: a wrong server costs one request
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            list(pool.map(one, items[1:]))
    if len(lines) != len(items):
        C.die(f"{model}: {len(lines)} lines for {len(items)} ids")
    os.replace(partial, out_path)
    return errors, mismatches


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--hidden", type=Path, default=Path("~/hidden_eval"), help="unzipped hidden_eval/ folder")
    p.add_argument("--results", type=Path, default=None, help="results root (default ~/hw/results)")
    p.add_argument("--endpoint", default="http://127.0.0.1:8080")
    p.add_argument("--api-key-env", default="AI_API_KEY")
    p.add_argument("--concurrency", type=int, default=4)
    p.add_argument("--timeout", type=float, default=60.0)
    p.add_argument("--overwrite", action="store_true")
    p.add_argument("--ignore-phase", action="store_true")
    args = p.parse_args()

    C.check_phase("eval", args.ignore_phase)
    train_dir = C.default_results_dir() if args.results is None else args.results.expanduser() / "train"
    quality = train_dir.parent / "quality"
    cfg = C.read_json(train_dir / "train-config.json")
    conf_threshold, imgsz = cfg.get("conf_threshold"), cfg.get("image_size")
    if not C.is_number(conf_threshold) or not C.is_number(imgsz):
        C.die("train-config.json has no conf_threshold / image_size")
    api_key = os.environ.get(args.api_key_env, "")
    if not api_key:
        C.die(f"set the API key in ${args.api_key_env}")
    hidden = args.hidden.expanduser().resolve()
    items = order(load_manifest(hidden))
    C.log(f"{len(items)} hidden images, sha256 ok, ORDER starts {items[0]['id']}")

    quality.mkdir(parents=True, exist_ok=True)
    outs = {"baseline": quality / "baseline_predictions.jsonl", "trained": quality / "predictions.jsonl"}
    for path in outs.values():
        if path.exists() and not args.overwrite:
            C.die(f"{path} exists; pass --overwrite to replace it")
    shutil.copyfile(hidden / "manifest.csv", quality / "manifest.csv")

    client = HttpClient(args.endpoint, api_key, args.timeout)
    for model in ("baseline", "trained"):
        errors, mismatches = run_round(client, items, model, outs[model], conf_threshold, imgsz,
                                       args.concurrency)
        C.log(f"{model}: {len(items)} requests, {errors} errors, {mismatches} config mismatches -> {outs[model]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
