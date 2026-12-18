#!/usr/bin/env python3
"""CoolerCheck (problem 10, track A): measure Baseline and the trained model on Validation.

Phase ``eval`` (HOMEWORK step M3), after ``train.py train``:

  AI_API_KEY=... python ai/train/eval_val.py --endpoint http://127.0.0.1:8080
    * sends the 486 Validation images of split.json through NGINX, once with
      model=baseline and once with model=trained, 4 concurrent requests, no retry
    * request_id / x_upstream are the X-Request-Id / X-Upstream headers NGINX returns
    * EVERY successful answer must carry train-config.json's conf_threshold and
      image_size (and the model that was asked for); the first one that does not
      stops the run, cancels queued requests and leaves only
      val_predictions.jsonl.partial behind
    * results/train/val_predictions.jsonl  (schema of predictions.jsonl + `truth`)
    * results/train/val_metrics.json       status_agreement / WAPE of both models,
                                           recomputed from the file on disk (for COMPARE.md)

  python ai/train/eval_val.py --local --device 0
    in-process fallback without NGINX (and the CPU smoke test): same inference
    settings as ai/serve, request_id generated locally, x_upstream = "in-process".

  When train-config.json comes from `train.py train --smoke`, the small synthetic split it
  was trained on is accepted (any number of val images); otherwise exactly 486 are required.
  Either way split.json must be the one train-config.json recorded (sha256).

The Test Set is never read: only ids listed under ``val`` of split.json are sent.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True  # keep ai/train free of __pycache__
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402  (ai/train/common.py, next to this file)


class ConfigMismatch(Exception):
    pass


def new_line(item: dict[str, Any], model_name: str) -> dict[str, Any]:
    """A val_predictions.jsonl line in PRED_KEYS order, filled in by the caller."""
    return {"tag": C.TAG, "id": item["id"], "model": model_name, "request_id": None,
            "x_upstream": None, "t_send": None, "t_recv": None, "status": 0, "raw": {},
            "answer": None, "truth": item["truth"], "error": None}


class HttpClient:
    """POST /v1/predict through NGINX (multipart `file`, `model` query, Bearer API key)."""

    def __init__(self, endpoint: str, api_key: str, timeout_s: float):
        self.url = endpoint.rstrip("/") + "/v1/predict"
        self.api_key = api_key
        self.timeout_s = timeout_s
        self._local = threading.local()

    def _session(self):
        import requests

        if not hasattr(self._local, "session"):
            self._local.session = requests.Session()
        return self._local.session

    def call(self, item: dict[str, Any], model_name: str) -> dict[str, Any]:
        import requests

        path: Path = item["path"]
        mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
        data = path.read_bytes()
        line = new_line(item, model_name)
        start = time.time()
        line["t_send"] = C.utc_now_iso(start)
        try:
            resp = self._session().post(self.url, params={"model": model_name},
                                        headers={"Authorization": f"Bearer {self.api_key}"},
                                        files={"file": (path.name, data, mime)},
                                        timeout=(10, self.timeout_s))
            end = time.time()
            line["t_recv"] = C.utc_now_iso(end)
            line["status"] = resp.status_code
            line["request_id"] = resp.headers.get("X-Request-Id")
            line["x_upstream"] = resp.headers.get("X-Upstream")
            if resp.status_code != 200:
                line["error"] = f"HTTP {resp.status_code}"
            elif end - start > self.timeout_s:
                line["error"] = f"timeout (> {self.timeout_s:.0f} s)"
            else:
                try:
                    body = resp.json()
                except ValueError:
                    line["error"] = "response is not JSON"
                else:
                    problem = C.valid_raw(body)
                    line["raw"] = body if isinstance(body, dict) else {}
                    if problem:
                        line["error"] = problem
                    else:
                        line["answer"] = C.count_answer(body["boxes"], float(body["conf_threshold"]))
        except requests.Timeout:
            line["t_recv"] = C.utc_now_iso()
            line["error"] = f"timeout (> {self.timeout_s:.0f} s)"
        except requests.RequestException as exc:
            line["t_recv"] = C.utc_now_iso()
            line["error"] = f"connection error: {type(exc).__name__}"
        return line


def run(args: argparse.Namespace) -> int:
    C.check_phase("eval", args.ignore_phase)
    results_dir: Path = args.results.expanduser().resolve()
    cfg_path = results_dir / "train-config.json"
    if not cfg_path.is_file():
        C.die(f"{cfg_path} missing; run `train.py train` first")
    cfg = C.read_json(cfg_path)
    conf_threshold, imgsz = cfg.get("conf_threshold"), cfg.get("image_size")
    if not C.is_number(conf_threshold) or not C.is_number(imgsz):
        C.die("train-config.json has no conf_threshold / image_size yet")
    out_path = results_dir / "val_predictions.jsonl"
    if out_path.exists() and not args.overwrite:
        C.die(f"{out_path} exists; pass --overwrite to replace it")
    # written while running, renamed only when both models finished without a config mismatch,
    # so an aborted run never leaves a val_predictions.jsonl that looks complete
    partial_path = out_path.with_name(out_path.name + ".partial")
    out_path.unlink(missing_ok=True)
    (results_dir / "val_metrics.json").unlink(missing_ok=True)

    # a smoke run (train.py train --smoke, small synthetic dataset) is measured on the same small
    # split; a real run still needs all 486 Validation images
    smoke = bool(cfg.get("smoke"))
    ds = C.Dataset(args.dataset)
    split_path = C.find_split_json(results_dir, args.split)
    items = C.load_val_items(ds, split_path, verify_train=False, smoke=smoke)
    data = cfg.get("data") or {}
    if data.get("split_sha256") not in (None, C.sha256_file(split_path)):
        C.die(f"{split_path} is not the split.json train-config.json was trained on (sha256 differs)")
    if data.get("val_images") not in (None, len(items)):
        C.die(f"{split_path} lists {len(items)} val images, train-config.json {data.get('val_images')}")
    if smoke:
        C.log(f"WARNING: train-config.json is a smoke run; {len(items)} val images, output is not evidence")
    lock = threading.Lock()
    out = partial_path.open("w", encoding="utf-8")
    checked = {"baseline": 0, "trained": 0}  # successful answers compared with train-config.json
    failed = {"baseline": 0, "trained": 0}

    def emit(line: dict[str, Any]) -> None:
        """Write the line, then stop if its answer used other settings than train-config.json."""
        with lock:
            out.write(json.dumps({k: line[k] for k in C.PRED_KEYS}, ensure_ascii=False) + "\n")
            out.flush()
        if line["error"] is not None:
            failed[line["model"]] += 1
            return  # no answer -> nothing to compare (counted as wrong by the metrics)
        problem = C.config_mismatch(line["raw"], conf_threshold, imgsz, line["model"])
        checked[line["model"]] += 1
        if problem:
            raise ConfigMismatch(
                f"{line['model']}: answer for {line['id']} (request_id {line['request_id']}, "
                f"upstream {line['x_upstream']}) has {problem}; restart ai/serve with "
                f"ai/train/serve.env and run eval_val.py again (partial output: {partial_path})")

    try:
        if args.local:
            weights_dir = results_dir / "weights"
            for model_name, wname in (("baseline", "baseline.pt"), ("trained", "best.pt")):
                predictor = C.LocalPredictor(weights_dir / wname, int(imgsz), args.device)
                try:
                    for item in items:
                        line = new_line(item, model_name)
                        start = time.time()
                        boxes = predictor.predict([C.decode_like_serving(item["path"])])[0]
                        line.update({
                            "request_id": uuid.uuid4().hex, "x_upstream": "in-process",
                            "t_send": C.utc_now_iso(start), "t_recv": C.utc_now_iso(), "status": 200,
                            "raw": {"boxes": boxes, "conf_threshold": conf_threshold, "imgsz": imgsz,
                                    "model": model_name},
                            "answer": C.count_answer(boxes, conf_threshold)})
                        emit(line)
                finally:
                    predictor.close()
                C.log(f"{model_name}: {len(items)} images in-process ({wname})")
        else:
            api_key = os.environ.get(args.api_key_env, "")
            if not api_key:
                C.die(f"set the API key in ${args.api_key_env}")
            client = HttpClient(args.endpoint, api_key, args.timeout)
            for model_name in ("baseline", "trained"):
                emit(client.call(items[0], model_name))  # alone first: a wrong server costs 1 request
                pool = ThreadPoolExecutor(max_workers=args.concurrency)
                futures = [pool.submit(client.call, item, model_name) for item in items[1:]]
                try:
                    for done, fut in enumerate(as_completed(futures), 2):
                        emit(fut.result())
                        if done % 50 == 0:
                            C.log(f"{model_name}: {done}/{len(items)}")
                finally:
                    # on a mismatch: drop every queued request, wait only for those in flight
                    pool.shutdown(wait=True, cancel_futures=True)
                C.log(f"{model_name}: {len(items)} requests, {failed[model_name]} errors, "
                      f"{checked[model_name]} answers checked against train-config.json")
    except ConfigMismatch as exc:
        out.close()
        C.die(f"config mismatch, stopped: {exc}")
    finally:
        out.close()
    os.replace(partial_path, out_path)

    # everything below is recomputed from the file on disk (what COMPARE.md will cite)
    lines = C.read_jsonl(out_path)
    truth_by_id = {it["id"]: it["truth"] for it in items}
    problems = C.check_val_prediction_lines(lines, truth_by_id, conf_threshold, imgsz)
    if problems:
        for p in problems[:20]:
            C.log(f"FAIL {p}")
        C.die(f"{out_path}: {len(problems)} problems (see above)")
    summary: dict[str, Any] = {"tag": C.TAG, "source": str(out_path), "conf_threshold": conf_threshold,
                               "imgsz": imgsz, "mode": "in-process" if args.local else args.endpoint,
                               "smoke": bool(cfg.get("smoke"))}
    summary.update(C.val_metrics_from_lines(lines, truth_by_id))
    C.write_json_atomic(results_dir / "val_metrics.json", summary)
    C.log(f"status_agreement on validation: trained {summary['trained']['status_agreement']} · "
          f"baseline {summary['baseline']['status_agreement']} · gap {summary['gap_points']} "
          f"({len(lines)} lines -> {out_path})")
    return 0


def build_parser(prog: str | None = None) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=prog, description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--results", type=Path, default=C.default_results_dir(),
                   help="results/train directory (default ~/hw/results/train or $HW_RESULTS_DIR/train)")
    p.add_argument("--dataset", type=Path, default=C.DATASET_DEFAULT)
    p.add_argument("--split", type=Path, default=None,
                   help="split.json (default: results dir, then ai/train/results/train/split.json)")
    p.add_argument("--endpoint", default="http://127.0.0.1:8080", help="NGINX in front of ai/serve")
    p.add_argument("--api-key-env", default="AI_API_KEY", help="environment variable holding the API key")
    p.add_argument("--concurrency", type=int, default=4)
    p.add_argument("--timeout", type=float, default=60.0, help="seconds per request (G5 uses 60)")
    p.add_argument("--local", action="store_true", help="in-process instead of NGINX")
    p.add_argument("--device", default="0", help="--local only: CUDA index or cpu")
    p.add_argument("--overwrite", action="store_true")
    p.add_argument("--ignore-phase", action="store_true")
    return p


def main(argv: list[str] | None = None, prog: str | None = None) -> int:
    return run(build_parser(prog).parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
