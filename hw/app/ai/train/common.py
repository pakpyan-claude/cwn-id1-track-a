#!/usr/bin/env python3
"""CoolerCheck (problem 10, track A) - code shared by train.py and eval_val.py.

Holds every value both scripts must agree on, so the conf threshold picked during
training and the numbers recomputed from val_predictions.jsonl use one definition:

  * constants: TAG, NONCE, SEED, hyper-parameters from DECISION.md (block B08)
  * R1-R4 + G7 status rules and the PROBLEM.md section 6 metrics
  * conf sweep / threshold / checkpoint selection rules (DECISION.md section 5)
  * dataset access: split.json + YOLO labels, Validation only, Test Set never opened
  * inference with the same settings as ai/serve/server.py
  * schema checks for val_predictions.jsonl (HOMEWORK "schema of predictions.jsonl")

``python ai/train/common.py`` runs the self-test (no GPU, no dataset needed).
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import sys
import time
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Iterable, Sequence

HERE = Path(__file__).resolve().parent

# --------------------------------------------------------------------------- constants
TAG = "hw-1a-cy85i0"
NONCE = "cy85i013nsye"
SEED = 2232005753  # int(sha256(NONCE)[:8], 16), checked in selftest() and at train start
BASE_MODEL = "yolo11s.pt"
BASELINE_EPOCH = 3  # end of epoch 3, epochs counted from 1 (trainer.epoch == 2)
MIN_EPOCHS = 10  # PROBLEM.md section 3

# answer key <- class name in the dataset (PROBLEM.md section 2: match by NAME, not id)
CLASS_KEYS = {"coca-cola": "cola", "fanta": "fanta", "sprite": "sprite"}
ANSWER_KEYS = ("cola", "fanta", "sprite")
EXPECTED_COUNTS = {"train": 1547, "val": 486}

# Inference settings shared with ai/serve/server.py (Ultralytics defaults for iou/max_det,
# FP32 because the server does not pass half=True).
MIN_BOX_CONF = 0.10
PRED_IOU = 0.7
PRED_MAX_DET = 300

# DECISION.md sections 1, 4, 6
DEFAULT_EPOCHS = 50
DEFAULT_IMGSZ = 960
DEFAULT_BATCH = 16
DEFAULT_LR0 = 0.001429
TIME_BUDGET_S = 2700.0  # 45 min target inside the 60 min `train` phase
POST_TRAIN_RESERVE_S = 135.0  # final val + strip + conf/checkpoint selection

# conf sweep (DECISION.md section 5): t = k/100, k = 10..90, smoothing +-2 steps
SWEEP_K = range(10, 91)
SMOOTH_HALF_WIDTH = 2
CKPT_MARGIN_PCT = 1.0  # last.pt must beat best.pt by >= 1.0 point to be chosen

DATASET_DEFAULT = HERE / "datasets" / "soda-bottles-4"  # same as prepare_data.py

# result file columns / keys (HOMEWORK "format of result files")
TRAIN_LOG_COLUMNS = ["tag", "ts_utc", "step", "epoch", "train_loss", "lr", "gpu_mem_mb"]
VAL_LOG_COLUMNS = ["tag", "ts_utc", "epoch", "step", "val_loss", "val_metric"]
SWEEP_COLUMNS = ["ckpt", "t", "sa", "smoothed_sa", "wape_cola", "wape_fanta", "wape_sprite",
                 "wape_total", "n_invalid"]
CONFIG_REQUIRED = ["tag", "base_model", "method", "seed", "epochs", "batch_size", "learning_rate",
                   "image_size", "gpus", "conf_threshold", "selected_checkpoint"]
CARD_REQUIRED = ["tag", "base_model", "train_seconds", "best_epoch", "files"]
PRED_KEYS = ["tag", "id", "model", "request_id", "x_upstream", "t_send", "t_recv", "status", "raw",
             "answer", "truth", "error"]
TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")
REQUEST_ID_RE = re.compile(r"^[0-9a-f]{32}$")


# --------------------------------------------------------------------------- helpers
def die(msg: str) -> "None":
    print(f"[{Path(sys.argv[0]).name}] ERROR: {msg}", file=sys.stderr, flush=True)
    raise SystemExit(2)


def log(msg: str) -> None:
    print(f"[{Path(sys.argv[0]).name}] {utc_now_iso()} {msg}", flush=True)


def utc_now_iso(ts: float | None = None) -> str:
    """UTC ISO 8601 with milliseconds, e.g. 2026-12-20T08:15:30.123Z."""
    dt = datetime.fromtimestamp(time.time() if ts is None else ts, tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def seed_from_nonce(nonce: str) -> int:
    return int(hashlib.sha256(nonce.encode()).hexdigest()[:8], 16)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json_atomic(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def read_json(path: Path) -> dict[str, Any]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        die(f"cannot read {path}: {exc}")
        raise AssertionError
    if not isinstance(obj, dict):
        die(f"{path} is not a JSON object")
    return obj


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    lines = []
    for n, text in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not text.strip():
            die(f"{path}:{n}: empty line")
        try:
            obj = json.loads(text)
        except ValueError:
            die(f"{path}:{n}: not JSON")
            raise AssertionError
        if not isinstance(obj, dict):
            die(f"{path}:{n}: not a JSON object")
        lines.append(obj)
    return lines


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def round_half_up(numerator: float | int | Decimal, denominator: float | int | Decimal,
                  places: int = 1) -> float | None:
    """numerator / denominator, rounded half-up (PROBLEM.md section 6 rounding)."""
    if not denominator:
        return None
    value = Decimal(str(numerator)) / Decimal(str(denominator))
    return float(value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def default_results_dir() -> Path:
    env = os.environ.get("HW_RESULTS_DIR")
    if env:
        return Path(env).expanduser() / "train"
    return Path("~/hw/results/train").expanduser()


def check_phase(expected: str, ignore: bool) -> None:
    """Refuse to write evidence files outside the matching recorder phase (~/hw/PHASE)."""
    phase_file = Path(os.environ.get("HW_PHASE_FILE", "~/hw/PHASE")).expanduser()
    if not phase_file.is_file():
        log(f"WARNING: {phase_file} not found; make sure `echo {expected} > ~/hw/PHASE` was done")
        return
    current = phase_file.read_text(encoding="utf-8").strip()
    if current != expected and not ignore:
        die(f"~/hw/PHASE is {current!r}, expected {expected!r} "
            f"(run `echo {expected} > ~/hw/PHASE` first, or pass --ignore-phase)")


# --------------------------------------------------------------------------- rules / metrics
def status_of(cola: int, fanta: int, sprite: int) -> str:
    """R1-R4 with G7 priority INVALID > ALERT > WARN > OK (PROBLEM.md section 5)."""
    total = cola + fanta + sprite
    lowest = min(cola, fanta, sprite)
    if total == 0 or total > 45:  # R4
        return "INVALID"
    if total < 10 or lowest == 0:  # R1 / R2
        return "ALERT"
    if total <= 19 or lowest <= 2:  # R1 / R3
        return "WARN"
    return "OK"


def status_of_answer(answer: dict[str, int] | None) -> str | None:
    if answer is None:
        return None
    return status_of(*(int(answer[k]) for k in ANSWER_KEYS))


def count_answer(boxes: Iterable[dict[str, Any]], conf_threshold: float) -> dict[str, int]:
    """answer = number of boxes per class with conf >= conf_threshold (PROBLEM.md section 4)."""
    counts = {k: 0 for k in ANSWER_KEYS}
    for box in boxes:
        key = CLASS_KEYS.get(box["cls"])
        if key is not None and box["conf"] >= conf_threshold:
            counts[key] += 1
    return counts


def compute_metrics(answers: Sequence[dict[str, int] | None],
                    truths: Sequence[dict[str, int]]) -> dict[str, Any]:
    """status_agreement and WAPE exactly as PROBLEM.md section 6 (null answer = wrong, counts 0)."""
    if len(answers) != len(truths):
        raise ValueError("answers and truths differ in length")
    m = len(truths)
    matches = 0
    abs_err = {k: 0 for k in ANSWER_KEYS}
    tot_truth = {k: 0 for k in ANSWER_KEYS}
    abs_total = 0
    truth_total = 0
    n_invalid = 0
    for answer, truth in zip(answers, truths):
        used = answer if answer is not None else {k: 0 for k in ANSWER_KEYS}
        predicted_status = status_of_answer(answer)
        if predicted_status == "INVALID":
            n_invalid += 1
        if answer is not None and predicted_status == status_of_answer(truth):
            matches += 1
        for k in ANSWER_KEYS:
            abs_err[k] += abs(int(used[k]) - int(truth[k]))
            tot_truth[k] += int(truth[k])
        t_pred = sum(int(used[k]) for k in ANSWER_KEYS)
        t_true = sum(int(truth[k]) for k in ANSWER_KEYS)
        abs_total += abs(t_pred - t_true)
        truth_total += t_true
    return {
        "n": m,
        "matches": matches,
        "sa_exact": (matches * 100.0 / m) if m else 0.0,
        "status_agreement": round_half_up(matches * 100, m),
        "wape_cola": round_half_up(abs_err["cola"] * 100, tot_truth["cola"]),
        "wape_fanta": round_half_up(abs_err["fanta"] * 100, tot_truth["fanta"]),
        "wape_sprite": round_half_up(abs_err["sprite"] * 100, tot_truth["sprite"]),
        "wape_total": round_half_up(abs_total * 100, truth_total),
        "wape_total_exact": (abs_total * 100.0 / truth_total) if truth_total else None,
        "n_invalid": n_invalid,
    }


def metric_summary(m: dict[str, Any]) -> dict[str, Any]:
    return {k: m[k] for k in ("n", "matches", "status_agreement", "wape_cola", "wape_fanta",
                              "wape_sprite", "wape_total", "n_invalid")}


def sweep_thresholds(preds: Sequence[list[dict[str, Any]]],
                     truths: Sequence[dict[str, int]]) -> list[dict[str, Any]]:
    """SA / WAPE for every t in 0.10..0.90 plus the +-0.02 smoothed SA (DECISION.md 5.2-5.3)."""
    rows = []
    for k in SWEEP_K:
        t = round(k / 100, 2)
        answers = [count_answer(boxes, t) for boxes in preds]
        rows.append({"k": k, "t": t, **compute_metrics(answers, truths)})
    by_k = {row["k"]: row for row in rows}
    for row in rows:
        window = [by_k[j]["sa_exact"] for j in range(row["k"] - SMOOTH_HALF_WIDTH,
                                                     row["k"] + SMOOTH_HALF_WIDTH + 1) if j in by_k]
        row["smoothed_sa"] = sum(window) / len(window)
    return rows


def pick_threshold(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """argmax smoothed SA; ties -> lower wape_total; still tied -> lower t."""
    def key(row: dict[str, Any]) -> tuple[float, float, int]:
        wape = row["wape_total_exact"]
        return (round(row["smoothed_sa"], 9), -(wape if wape is not None else math.inf), -row["k"])
    return max(rows, key=key)


def pick_checkpoint(best_row: dict[str, Any], last_row: dict[str, Any]) -> str:
    """last.pt only if it beats best.pt by >= 1.0 SA point (DECISION.md 5.4)."""
    if last_row["sa_exact"] - best_row["sa_exact"] >= CKPT_MARGIN_PCT - 1e-9:
        return "last.pt"
    return "best.pt"


def stratified_sa(preds: Sequence[list[dict[str, Any]]], truths: Sequence[dict[str, int]],
                  t: float) -> dict[str, Any]:
    """SA at t split by truth T < 20 and T >= 20 (report only, DECISION.md 5.6)."""
    out = {}
    for name, keep in (("truth_T_lt_20", lambda tr: sum(tr.values()) < 20),
                       ("truth_T_ge_20", lambda tr: sum(tr.values()) >= 20)):
        idx = [i for i, tr in enumerate(truths) if keep(tr)]
        m = compute_metrics([count_answer(preds[i], t) for i in idx], [truths[i] for i in idx])
        out[name] = {"n": m["n"], "status_agreement": m["status_agreement"]}
    return out


# --------------------------------------------------------------------------- dataset
def image_files(directory: Path) -> list[Path]:
    return sorted((p for p in directory.rglob("*")
                   if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}),
                  key=lambda p: p.as_posix())


def find_split_dir(root: Path, name: str) -> Path:
    candidates = [p for p in root.rglob(name) if p.is_dir() and p.name == name
                  and ((p / "images").is_dir() or image_files(p))]
    if len(candidates) != 1:
        die(f"expected exactly one {name!r} directory under {root}, found {len(candidates)}")
    return candidates[0]


def images_root(split_dir: Path) -> Path:
    return split_dir / "images" if (split_dir / "images").is_dir() else split_dir


def label_for(image: Path, split_dir: Path) -> Path:
    root = split_dir / "images"
    if root.is_dir() and root in image.parents:
        label = split_dir / "labels" / image.relative_to(root).with_suffix(".txt")
        if label.is_file():
            return label
    label = image.with_suffix(".txt")
    if label.is_file():
        return label
    die(f"missing YOLO label for {image}")
    raise AssertionError  # unreachable


def load_class_names(yaml_path: Path) -> dict[int, str]:
    import yaml  # PyYAML ships with ultralytics

    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
    names = data.get("names")
    if isinstance(names, list):
        mapping = {i: str(n) for i, n in enumerate(names)}
    elif isinstance(names, dict):
        mapping = {int(i): str(n) for i, n in names.items()}
    else:
        die(f"{yaml_path}: no `names` list")
        raise AssertionError
    missing = set(CLASS_KEYS) - set(mapping.values())
    if missing:
        die(f"{yaml_path}: class names {sorted(missing)} not found in {mapping}")
    return mapping


def truth_counts(label_path: Path, names: dict[int, str]) -> dict[str, int]:
    counts = {k: 0 for k in ANSWER_KEYS}
    for line_no, line in enumerate(label_path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            class_id = int(line.split()[0])
        except (ValueError, IndexError):
            die(f"invalid label line {label_path}:{line_no}")
            raise AssertionError
        if class_id not in names:
            die(f"unknown class id {class_id} in {label_path}:{line_no}")
        key = CLASS_KEYS.get(names[class_id])
        if key is not None:
            counts[key] += 1
    return counts


class Dataset:
    """soda-bottles v4 as downloaded by prepare_data.py (train + valid only)."""

    def __init__(self, root: Path):
        self.root = root.expanduser().resolve()
        if not self.root.is_dir():
            die(f"dataset not found at {self.root}; run ai/train/prepare_data.py in phase setup")
        self.yaml_path = self.root / "data.yaml"
        if not self.yaml_path.is_file():
            die(f"{self.yaml_path} missing (original Roboflow data.yaml)")
        self.names = load_class_names(self.yaml_path)
        self.train_dir = find_split_dir(self.root, "train")
        self.val_dir = find_split_dir(self.root, "valid")
        for d in (self.train_dir, self.val_dir):
            if "test" in d.relative_to(self.root).parts:
                die(f"split directory {d} lies inside a test folder")

    def write_trainval_yaml(self, path: Path) -> Path:
        """data.yaml for training WITHOUT the `test:` key (DECISION.md section 5)."""
        import yaml

        doc = {
            "path": self.root.as_posix(),
            "train": images_root(self.train_dir).relative_to(self.root).as_posix(),
            "val": images_root(self.val_dir).relative_to(self.root).as_posix(),
            "names": dict(sorted(self.names.items())),
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# generated by ai/train/train.py - Training + Validation only, no test\n"
                        + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True), encoding="utf-8")
        return path

    def assert_no_test_overlap(self) -> None:
        """File names of test/ (listed, never opened) must not appear in train/valid."""
        test_dirs = [p for p in self.root.rglob("test") if p.is_dir() and p.name == "test"]
        if not test_dirs:
            return
        test_names = {p.name for d in test_dirs for p in image_files(d)}
        used = {p.name for p in image_files(images_root(self.train_dir))}
        used |= {p.name for p in image_files(images_root(self.val_dir))}
        overlap = test_names & used
        if overlap:
            die(f"{len(overlap)} test image names also appear in train/valid, e.g. {sorted(overlap)[:3]}")


def find_split_json(results_dir: Path, explicit: Path | None) -> Path:
    """results/train/split.json, else the copy prepare_data.py writes under ai/train/results/train."""
    candidates = [explicit] if explicit else [results_dir / "split.json",
                                              HERE / "results" / "train" / "split.json"]
    for c in candidates:
        if c and c.is_file():
            return c
    die(f"split.json not found (looked in {[str(c) for c in candidates]}); run prepare_data.py first")
    raise AssertionError


def split_counts(split: dict[str, Any]) -> dict[str, int]:
    """Number of images per part of split.json, keyed like EXPECTED_COUNTS."""
    return {part: len(split.get(part) or []) for part in EXPECTED_COUNTS}


def load_val_items(ds: Dataset, split_path: Path, verify_train: bool,
                   smoke: bool = False) -> list[dict[str, Any]]:
    """Validation items from split.json with sha256 check and ground-truth counts.

    A real run needs exactly 1,547 train / 486 val images. ``smoke=True`` (CPU smoke test on
    a small synthetic dataset) accepts any non-empty split instead. In both cases split.json
    must list every image of the train / valid directories and nothing else, because
    Ultralytics trains on the directory, while the selection reads split.json.
    """
    split = read_json(split_path)
    counts = split_counts(split)
    if smoke:
        empty = [part for part, n in counts.items() if n < 1]
        if empty:
            die(f"{split_path}: {empty} empty; a smoke dataset needs at least 1 train and 1 val image")
        if counts != EXPECTED_COUNTS:
            log(f"smoke dataset: {split_path} has train {counts['train']} / val {counts['val']} "
                f"(a real run needs {EXPECTED_COUNTS['train']} / {EXPECTED_COUNTS['val']})")
    else:
        for part, expected in EXPECTED_COUNTS.items():
            if counts[part] != expected:
                die(f"{split_path}: `{part}` has {counts[part]} items, expected {expected} "
                    "(a smaller test dataset is accepted only with --smoke)")
    val_root = images_root(ds.val_dir)
    train_root = images_root(ds.train_dir)

    def same_as_directory(listed: set[Path], root: Path, part: str) -> None:
        on_disk = {p.resolve() for p in image_files(root)}
        if listed != on_disk:
            die(f"split.json `{part}` lists {len(listed)} images but {root} holds {len(on_disk)} "
                f"({len(on_disk - listed)} not listed, {len(listed - on_disk)} not in the directory)")

    def resolve(entry: dict[str, str], must_be_under: Path) -> Path:
        path = (ds.root / entry["id"]).resolve()
        if must_be_under not in path.parents:
            die(f"split.json id {entry['id']!r} is not under {must_be_under}")
        if not path.is_file():
            die(f"split.json id {entry['id']!r} not found at {path}")
        if sha256_file(path) != entry["sha256"]:
            die(f"sha256 mismatch for {entry['id']!r} (dataset differs from split.json)")
        return path

    if verify_train:
        train_paths = {resolve(e, train_root) for e in split["train"]}
        if len(train_paths) != counts["train"]:
            die("split.json `train` contains duplicates")
        same_as_directory(train_paths, train_root, "train")
    items = []
    for entry in split["val"]:
        path = resolve(entry, val_root)
        items.append({"id": entry["id"], "path": path,
                      "truth": truth_counts(label_for(path, ds.val_dir), ds.names)})
    if len({it["path"] for it in items}) != len(items):
        die("split.json `val` contains duplicate ids")
    same_as_directory({it["path"] for it in items}, val_root, "val")
    return items


# --------------------------------------------------------------------------- inference
def decode_like_serving(path: Path):
    """Decode like ai/serve/server.py (PIL -> RGB), then hand Ultralytics BGR.

    Ultralytics treats numpy input as BGR (what cv2.imread returns, and what the
    training dataloader feeds), so the RGB array must be flipped to BGR.
    """
    import numpy as np
    from PIL import Image

    with Image.open(io.BytesIO(path.read_bytes())) as image:
        rgb = np.asarray(image.convert("RGB"))
    return np.ascontiguousarray(rgb[..., ::-1])


def boxes_from_result(result) -> list[dict[str, Any]]:
    """raw.boxes: every box with conf >= 0.10, conf 4 dp, xyxy in original pixels."""
    out: list[dict[str, Any]] = []
    if result.boxes is None or len(result.boxes) == 0:
        return out
    confs = result.boxes.conf.float().cpu().tolist()
    classes = result.boxes.cls.int().cpu().tolist()
    coords = result.boxes.xyxy.float().cpu().tolist()
    for conf, cls_id, xyxy in zip(confs, classes, coords):
        if conf < MIN_BOX_CONF:  # same order as ai/serve: filter the raw value, then round
            continue
        name = result.names.get(int(cls_id), str(cls_id))
        if name not in CLASS_KEYS:
            continue
        out.append({"cls": name, "conf": round(float(conf), 4),
                    "xyxy": [int(round(float(v))) for v in xyxy]})
    return out


class LocalPredictor:
    """In-process prediction with the same settings as the FastAPI server."""

    def __init__(self, weights: Path, imgsz: int, device: str):
        from ultralytics import YOLO

        self.model = YOLO(str(weights))
        self.imgsz = imgsz
        self.device = device

    def predict(self, images: list) -> list[list[dict[str, Any]]]:
        results = self.model.predict(source=images, imgsz=self.imgsz, conf=MIN_BOX_CONF,
                                     iou=PRED_IOU, max_det=PRED_MAX_DET, device=self.device,
                                     verbose=False, stream=False)  # no `half`: FP32, as ai/serve
        boxes = [boxes_from_result(r) for r in results]
        if len(boxes) != len(images):
            raise RuntimeError("Ultralytics returned a different number of results")
        return boxes

    def close(self) -> None:
        del self.model
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except ImportError:
            pass


def predict_paths(weights: Path, paths: Sequence[Path], imgsz: int, device: str,
                  batch: int = 16) -> list[list[dict[str, Any]]]:
    predictor = LocalPredictor(weights, imgsz, device)
    out: list[list[dict[str, Any]]] = []
    try:
        for i in range(0, len(paths), batch):
            out.extend(predictor.predict([decode_like_serving(p) for p in paths[i:i + batch]]))
    finally:
        predictor.close()
    return out


def checkpoint_history(path: Path) -> dict[str, Any]:
    """`epoch` index and the epochs listed in `train_results` (results.csv rows up to that save).

    Ultralytics writes results.csv before save_model(), and strip_optimizer() keeps
    `train_results` (it only resets `epoch` to -1), so the epoch a released weight file
    was saved at can still be proven from the file itself.
    """
    import torch

    ckpt = torch.load(str(path), map_location="cpu", weights_only=False)
    results = ckpt.get("train_results") or {}
    epochs = [int(float(e)) for e in results.get("epoch", [])]
    return {"epoch_index": ckpt.get("epoch"), "result_epochs": epochs,
            "last_epoch": epochs[-1] if epochs else None}


# --------------------------------------------------------------------------- val_predictions schema
def valid_raw(body: Any) -> str | None:
    """Return an error message if a server body does not follow the track A raw schema."""
    if not isinstance(body, dict):
        return "response is not a JSON object"
    if not isinstance(body.get("boxes"), list):
        return "raw.boxes missing"
    thr = body.get("conf_threshold")
    if not is_number(thr) or not 0.10 <= thr <= 0.90:
        return "raw.conf_threshold missing or outside 0.10-0.90"
    if not is_number(body.get("imgsz")):
        return "raw.imgsz missing"
    for box in body["boxes"]:
        if not isinstance(box, dict) or box.get("cls") not in CLASS_KEYS:
            return "raw.boxes has an unknown class"
        conf = box.get("conf")
        if not is_number(conf) or not 0.0 <= conf <= 1.0:
            return "raw.boxes conf outside 0-1"
        xyxy = box.get("xyxy")
        if not (isinstance(xyxy, list) and len(xyxy) == 4 and all(is_number(v) for v in xyxy)):
            return "raw.boxes xyxy is not 4 numbers"
    return None


def config_mismatch(raw: dict[str, Any], conf_threshold: float, imgsz: int, model_name: str) -> str | None:
    """Why a successful answer does not match train-config.json (None when it does).

    Checked for EVERY answer, not only the first: a server restarted half-way with other
    settings, or one upstream of two started from another serve.env, must stop the run.
    """
    problems = []
    thr = raw.get("conf_threshold")
    if not is_number(thr) or abs(float(thr) - float(conf_threshold)) > 1e-9:
        problems.append(f"conf_threshold={thr!r} (train-config.json {conf_threshold})")
    size = raw.get("imgsz")
    if not is_number(size) or float(size) != float(imgsz):
        problems.append(f"imgsz={size!r} (train-config.json {imgsz})")
    if raw.get("model", model_name) != model_name:
        problems.append(f"model={raw.get('model')!r} (requested {model_name!r})")
    return "; ".join(problems) or None


def check_val_prediction_lines(lines: Sequence[dict[str, Any]], truth_by_id: dict[str, dict[str, int]],
                               conf_threshold: float, imgsz: int) -> list[str]:
    """Schema (HOMEWORK predictions.jsonl, track A) + coverage + config, line by line."""
    problems: list[str] = []
    for model_name in ("baseline", "trained"):
        ids = [ln.get("id") for ln in lines if ln.get("model") == model_name]
        missing = set(truth_by_id) - set(ids)
        extra = set(ids) - set(truth_by_id)
        dup = len(ids) - len(set(ids))
        if missing or extra or dup:
            problems.append(f"{model_name}: {len(ids)} lines, {len(missing)} ids missing, "
                            f"{len(extra)} unknown ids, {dup} duplicates (need {len(truth_by_id)} x 1)")
    for n, ln in enumerate(lines, 1):
        where = f"line {n} ({ln.get('model')} {ln.get('id')})"
        if list(ln) != PRED_KEYS:
            problems.append(f"{where}: keys {list(ln)} != {PRED_KEYS}")
            continue
        if ln["tag"] != TAG:
            problems.append(f"{where}: tag {ln['tag']!r}")
        if ln["model"] not in ("baseline", "trained"):
            problems.append(f"{where}: model {ln['model']!r}")
        for key in ("t_send", "t_recv"):
            if not (isinstance(ln[key], str) and TS_RE.match(ln[key])):
                problems.append(f"{where}: {key} {ln[key]!r} is not UTC ISO 8601 with ms")
        if not isinstance(ln["status"], int) or isinstance(ln["status"], bool):
            problems.append(f"{where}: status {ln['status']!r} is not an integer")
        if ln["id"] in truth_by_id and ln["truth"] != truth_by_id[ln["id"]]:
            problems.append(f"{where}: truth {ln['truth']} != labels {truth_by_id[ln['id']]}")
        if not isinstance(ln["raw"], dict):
            problems.append(f"{where}: raw is not an object")
            continue
        if ln["error"] is None:
            if ln["status"] != 200:
                problems.append(f"{where}: error is null but status {ln['status']}")
            if not (isinstance(ln["request_id"], str) and REQUEST_ID_RE.match(ln["request_id"])):
                problems.append(f"{where}: request_id {ln['request_id']!r} is not 32 hex")
            if not isinstance(ln["x_upstream"], str) or not ln["x_upstream"]:
                problems.append(f"{where}: x_upstream missing")
            bad = valid_raw(ln["raw"]) or config_mismatch(ln["raw"], conf_threshold, imgsz, ln["model"])
            if bad:
                problems.append(f"{where}: {bad}")
                continue
            boxes = ln["raw"]["boxes"]
            if any(b["conf"] < MIN_BOX_CONF or round(float(b["conf"]), 4) != b["conf"] for b in boxes):
                problems.append(f"{where}: raw.boxes needs conf >= 0.10 with 4 decimals")
            if ln["answer"] != count_answer(boxes, float(ln["raw"]["conf_threshold"])):
                problems.append(f"{where}: answer {ln['answer']} is not the count of boxes with "
                                f"conf >= {ln['raw']['conf_threshold']}")
        else:
            if not isinstance(ln["error"], str) or not ln["error"]:
                problems.append(f"{where}: error must be a non-empty string or null")
            if ln["answer"] is not None:
                problems.append(f"{where}: answer must be null when error is set")
    return problems


def val_metrics_from_lines(lines: Sequence[dict[str, Any]],
                           truth_by_id: dict[str, dict[str, int]]) -> dict[str, Any]:
    """Validation metrics of both models, recomputed from val_predictions.jsonl lines."""
    out: dict[str, Any] = {}
    for model_name in ("baseline", "trained"):
        rows = [ln for ln in lines if ln["model"] == model_name]
        m = compute_metrics([r["answer"] for r in rows], [truth_by_id[r["id"]] for r in rows])
        out[model_name] = {**metric_summary(m), "errors": sum(1 for r in rows if r["error"])}
    out["gap_points"] = float(Decimal(str(out["trained"]["status_agreement"]))
                              - Decimal(str(out["baseline"]["status_agreement"])))
    return out


# --------------------------------------------------------------------------- selftest
def selftest() -> int:
    ts_ok = "2026-12-20T08:15:30.123Z"

    def parse(name: str) -> tuple[int, int, int]:
        a, f, s = name.split("_")
        return int(a[1:]), int(f[1:]), int(s[1:])

    vectors = {  # PROBLEM.md section 5 boundary table + section 9 test cases
        "a3_f3_s3": "ALERT", "a4_f3_s3": "WARN", "a5_f3_s3": "WARN", "a7_f6_s6": "WARN",
        "a8_f6_s6": "OK", "a9_f6_s6": "OK", "a12_f12_s0": "ALERT", "a12_f12_s1": "WARN",
        "a12_f12_s2": "WARN", "a12_f12_s3": "OK", "a12_f12_s4": "OK", "a0_f0_s0": "INVALID",
        "a1_f0_s0": "ALERT", "a1_f1_s0": "ALERT", "a20_f18_s6": "OK", "a20_f19_s6": "OK",
        "a20_f20_s6": "INVALID", "a30_f15_s1": "INVALID", "a8_f8_s8": "OK",
    }
    for name, expected in vectors.items():
        got = status_of(*parse(name))
        assert got == expected, f"{name}: {got} != {expected}"

    # PROBLEM.md section 6 hand example
    truths = [dict(zip(ANSWER_KEYS, v)) for v in ((8, 6, 6), (12, 12, 0), (3, 3, 3), (10, 9, 8))]
    answers = [dict(zip(ANSWER_KEYS, v)) for v in ((8, 6, 5), (12, 11, 0), (3, 3, 4), (10, 9, 8))]
    m = compute_metrics(answers, truths)
    assert (m["status_agreement"], m["wape_sprite"], m["wape_total"]) == (50.0, 11.8, 3.8), m
    m_null = compute_metrics([None] + answers[1:], truths)  # null answer: wrong status, counts 0
    assert m_null["matches"] == 2 and m_null["wape_total"] == 27.5, m_null

    # answer counts conf >= threshold, inclusive at the threshold, class matched by name
    boxes = [{"cls": "coca-cola", "conf": 0.25, "xyxy": [0, 0, 1, 1]},
             {"cls": "coca-cola", "conf": 0.2499, "xyxy": [0, 0, 1, 1]},
             {"cls": "sprite", "conf": 0.9, "xyxy": [0, 0, 1, 1]},
             {"cls": "fanta", "conf": round(0.10004, 4), "xyxy": [0, 0, 1, 1]}]
    assert count_answer(boxes, 0.25) == {"cola": 1, "fanta": 0, "sprite": 1}
    assert count_answer(boxes, 0.10) == {"cola": 2, "fanta": 1, "sprite": 1}
    assert all(count_answer([{"cls": "fanta", "conf": round(k / 100, 4), "xyxy": [0] * 4}],
                            round(k / 100, 2))["fanta"] == 1 for k in SWEEP_K)

    # threshold selection: plateau beats a lone spike; ties -> lower wape, then lower t
    spike = [{"k": k, "t": k / 100, "sa_exact": 80.0, "wape_total_exact": 10.0} for k in SWEEP_K]
    for r in spike:
        if r["k"] == 20:
            r["sa_exact"] = 90.0
        if 50 <= r["k"] <= 60:
            r["sa_exact"] = 85.0
    by_k = {r["k"]: r for r in spike}
    for r in spike:
        w = [by_k[j]["sa_exact"] for j in range(r["k"] - 2, r["k"] + 3) if j in by_k]
        r["smoothed_sa"] = sum(w) / len(w)
    assert 52 <= pick_threshold(spike)["k"] <= 58
    flat = [{"k": k, "t": k / 100, "sa_exact": 80.0, "smoothed_sa": 80.0,
             "wape_total_exact": 5.0 if k in (40, 70) else 9.0} for k in SWEEP_K]
    assert pick_threshold(flat)["k"] == 40
    assert pick_checkpoint({"sa_exact": 80.0}, {"sa_exact": 80.9}) == "best.pt"
    assert pick_checkpoint({"sa_exact": 80.0}, {"sa_exact": 81.0}) == "last.pt"

    # sweep end-to-end on a tiny synthetic set
    preds = [[{"cls": "coca-cola", "conf": 0.5, "xyxy": [0] * 4}] * 8 + [{"cls": "fanta", "conf": 0.3,
              "xyxy": [0] * 4}] * 6 + [{"cls": "sprite", "conf": 0.95, "xyxy": [0] * 4}] * 6]
    rows = sweep_thresholds(preds, [{"cola": 8, "fanta": 6, "sprite": 6}])
    assert rows[0]["t"] == 0.10 and rows[-1]["t"] == 0.90 and len(rows) == 81
    assert rows[20]["sa_exact"] == 100.0 and rows[21]["sa_exact"] == 0.0  # t=0.30 vs 0.31

    # every answer is compared with train-config.json, not only the first one
    ok_raw = {"boxes": [], "conf_threshold": 0.33, "imgsz": 960, "model": "trained"}
    assert config_mismatch(ok_raw, 0.33, 960, "trained") is None
    assert config_mismatch({**ok_raw, "conf_threshold": 0.25}, 0.33, 960, "trained")
    assert config_mismatch({**ok_raw, "imgsz": 640}, 0.33, 960, "trained")
    assert config_mismatch({k: v for k, v in ok_raw.items() if k != "imgsz"}, 0.33, 960, "trained")
    assert config_mismatch(ok_raw, 0.33, 960, "baseline")
    assert valid_raw({k: v for k, v in ok_raw.items() if k != "imgsz"})
    good = {"tag": TAG, "id": "v/1.jpg", "model": "trained", "request_id": "a" * 32,
            "x_upstream": "127.0.0.1:8201", "t_send": ts_ok, "t_recv": ts_ok, "status": 200,
            "raw": {**ok_raw, "boxes": [{"cls": "sprite", "conf": 0.5, "xyxy": [1, 2, 3, 4]}]},
            "answer": {"cola": 0, "fanta": 0, "sprite": 1}, "truth": {"cola": 0, "fanta": 0, "sprite": 1},
            "error": None}
    failed = {**good, "model": "baseline", "status": 502, "raw": {}, "answer": None, "error": "HTTP 502",
              "x_upstream": None, "request_id": None}
    truth_by_id = {"v/1.jpg": good["truth"]}
    assert check_val_prediction_lines([good, failed], truth_by_id, 0.33, 960) == []
    assert check_val_prediction_lines([good, {**failed, "model": "trained"}], truth_by_id, 0.33, 960)
    assert check_val_prediction_lines([{**good, "raw": {**good["raw"], "imgsz": 640}}, failed],
                                      truth_by_id, 0.33, 960)
    assert check_val_prediction_lines([{**good, "answer": {"cola": 0, "fanta": 0, "sprite": 0}}, failed],
                                      truth_by_id, 0.33, 960)
    vm = val_metrics_from_lines([good, failed], truth_by_id)
    assert vm["trained"]["status_agreement"] == 100.0 and vm["baseline"]["status_agreement"] == 0.0
    assert vm["gap_points"] == 100.0 and vm["baseline"]["errors"] == 1

    assert seed_from_nonce(NONCE) == SEED == 2232005753
    ts = utc_now_iso(1797754530.1234)
    assert ts == "2026-12-20T08:15:30.123Z" and TS_RE.match(ts), ts
    print("selftest OK: R1-R4/G7 vectors, metric example 50.0/11.8/3.8, threshold edge, "
          "selection rules, per-answer config check, val_predictions schema, SEED", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(selftest())
