#!/usr/bin/env python3
"""CoolerCheck (problem 10, track A): fine-tune yolo11s.pt and pick conf_threshold on Validation.

Hyper-parameters, the Baseline rule and the conf_threshold / checkpoint selection follow
``DECISION.md`` (block B08); the shared values live in ``common.py``.

Sub-commands (on the rented machine, inside the matching ``~/hw/PHASE``):

  phase ``train``
    python ai/train/train.py train
      * yolo11s.pt, SEED 2232005753, epochs 50, imgsz 960, batch 16, AdamW lr0 0.001429, 1 GPU
      * results/train/train-log.csv  one row per optimizer step (nbs 64 -> 4 iterations per step)
      * results/train/val-log.csv    one row per epoch (val_loss, val_metric = mAP50)
      * baseline.pt = checkpoint at the end of epoch 3 (epochs counted from 1), proven from
        the `train_results` stored inside the file
      * conf sweep 0.10-0.90 on the Validation Set only -> conf_threshold + best.pt/last.pt
        (results/train/conf_sweep.csv)
      * results/train/weights/{best.pt,baseline.pt} (Release assets)
      * results/train/{train-config.json,model-card.json,curves.png,data.yaml,split.json}
      * ai/train/serve.env (BEST_MODEL / BASELINE_MODEL / CONF_THRESHOLD / IMGSZ for ai/serve)

  phase ``eval``
    AI_API_KEY=... python ai/train/eval_val.py --endpoint http://127.0.0.1:8080
      -> results/train/val_predictions.jsonl + val_metrics.json  (see eval_val.py;
         `train.py val-predict ...` is the same command)

  after each phase (read-only, PASS/FAIL per done criterion, exit 1 on FAIL)
    python ai/train/train.py verify --stage train
    python ai/train/train.py verify                 # stage eval: adds val_predictions.jsonl

  anywhere
    python ai/train/train.py selftest     # R1-R4/G7 vectors, metric example, schema, no GPU
    python ai/train/train.py curves       # re-draw curves.png from the CSV logs

  CPU smoke test (not evidence: train-config.json gets "smoke": true, verify needs --smoke)
    python ai/train/train.py smoke --out ai/train/smoke --model yolo11s.pt
      builds a small synthetic soda-bottles look-alike (192 train / 48 val / 3 test images, Roboflow
      layout, split.json like prepare_data.py), then runs train --smoke (CPU, 2 epochs) ->
      eval_val.py --local -> verify --smoke (must pass) -> verify (must FAIL: smoke is not
      evidence). Logs: <out>/logs/*.log, outputs: <out>/results/train/
    python ai/train/train.py train --smoke --device cpu --epochs 2 --imgsz 160 --dataset D --split S ...
      the same training step by hand. With --smoke the split may hold any number of images
      (a real run needs exactly 1,547 / 486) and baseline.pt is taken at the end of epoch
      min(3, epochs - 1) (--baseline-epoch to set it)

The Test Set (216 images) is never read: training uses a YAML without ``test:``, the
selection uses only the paths listed under ``val`` of split.json.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import io
import json
import math
import os
import random
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True  # keep ai/train free of __pycache__
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402  (ai/train/common.py, next to this file)

HERE = C.HERE
RUN_DIR_DEFAULT = HERE / "runs" / "detect" / "train"
SERVE_ENV_DEFAULT = HERE / "serve.env"


# --------------------------------------------------------------------------- training logs
class CsvLog:
    def __init__(self, path: Path, columns: list[str]):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.fh = path.open("w", newline="", encoding="utf-8")
        self.writer = csv.writer(self.fh)
        self.writer.writerow(columns)
        self.fh.flush()

    def row(self, values: list[Any]) -> None:
        self.writer.writerow(values)
        self.fh.flush()

    def close(self) -> None:
        if not self.fh.closed:
            self.fh.close()


class TrainRecorder:
    """Ultralytics callbacks: per-optimizer-step log, per-epoch log, baseline, time guard."""

    def __init__(self, train_log: CsvLog, val_log: CsvLog, t0: float, budget_s: float,
                 reserve_s: float, min_epochs: int, baseline_epoch: int):
        self.train_log = train_log
        self.val_log = val_log
        self.t0 = t0
        self.budget_s = budget_s
        self.reserve_s = reserve_s
        self.min_epochs = min_epochs
        self.baseline_epoch = baseline_epoch
        self.step = 0
        self._step_pending = False
        self._loss_sum = 0.0
        self._loss_n = 0
        self._epoch_t0: float | None = None
        self.epoch_seconds: list[float] = []
        self._logged_epochs: set[int] = set()
        self._started_epochs: set[int] = set()
        self.best_epoch: int | None = None
        self.epochs_completed = 0
        self.baseline_path: Path | None = None
        self.stopped_by_guard = False

    def callbacks(self) -> list[tuple[str, Any]]:
        return [("on_train_start", self.on_train_start),
                ("on_train_epoch_start", self.on_train_epoch_start),
                ("on_train_batch_end", self.on_train_batch_end),
                ("on_model_save", self.on_model_save),
                ("on_fit_epoch_end", self.on_fit_epoch_end)]

    # Optimizer steps are counted by wrapping trainer.optimizer_step: with nbs=64 and batch 16
    # one step = 4 iterations (fewer during warmup), so iterations != steps.
    def on_train_start(self, trainer) -> None:
        original = trainer.optimizer_step

        def counted_optimizer_step(*args, **kwargs):
            result = original(*args, **kwargs)
            self.step += 1
            self._step_pending = True
            return result

        trainer.optimizer_step = counted_optimizer_step

    def on_train_epoch_start(self, trainer) -> None:
        self._epoch_t0 = time.time()
        self._started_epochs.add(trainer.epoch)

    def on_train_batch_end(self, trainer) -> None:
        value = loss_total(getattr(trainer, "loss_items", None))
        if value is not None and math.isfinite(value):
            self._loss_sum += value
            self._loss_n += 1
        if not self._step_pending:
            return
        self._step_pending = False
        # train_loss = mean (box + cls + dfl) of the iterations accumulated into this step
        loss = self._loss_sum / self._loss_n if self._loss_n else float("nan")
        self._loss_sum, self._loss_n = 0.0, 0
        self.train_log.row([C.TAG, C.utc_now_iso(), self.step, trainer.epoch + 1,
                            f"{loss:.6f}", f"{main_lr(trainer.optimizer):.8g}", gpu_mem_mb(trainer.device)])

    def on_model_save(self, trainer) -> None:
        # trainer.epoch counts from 0: end of epoch 3 is trainer.epoch == 2 (DECISION.md section 1)
        if trainer.epoch + 1 == self.baseline_epoch and self.baseline_path is None:
            target = Path(trainer.wdir) / "baseline.pt"
            shutil.copy2(trainer.last, target)
            self.baseline_path = target
            C.log(f"baseline.pt saved from end of epoch {self.baseline_epoch} -> {target}")

    def on_fit_epoch_end(self, trainer) -> None:
        epoch = trainer.epoch
        # final_eval() fires this hook again for best.pt (Ultralytics 8.3: same epoch index,
        # 8.4: epoch index + 1). Log only epochs that were trained, once each.
        if epoch in self._logged_epochs or epoch not in self._started_epochs:
            return
        self._logged_epochs.add(epoch)
        metrics = trainer.metrics or {}
        # same components as train_loss (box + cls + dfl); keys are "val/<loss name>"
        losses = [float(v) for k, v in metrics.items() if k.startswith("val/")]
        val_loss = sum(losses) if losses else float("nan")
        map50 = float(metrics.get("metrics/mAP50(B)", float("nan")))
        self.val_log.row([C.TAG, C.utc_now_iso(), epoch + 1, self.step, f"{val_loss:.6f}", f"{map50:.6f}"])
        if trainer.fitness is not None and trainer.best_fitness is not None \
                and float(trainer.fitness) == float(trainer.best_fitness):
            self.best_epoch = epoch + 1
        self.epochs_completed = epoch + 1
        if self._epoch_t0 is not None:
            self.epoch_seconds.append(time.time() - self._epoch_t0)
        # time guard (DECISION.md section 4): never via `time=`
        if self.epochs_completed >= self.min_epochs and self.epochs_completed < trainer.epochs:
            elapsed = time.time() - self.t0
            avg = sum(self.epoch_seconds) / max(1, len(self.epoch_seconds))
            if elapsed + avg + self.reserve_s > self.budget_s:
                trainer.stop = True
                self.stopped_by_guard = True
                C.log(f"time guard: stop after epoch {self.epochs_completed} "
                      f"(elapsed {elapsed:.0f}s + epoch {avg:.0f}s + reserve {self.reserve_s:.0f}s "
                      f"> {self.budget_s:.0f}s)")


def loss_total(items) -> float | None:
    """Sum of the per-batch loss components (Ultralytics 8.3: tensor, 8.4: dict of tensors)."""
    if items is None:
        return None
    if isinstance(items, dict):
        return sum(float(v) for v in items.values())
    return float(items.sum())


def main_lr(optimizer) -> float:
    """lr of the weight group (equals the bias group because warmup_bias_lr = 0.0)."""
    groups = optimizer.param_groups
    for group in groups:
        if group.get("param_group") == "weight":
            return float(group["lr"])
    return float(groups[0]["lr"])


def gpu_mem_mb(device) -> int:
    try:
        import torch

        if torch.cuda.is_available() and getattr(device, "type", str(device)) != "cpu":
            return int(torch.cuda.memory_reserved(device) / 2**20)
    except Exception:
        pass
    return 0


def seed_everything(seed: int) -> None:
    random.seed(seed)
    try:
        import numpy as np

        np.random.seed(seed)  # SEED < 2**32 is accepted by numpy
    except ImportError:
        pass
    try:
        import torch

        torch.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)
    except ImportError:
        pass


def smoke_baseline_epoch(epochs: int) -> int:
    """Baseline epoch of a smoke run: 3 when possible, else the last epoch before the final one."""
    return min(C.BASELINE_EPOCH, max(1, epochs - 1))


# --------------------------------------------------------------------------- outputs
def fmt(value: float | None) -> str:
    return "NA" if value is None else f"{value:.1f}"


def write_sweep_csv(path: Path, sweeps: dict[str, list[dict[str, Any]]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(C.SWEEP_COLUMNS)
        for ckpt, rows in sweeps.items():
            for r in rows:
                writer.writerow([ckpt, f"{r['t']:.2f}", f"{r['sa_exact']:.2f}", f"{r['smoothed_sa']:.3f}",
                                 fmt(r["wape_cola"]), fmt(r["wape_fanta"]), fmt(r["wape_sprite"]),
                                 fmt(r["wape_total"]), r["n_invalid"]])


def plot_curves(results_dir: Path, out_path: Path) -> None:
    """curves.png: train/val loss and val mAP50 per epoch, plus the conf sweep on Validation."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    surface, ink, ink2, muted, grid, axis = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"
    c1, c2 = "#2a78d6", "#eb6834"  # categorical slots 1-2 (validated palette)

    def read_csv(path: Path) -> list[dict[str, str]]:
        if not path.is_file():
            return []
        return list(csv.DictReader(path.read_text(encoding="utf-8").splitlines()))

    def read_obj(path: Path) -> dict[str, Any]:
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}

    train_rows = read_csv(results_dir / "train-log.csv")
    val_rows = read_csv(results_dir / "val-log.csv")
    sweep_rows = read_csv(results_dir / "conf_sweep.csv")
    card = read_obj(results_dir / "model-card.json")
    cfg = read_obj(results_dir / "train-config.json")
    baseline_epoch = card.get("baseline_epoch") or cfg.get("baseline_epoch") or C.BASELINE_EPOCH

    # fractional epoch for each optimizer step
    per_epoch: dict[int, list[dict[str, str]]] = {}
    for r in train_rows:
        per_epoch.setdefault(int(r["epoch"]), []).append(r)
    tx, ty = [], []
    for ep in sorted(per_epoch):
        rows = per_epoch[ep]
        for j, r in enumerate(rows):
            loss = float(r["train_loss"])
            if math.isfinite(loss):
                tx.append(ep - 1 + (j + 1) / len(rows))
                ty.append(loss)
    vx = [int(r["epoch"]) for r in val_rows]
    vloss = [float(r["val_loss"]) for r in val_rows]
    vmap = [float(r["val_metric"]) for r in val_rows]

    n_panels = 3 if sweep_rows else 2
    fig, axes = plt.subplots(n_panels, 1, figsize=(10, 3.4 * n_panels), dpi=120, facecolor=surface)
    for ax in axes:
        ax.set_facecolor(surface)
        ax.grid(True, color=grid, linewidth=0.6)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(axis)
        ax.tick_params(colors=muted, labelsize=8)
        ax.xaxis.label.set_color(ink2)
        ax.yaxis.label.set_color(ink2)

    def mark_epochs(ax) -> None:
        sel_epoch = card.get("best_epoch")
        marks = [(baseline_epoch, f"baseline.pt (epoch {baseline_epoch})"),
                 (sel_epoch, f"released best.pt (epoch {sel_epoch})")]
        if sel_epoch == baseline_epoch:
            marks = [(sel_epoch, f"baseline.pt = released best.pt (epoch {sel_epoch})")]
        for ep, label in marks:
            if ep:
                ax.axvline(ep, color=muted, linewidth=1, linestyle=(0, (4, 3)))
                ax.text(ep, 1.0, f" {label}", transform=ax.get_xaxis_transform(), color=ink2,
                        fontsize=7.5, va="top", ha="left")

    smoke = " · SMOKE TEST (not evidence)" if cfg.get("smoke") else ""
    ax = axes[0]
    ax.plot(tx, ty, color=c1, linewidth=1.0, alpha=0.75, label="train_loss (per optimizer step)")
    ax.plot(vx, vloss, color=c2, linewidth=2, marker="o", markersize=3.5, label="val_loss (per epoch)")
    ax.set_ylabel("loss (box + cls + dfl)")
    ax.set_title(f"{C.TAG} · yolo11s · loss{smoke}", loc="left", color=ink, fontsize=10)
    ax.legend(frameon=False, fontsize=8, labelcolor=ink2, loc="lower left")
    mark_epochs(ax)

    ax = axes[1]
    ax.plot(vx, vmap, color=c1, linewidth=2, marker="o", markersize=3.5)
    ax.set_ylabel("val mAP50")
    ax.set_xlabel("epoch")
    ax.set_title("Validation mAP50 per epoch", loc="left", color=ink, fontsize=10)
    if vx:
        ax.set_xlim(axes[0].get_xlim())
    mark_epochs(ax)

    if sweep_rows:
        ax = axes[2]
        colors = {"best.pt": c1, "last.pt": c2}
        styles = {"best.pt": "-", "last.pt": (0, (5, 3))}  # dashed: still visible when both overlap
        for ckpt in ("best.pt", "last.pt"):
            rows = [r for r in sweep_rows if r["ckpt"] == ckpt]
            if not rows:
                continue
            ax.plot([float(r["t"]) for r in rows], [float(r["sa"]) for r in rows], color=colors[ckpt],
                    linewidth=1.0, alpha=0.6)
            ax.plot([float(r["t"]) for r in rows], [float(r["smoothed_sa"]) for r in rows],
                    color=colors[ckpt], linewidth=2, linestyle=styles[ckpt],
                    label=f"{ckpt}: smoothed SA (±0.02)")
        thr = cfg.get("conf_threshold")
        if thr is not None:
            ax.axvline(float(thr), color=muted, linewidth=1, linestyle=(0, (4, 3)))
            ax.text(float(thr), 1.0, f" conf_threshold = {float(thr):.2f} ({cfg.get('selected_checkpoint')})",
                    transform=ax.get_xaxis_transform(), color=ink2, fontsize=7.5, va="top")
        ax.set_xlabel("conf threshold")
        ax.set_ylabel("status_agreement (%)")
        ax.set_title("Validation status_agreement vs conf threshold (thin = raw, thick = smoothed)",
                     loc="left", color=ink, fontsize=10)
        ax.legend(frameon=False, fontsize=8, labelcolor=ink2, loc="lower left")

    fig.tight_layout()
    fig.savefig(out_path, facecolor=surface)
    plt.close(fig)


# --------------------------------------------------------------------------- train command
def check_train_args(args: argparse.Namespace) -> int:
    """Validate the run settings; returns the epoch whose end becomes baseline.pt."""
    if C.seed_from_nonce(C.NONCE) != C.SEED:
        C.die("SEED does not match sha256(nonce)")
    if args.smoke:
        baseline_epoch = args.baseline_epoch or smoke_baseline_epoch(args.epochs)
        if not 1 <= baseline_epoch <= args.epochs:
            C.die(f"--baseline-epoch {baseline_epoch} must be within 1..{args.epochs}")
        C.log(f"WARNING: --smoke run (epochs={args.epochs}, fraction={args.fraction}, device={args.device}, "
              f"baseline at end of epoch {baseline_epoch}); not valid as evidence")
        return baseline_epoch
    problems = []
    if args.epochs < C.MIN_EPOCHS:
        problems.append(f"epochs {args.epochs} < {C.MIN_EPOCHS} (PROBLEM.md section 3)")
    if args.fraction < 1.0:
        problems.append(f"fraction {args.fraction} < 1.0 (all 1,547 Training images are required)")
    if args.baseline_epoch not in (None, C.BASELINE_EPOCH):
        problems.append(f"baseline must be the end of epoch {C.BASELINE_EPOCH}")
    if args.device == "cpu":
        problems.append("device cpu")
    if problems:
        C.die("; ".join(problems) + " - use --smoke for a test run")
    return C.BASELINE_EPOCH


def cmd_train(args: argparse.Namespace) -> int:
    t0 = time.time()
    baseline_epoch = check_train_args(args)
    if not args.smoke:
        C.check_phase("train", args.ignore_phase)

    import torch
    from ultralytics import YOLO
    from ultralytics.utils.torch_utils import strip_optimizer

    if args.device != "cpu" and not torch.cuda.is_available():
        C.die("CUDA is not available (use --smoke --device cpu only for a smoke test)")
    seed_everything(C.SEED)

    results_dir: Path = args.results.expanduser().resolve()
    results_dir.mkdir(parents=True, exist_ok=True)
    weights_dir = results_dir / "weights"
    run_dir: Path = args.run_dir.expanduser().resolve()
    serve_env: Path = (args.serve_env or (results_dir / "serve.env" if args.smoke else SERVE_ENV_DEFAULT))
    guarded = [results_dir / n for n in ("train-log.csv", "val-log.csv", "train-config.json",
                                         "model-card.json")] + [run_dir]
    existing = [p for p in guarded if p.exists()]
    if existing and not args.overwrite:
        C.die(f"{[str(p) for p in existing]} already exist; pass --overwrite to start a new run")
    if run_dir.exists():
        shutil.rmtree(run_dir)
    for stale in ("conf_sweep.csv", "curves.png", "val_predictions.jsonl", "val_predictions.jsonl.partial",
                  "val_metrics.json", "weights/best.pt", "weights/baseline.pt"):
        (results_dir / stale).unlink(missing_ok=True)  # never mix files of two runs

    ds = C.Dataset(args.dataset)
    ds.assert_no_test_overlap()
    split_path = C.find_split_json(results_dir, args.split)
    C.log(f"dataset {ds.root} · split {split_path} · results {results_dir}")
    val_items = C.load_val_items(ds, split_path, verify_train=True, smoke=args.smoke)
    split_counts = C.split_counts(C.read_json(split_path))
    if split_path.resolve() != (results_dir / "split.json").resolve():
        shutil.copyfile(split_path, results_dir / "split.json")  # evidence copy in results/train
        C.log(f"copied {split_path} -> {results_dir / 'split.json'}")
    b09_yaml = HERE / "data.yaml"
    if b09_yaml.is_file():
        try:
            if C.load_class_names(b09_yaml) != ds.names:
                C.log(f"WARNING: class ids in {b09_yaml} differ from the dataset data.yaml {ds.names}; "
                      "train.py uses the dataset names")
        except SystemExit:
            C.log(f"WARNING: could not read class names from {b09_yaml}")
    shutil.copyfile(ds.yaml_path, results_dir / "data.yaml")  # PROBLEM.md section 10
    data_yaml = ds.write_trainval_yaml(run_dir.parent / "data_trainval.yaml")

    gpus = 0 if args.device == "cpu" else len([d for d in args.device.split(",") if d.strip()])
    config: dict[str, Any] = {
        "tag": C.TAG, "base_model": C.BASE_MODEL, "method": "finetune", "seed": C.SEED,
        "epochs": args.epochs, "batch_size": args.batch, "learning_rate": args.lr0,
        "image_size": args.imgsz, "gpus": gpus,
        "conf_threshold": None, "selected_checkpoint": None,
        "smoke": bool(args.smoke), "baseline_epoch": baseline_epoch,
        "epochs_completed": None, "optimizer": "AdamW", "nbs": 64, "warmup_epochs": 3,
        "close_mosaic": 10, "cache": args.cache, "fraction": args.fraction,
        "inference": {"imgsz": args.imgsz, "min_box_conf": C.MIN_BOX_CONF, "iou": C.PRED_IOU,
                      "max_det": C.PRED_MAX_DET, "half": False},
        "selection": "Validation Set only: sweep conf 0.10-0.90 step 0.01, argmax of +-0.02 smoothed "
                     "status_agreement (tie: lower wape_total, then lower t); last.pt only if it "
                     f"beats best.pt by >= {C.CKPT_MARGIN_PCT} point",
        "data": {"train_images": split_counts["train"], "val_images": split_counts["val"],
                 "split_sha256": C.sha256_file(results_dir / "split.json"), "test_used": False},
    }
    C.write_json_atomic(results_dir / "train-config.json", config)

    train_log = CsvLog(results_dir / "train-log.csv", C.TRAIN_LOG_COLUMNS)
    val_log = CsvLog(results_dir / "val-log.csv", C.VAL_LOG_COLUMNS)
    recorder = TrainRecorder(train_log, val_log, t0, args.time_budget_s, C.POST_TRAIN_RESERVE_S,
                             min(C.MIN_EPOCHS, args.epochs), baseline_epoch)
    model = YOLO(args.model)
    for event, fn in recorder.callbacks():
        model.add_callback(event, fn)

    C.log(f"training {args.model} epochs={args.epochs} imgsz={args.imgsz} batch={args.batch} "
          f"seed={C.SEED} device={args.device}")
    t_train = time.time()
    try:
        model.train(
            data=str(data_yaml), epochs=args.epochs, imgsz=args.imgsz, batch=args.batch,
            device=args.device, workers=args.workers, cache=args.cache, amp=True,
            seed=C.SEED, deterministic=True, optimizer="AdamW", lr0=args.lr0, lrf=0.01,
            momentum=0.9, weight_decay=0.0005, warmup_epochs=3, warmup_bias_lr=0.0,
            nbs=64, close_mosaic=10, patience=50, save_period=-1, val=True, plots=True,
            fraction=args.fraction, project=str(run_dir.parent), name=run_dir.name, exist_ok=True,
        )
    finally:
        train_log.close()
        val_log.close()
    train_seconds = time.time() - t_train
    used_batch = int(getattr(getattr(model, "trainer", None), "batch_size", args.batch) or args.batch)
    if used_batch != args.batch:  # Ultralytics >= 8.4 halves the batch on OOM in epoch 1
        C.log(f"WARNING: Ultralytics reduced batch {args.batch} -> {used_batch} (OOM); recorded in train-config")
    C.log(f"training done in {train_seconds:.0f}s, {recorder.epochs_completed} epochs, "
          f"{recorder.step} optimizer steps")
    if recorder.epochs_completed < baseline_epoch:
        C.die(f"only {recorder.epochs_completed} epochs trained; baseline needs epoch {baseline_epoch}")

    run_weights = run_dir / "weights"
    ckpts = {name: run_weights / name for name in ("best.pt", "last.pt", "baseline.pt")}
    for name, path in ckpts.items():
        if not path.is_file():
            C.die(f"{path} missing after training")
    history = C.checkpoint_history(ckpts["baseline.pt"])  # before stripping: epoch index still set
    expected_epochs = list(range(1, baseline_epoch + 1))
    if history["epoch_index"] != baseline_epoch - 1 or history["result_epochs"] != expected_epochs:
        C.die(f"baseline.pt is not the end of epoch {baseline_epoch}: {history}")
    strip_optimizer(str(ckpts["baseline.pt"]))  # best/last were stripped by final_eval()
    if C.checkpoint_history(ckpts["baseline.pt"])["result_epochs"] != expected_epochs:
        C.die("baseline.pt lost its train_results while stripping")
    C.log(f"baseline.pt verified: saved at epoch index {history['epoch_index']} "
          f"(= end of epoch {baseline_epoch}), train_results epochs {history['result_epochs']}")

    # ---- conf_threshold + checkpoint selection on Validation only
    paths = [it["path"] for it in val_items]
    truths = [it["truth"] for it in val_items]
    preds: dict[str, list[list[dict[str, Any]]]] = {}
    for name in ("best.pt", "last.pt", "baseline.pt"):
        t_pred = time.time()
        preds[name] = C.predict_paths(ckpts[name], paths, args.imgsz, args.device)
        C.log(f"predicted {len(paths)} val images with {name} in {time.time() - t_pred:.0f}s")
    sweeps = {name: C.sweep_thresholds(preds[name], truths) for name in ("best.pt", "last.pt")}
    write_sweep_csv(results_dir / "conf_sweep.csv", sweeps)
    chosen_rows = {name: C.pick_threshold(rows) for name, rows in sweeps.items()}
    selected = C.pick_checkpoint(chosen_rows["best.pt"], chosen_rows["last.pt"])
    conf_threshold = chosen_rows[selected]["t"]
    for name, row in chosen_rows.items():
        C.log(f"{name}: t*={row['t']:.2f} SA={row['sa_exact']:.2f} smoothed={row['smoothed_sa']:.2f} "
              f"wape_total={row['wape_total']}")
    C.log(f"selected {selected} with conf_threshold={conf_threshold:.2f}")

    trained_m = C.compute_metrics([C.count_answer(b, conf_threshold) for b in preds[selected]], truths)
    baseline_m = C.compute_metrics([C.count_answer(b, conf_threshold) for b in preds["baseline.pt"]], truths)

    # ---- Release assets
    weights_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ckpts[selected], weights_dir / "best.pt")
    shutil.copy2(ckpts["baseline.pt"], weights_dir / "baseline.pt")
    files = [{"name": n, "sha256": C.sha256_file(weights_dir / n), "bytes": (weights_dir / n).stat().st_size}
             for n in ("best.pt", "baseline.pt")]

    released_epoch = recorder.best_epoch if selected == "best.pt" else recorder.epochs_completed
    config.update({"conf_threshold": conf_threshold, "selected_checkpoint": selected,
                   "batch_size": used_batch, "batch_size_requested": args.batch,
                   "epochs_completed": recorder.epochs_completed,
                   "stopped_by_time_guard": recorder.stopped_by_guard,
                   "release_weights": {"best.pt": f"{selected} of the run",
                                       "baseline.pt": f"end of epoch {baseline_epoch}"}})
    C.write_json_atomic(results_dir / "train-config.json", config)
    C.write_json_atomic(results_dir / "model-card.json", {
        "tag": C.TAG, "base_model": C.BASE_MODEL, "train_seconds": round(train_seconds, 1),
        "best_epoch": released_epoch, "files": files,
        "selected_checkpoint": selected, "fitness_best_epoch": recorder.best_epoch,
        "baseline_epoch": baseline_epoch,
        "baseline_train_results_epochs": history["result_epochs"],
        # final_eval() copies last.pt's history into best.pt, so prove the release by hash instead
        "run_checkpoints_sha256": {n: C.sha256_file(ckpts[n]) for n in ("best.pt", "last.pt")},
        "epochs": args.epochs, "smoke": bool(args.smoke),
        "epochs_completed": recorder.epochs_completed, "optimizer_steps": recorder.step,
        "imgsz": args.imgsz, "conf_threshold": conf_threshold, "seed": C.SEED,
        "classes": {C.CLASS_KEYS[n]: n for n in C.CLASS_KEYS},
        "validation_inprocess": {
            "note": "in-process predictions during phase train, same settings as ai/serve; "
                    "official numbers come from val_predictions.jsonl (phase eval)",
            "trained": {**C.metric_summary(trained_m),
                        **C.stratified_sa(preds[selected], truths, conf_threshold)},
            "baseline": {**C.metric_summary(baseline_m),
                         **C.stratified_sa(preds["baseline.pt"], truths, conf_threshold)},
            "gap_points": round((trained_m["sa_exact"] - baseline_m["sa_exact"]), 2),
        },
        "total_seconds": round(time.time() - t0, 1),
    })
    serve_env.parent.mkdir(parents=True, exist_ok=True)
    serve_env.write_text(
        f"# generated by ai/train/train.py at {C.utc_now_iso()}\n"
        f"BEST_MODEL={weights_dir / 'best.pt'}\nBASELINE_MODEL={weights_dir / 'baseline.pt'}\n"
        f"CONF_THRESHOLD={conf_threshold:.2f}\nIMGSZ={args.imgsz}\n", encoding="utf-8")
    plot_curves(results_dir, results_dir / "curves.png")
    C.log(f"val SA trained={trained_m['status_agreement']} baseline={baseline_m['status_agreement']} "
          f"(n={trained_m['n']}) · total {time.time() - t0:.0f}s")
    C.log(f"wrote {results_dir}/{{train-config.json,train-log.csv,val-log.csv,conf_sweep.csv,"
          f"model-card.json,curves.png,data.yaml}}, weights/{{best.pt,baseline.pt}} and {serve_env}")
    C.log("next (phase eval): python ai/train/eval_val.py --endpoint http://127.0.0.1:8080")
    return 0


# --------------------------------------------------------------------------- smoke test
SMOKE_MARKER = ".train-py-smoke"
SMOKE_COLORS = ((200, 20, 30), (250, 140, 0), (20, 170, 60))  # RGB of class 0 coca-cola, 1 fanta, 2 sprite


def make_smoke_dataset(root: Path, split_json: Path, n_train: int, n_val: int, n_test: int = 3) -> dict[str, int]:
    """Small synthetic soda-bottles look-alike for the CPU smoke test.

    Same layout as the Roboflow YOLO export prepare_data.py downloads ({train,valid,test}/
    {images,labels} + data.yaml with names coca-cola / fanta / sprite), 320x180 images with
    0-30 coloured "bottles" so every R1-R4 status occurs, and split.json written the way
    prepare_data.py writes it (train + val only, ids relative to the dataset root, sha256).
    test/ exists only to show it is never used: train.py lists its file names, never opens it.
    """
    from PIL import Image, ImageDraw

    rng = random.Random(C.SEED)
    width, height, bw, bh = 320, 180, 12, 30
    slots = [(x, y) for x in range(4, width - bw, 15) for y in range(4, height - bh, 35)]
    for split, n in (("train", n_train), ("valid", n_val), ("test", n_test)):
        (root / split / "images").mkdir(parents=True, exist_ok=True)
        (root / split / "labels").mkdir(parents=True, exist_ok=True)
        for i in range(n):
            image = Image.new("RGB", (width, height), (205, 205, 210))
            draw = ImageDraw.Draw(image)
            lines = []
            k = rng.choice([0, rng.randint(1, 9), rng.randint(10, 19), rng.randint(20, 30)])
            for x, y in rng.sample(slots, k):
                cls = rng.randint(0, 2)
                draw.rectangle([x, y, x + bw, y + bh], fill=SMOKE_COLORS[cls])
                lines.append(f"{cls} {(x + bw / 2) / width:.6f} {(y + bh / 2) / height:.6f} "
                             f"{bw / width:.6f} {bh / height:.6f}")
            name = f"{split}_{i:04d}_jpg.rf.{rng.getrandbits(32):08x}.jpg"
            image.save(root / split / "images" / name, quality=92)
            (root / split / "labels" / (Path(name).stem + ".txt")).write_text("\n".join(lines) + "\n",
                                                                             encoding="utf-8")
    (root / "data.yaml").write_text("train: ../train/images\nval: ../valid/images\ntest: ../test/images\n\n"
                                    "nc: 3\nnames: ['coca-cola', 'fanta', 'sprite']\n", encoding="utf-8")
    split = {part: [{"id": p.relative_to(root).as_posix(), "sha256": C.sha256_file(p)}
                    for p in C.image_files(root / folder / "images")]
             for part, folder in (("train", "train"), ("val", "valid"))}
    split_json.parent.mkdir(parents=True, exist_ok=True)
    split_json.write_text(json.dumps(split, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return C.split_counts(split)


def cmd_smoke(args: argparse.Namespace) -> int:
    """CPU smoke test end to end on a small synthetic dataset (see the module docstring)."""
    out: Path = args.out.expanduser().resolve()
    if out.exists() and any(out.iterdir()):
        if not (args.overwrite and (out / SMOKE_MARKER).is_file()):
            C.die(f"{out} is not empty; pass --overwrite to replace an earlier `train.py smoke` folder "
                  f"(a folder without {SMOKE_MARKER} is never removed)")
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / SMOKE_MARKER).write_text("written by ai/train/train.py smoke; safe to delete\n", encoding="utf-8")
    (out / ".gitignore").write_text("# smoke-test output of ai/train/train.py smoke (~19 MB per weight file)\n"
                                    "*.pt\n", encoding="utf-8")

    ds_root = out / "datasets" / "soda-smoke"
    split_json = out / "prepare" / "split.json"
    results = out / "results" / "train"
    logs = out / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    counts = make_smoke_dataset(ds_root, split_json, args.n_train, args.n_val)
    C.log(f"synthetic dataset {ds_root}: train {counts['train']} / val {counts['val']} / test 3")

    me, py = str(Path(__file__).resolve()), sys.executable
    model = str(Path(args.model).resolve()) if Path(args.model).is_file() else args.model  # steps run in <out>
    common = ["--dataset", str(ds_root), "--results", str(results)]
    steps = [
        ("1-train", [py, me, "train", "--smoke", "--device", "cpu", "--epochs", str(args.epochs),
                     "--imgsz", str(args.imgsz), "--batch", str(args.batch), "--workers", "0",
                     "--cache", "False", "--model", model, "--split", str(split_json),
                     "--run-dir", str(out / "runs" / "detect" / "train"), *common], 0),
        ("2-eval_val", [py, str(HERE / "eval_val.py"), "--local", "--device", "cpu", "--ignore-phase",
                        *common], 0),
        ("3-verify-smoke", [py, me, "verify", "--smoke", *common], 0),
        # smoke output must never pass as evidence: a plain verify has to fail on it
        ("4-verify-full-must-fail", [py, me, "verify", *common], 1),
    ]
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1"}
    summary = []
    for name, cmd, expected_rc in steps:
        log_path = logs / f"{name}.log"
        t_step = time.time()
        C.log(f"{name}: {shlex.join(cmd[1:])}")
        with log_path.open("w", encoding="utf-8") as fh:
            fh.write(f"$ {shlex.join(cmd)}\n")
            fh.flush()
            rc = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=out).returncode
        tail = [ln for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()][-1:]
        summary.append(f"| {name} | {rc} | {expected_rc} | {time.time() - t_step:.0f} s | "
                       f"{tail[0].replace('|', '/') if tail else ''} |")
        C.log(f"{name}: exit {rc} (expected {expected_rc}) in {time.time() - t_step:.0f}s -> {log_path}")
        if rc != expected_rc:
            C.die(f"{name} exited {rc}, expected {expected_rc}; see {log_path}")

    (out / "README.md").write_text(
        f"# CPU smoke test of ai/train (not evidence)\n\n"
        f"Written by `python ai/train/train.py smoke` at {C.utc_now_iso()}.\n\n"
        f"- dataset: synthetic, train {counts['train']} / val {counts['val']} / test 3 images "
        f"(`datasets/soda-smoke`, split `prepare/split.json`)\n"
        f"- training: `--smoke`, CPU, {args.epochs} epochs, imgsz {args.imgsz}, batch {args.batch}, "
        f"SEED {C.SEED}\n"
        f"- outputs: `results/train/` · logs of each step: `logs/`\n\n"
        f"| step | exit | expected | time | last line |\n|---|---|---|---|---|\n" + "\n".join(summary) + "\n",
        encoding="utf-8")
    C.log(f"smoke test passed: every step exited as expected · {out / 'README.md'}")
    return 0


# --------------------------------------------------------------------------- selftest / curves
def selftest_smoke_split() -> None:
    """--smoke accepts a small dataset, a real run refuses it, split.json must match the folders."""
    import importlib.util

    if not all(importlib.util.find_spec(m) for m in ("PIL", "yaml")):
        print("selftest: PIL / PyYAML missing, small-dataset check skipped", flush=True)
        return
    quiet = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        root, split_json = Path(tmp) / "ds", Path(tmp) / "split.json"
        assert make_smoke_dataset(root, split_json, 4, 3, n_test=1) == {"train": 4, "val": 3}
        ds = C.Dataset(root)
        ds.assert_no_test_overlap()
        with contextlib.redirect_stdout(quiet):
            items = C.load_val_items(ds, split_json, verify_train=True, smoke=True)
        assert [it["id"] for it in items] == [e["id"] for e in json.loads(split_json.read_text())["val"]]
        assert all(sum(it["truth"].values()) == sum(1 for ln in C.label_for(it["path"], ds.val_dir)
                                                    .read_text().splitlines() if ln.strip()) for it in items)
        for case in ("real run", "extra image"):
            if case == "extra image":  # an image Ultralytics would train on but split.json does not list
                shutil.copy(items[0]["path"], items[0]["path"].with_name("extra.jpg"))
                shutil.copy(C.label_for(items[0]["path"], ds.val_dir),
                            ds.val_dir / "labels" / "extra.txt")
            try:
                with contextlib.redirect_stderr(quiet), contextlib.redirect_stdout(quiet):
                    C.load_val_items(ds, split_json, verify_train=False, smoke=case != "real run")
            except SystemExit:
                continue
            raise AssertionError(f"load_val_items accepted the small dataset ({case})")


def cmd_selftest(_: argparse.Namespace) -> int:
    C.selftest()
    selftest_smoke_split()
    assert [smoke_baseline_epoch(e) for e in (1, 2, 3, 4, 5, 50)] == [1, 1, 2, 3, 3, 3]
    ns = argparse.Namespace(smoke=False, epochs=50, fraction=1.0, baseline_epoch=None, device="0")
    assert check_train_args(ns) == C.BASELINE_EPOCH
    quiet = io.StringIO()
    for bad in ({"epochs": 9}, {"fraction": 0.5}, {"baseline_epoch": 2}, {"device": "cpu"}):
        try:
            with contextlib.redirect_stderr(quiet):
                check_train_args(argparse.Namespace(**{**vars(ns), **bad}))
        except SystemExit:
            continue
        raise AssertionError(f"accepted a non-smoke run with {bad}")
    smoke = argparse.Namespace(smoke=True, epochs=2, fraction=0.05, baseline_epoch=None, device="cpu")
    with contextlib.redirect_stdout(quiet):
        assert check_train_args(smoke) == 1
    print("selftest OK: train.py run checks (real run needs >= 10 epochs, all images, GPU, baseline = "
          "epoch 3; smoke baseline epoch rule; small split only with --smoke; split.json = folders)", flush=True)
    return 0


def cmd_curves(args: argparse.Namespace) -> int:
    results_dir: Path = args.results.expanduser().resolve()
    plot_curves(results_dir, results_dir / "curves.png")
    C.log(f"wrote {results_dir / 'curves.png'}")
    return 0


# --------------------------------------------------------------------------- verify command
def cmd_verify(args: argparse.Namespace) -> int:
    """Read-only check of the block's done criteria on the files a run produced."""
    results_dir: Path = args.results.expanduser().resolve()
    smoke = args.smoke
    report: list[tuple[str, str, str]] = []

    def check(name: str, ok: bool, detail: str = "", warn_only: bool = False) -> bool:
        report.append(("PASS" if ok else ("WARN" if warn_only else "FAIL"), name, detail))
        return ok

    def load_json(name: str) -> dict[str, Any]:
        path = results_dir / name
        if not check(f"{name} exists", path.is_file(), str(path)):
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            check(f"{name} is JSON", False)
            return {}

    def load_csv(name: str, columns: list[str]) -> list[dict[str, str]]:
        path = results_dir / name
        if not check(f"{name} exists", path.is_file(), str(path)):
            return []
        text = path.read_text(encoding="utf-8").splitlines()
        check(f"{name} header", bool(text) and text[0] == ",".join(columns),
              text[0] if text else "empty file")
        return list(csv.DictReader(text))

    # ---- train-config.json
    cfg = load_json("train-config.json")
    baseline_epoch = C.BASELINE_EPOCH
    if cfg:
        check("not a smoke run (train-config.json smoke = false)", not cfg.get("smoke"),
              "smoke run: evidence needs a real run", warn_only=smoke)
        if smoke and isinstance(cfg.get("baseline_epoch"), int):
            baseline_epoch = cfg["baseline_epoch"]
        missing = [k for k in C.CONFIG_REQUIRED if cfg.get(k) is None]
        check("train-config.json has every HOMEWORK field", not missing, f"missing {missing}" if missing else "")
        check("seed = int(sha256(nonce)[:8], 16) = 2232005753",
              cfg.get("seed") == C.SEED == C.seed_from_nonce(C.NONCE), str(cfg.get("seed")))
        check("tag / base_model / method", (cfg.get("tag"), cfg.get("base_model"), cfg.get("method"))
              == (C.TAG, C.BASE_MODEL, "finetune"), f"{cfg.get('tag')} {cfg.get('base_model')} {cfg.get('method')}")
        done = cfg.get("epochs_completed")
        check("epochs >= 10 and epochs_completed >= 10",
              C.is_number(done) and done >= C.MIN_EPOCHS and cfg.get("epochs", 0) >= C.MIN_EPOCHS,
              f"epochs={cfg.get('epochs')} completed={done}", warn_only=smoke)
        check("gpus is 1 or 2", cfg.get("gpus") in (1, 2), str(cfg.get("gpus")), warn_only=smoke)
        decision = {"epochs": C.DEFAULT_EPOCHS, "image_size": C.DEFAULT_IMGSZ, "batch_size": C.DEFAULT_BATCH,
                    "learning_rate": C.DEFAULT_LR0}
        off = {k: cfg.get(k) for k, v in decision.items() if cfg.get(k) != v}
        check("hyper-parameters as DECISION.md (50 / 960 / 16 / 0.001429)", not off,
              f"differs: {off} (allowed only for DECISION.md section 8 fallbacks)", warn_only=True)
        thr = cfg.get("conf_threshold")
        check("conf_threshold is one value 0.10-0.90 (2 dp)",
              C.is_number(thr) and 0.10 <= thr <= 0.90 and round(thr, 2) == thr, str(thr))
        check("selected_checkpoint chosen on validation (best.pt | last.pt)",
              cfg.get("selected_checkpoint") in ("best.pt", "last.pt"), str(cfg.get("selected_checkpoint")))
        check("Test Set not used", (cfg.get("data") or {}).get("test_used") is False)
    epochs_completed = int(cfg.get("epochs_completed") or 0)

    # ---- train-log.csv: one row per optimizer step
    card = load_json("model-card.json")
    rows = load_csv("train-log.csv", C.TRAIN_LOG_COLUMNS)
    last_step_of_epoch: dict[int, int] = {}
    if rows:
        bad_tag = sum(1 for r in rows if r["tag"] != C.TAG)
        bad_ts = sum(1 for r in rows if not C.TS_RE.match(r["ts_utc"]))
        steps = [int(r["step"]) for r in rows]
        epochs = [int(r["epoch"]) for r in rows]
        check("train-log.csv tag on every row", bad_tag == 0, f"{bad_tag} rows wrong")
        check("train-log.csv ts_utc UTC ISO 8601 ms, non-decreasing",
              bad_ts == 0 and [r["ts_utc"] for r in rows] == sorted(r["ts_utc"] for r in rows),
              f"{bad_ts} malformed")
        check("train-log.csv step = 1..N with no gap (every optimizer step)",
              steps == list(range(1, len(rows) + 1)), f"N={len(rows)}")
        check("train-log.csv rows = optimizer steps in model-card.json",
              card.get("optimizer_steps") == len(rows), f"{len(rows)} rows vs {card.get('optimizer_steps')}")
        check("train-log.csv covers every trained epoch",
              epochs == sorted(epochs) and set(epochs) == set(range(1, epochs_completed + 1)),
              f"epochs {min(epochs)}..{max(epochs)}, completed {epochs_completed}")
        losses = [float(r["train_loss"]) for r in rows]
        lrs = [float(r["lr"]) for r in rows]
        # lr >= 0, not > 0: warmup starts the weight group at 0 and the first step happens at iteration 0
        check("train-log.csv train_loss / lr finite (lr >= 0)",
              all(math.isfinite(v) for v in losses + lrs) and all(v >= 0 for v in lrs),
              f"loss {losses[0]:.3f} -> {losses[-1]:.3f}")
        mem = [int(r["gpu_mem_mb"]) for r in rows]
        check("train-log.csv gpu_mem_mb > 0 (trained on GPU)", all(m > 0 for m in mem),
              f"max {max(mem)} MB", warn_only=smoke)
        for r in rows:
            last_step_of_epoch[int(r["epoch"])] = int(r["step"])
        per_epoch = [epochs.count(e) for e in sorted(set(epochs))]
        report.append(("INFO", "train-log.csv", f"{len(rows)} steps, {min(per_epoch)}-{max(per_epoch)} per epoch"))

    # ---- val-log.csv: one row per epoch
    vrows = load_csv("val-log.csv", C.VAL_LOG_COLUMNS)
    if vrows:
        vep = [int(r["epoch"]) for r in vrows]
        check("val-log.csv one row per epoch 1..epochs_completed", vep == list(range(1, epochs_completed + 1)),
              f"{len(vrows)} rows, completed {epochs_completed}")
        check("val-log.csv tag / ts_utc", all(r["tag"] == C.TAG and C.TS_RE.match(r["ts_utc"]) for r in vrows))
        check("val-log.csv step = last optimizer step of that epoch",
              all(int(r["step"]) == last_step_of_epoch.get(int(r["epoch"])) for r in vrows))
        vals = [(float(r["val_loss"]), float(r["val_metric"])) for r in vrows]
        check("val-log.csv val_loss finite, val_metric (mAP50) in 0-1",
              all(math.isfinite(a) and math.isfinite(b) and 0.0 <= b <= 1.0 for a, b in vals))

    # ---- weights + model-card.json
    if card:
        missing = [k for k in C.CARD_REQUIRED if card.get(k) is None]
        check("model-card.json has every HOMEWORK field", not missing, f"missing {missing}" if missing else "")
        files = {f.get("name"): f for f in card.get("files") or []}
        check("model-card.json files = best.pt + baseline.pt", set(files) == {"best.pt", "baseline.pt"},
              str(sorted(files)))
        for name in ("best.pt", "baseline.pt"):
            path = results_dir / "weights" / name
            if not check(f"weights/{name} exists", path.is_file(), str(path)):
                continue
            entry = files.get(name, {})
            check(f"weights/{name} sha256 + bytes match model-card.json",
                  entry.get("sha256") == C.sha256_file(path) and entry.get("bytes") == path.stat().st_size)
        run_sha = card.get("run_checkpoints_sha256") or {}
        sel = cfg.get("selected_checkpoint")
        if run_sha and sel in run_sha and "best.pt" in files:
            check("released best.pt = selected run checkpoint", files["best.pt"].get("sha256") == run_sha[sel],
                  f"selected {sel}")
        best_epoch = card.get("best_epoch")
        check("best_epoch within trained epochs", C.is_number(best_epoch) and 1 <= best_epoch <= epochs_completed,
              str(best_epoch))
        baseline = results_dir / "weights" / "baseline.pt"
        name = f"baseline.pt = end of epoch {baseline_epoch} (train_results inside the file)"
        if baseline.is_file():
            try:
                hist = C.checkpoint_history(baseline)
            except ImportError:
                check(name, False, "torch not installed here; run verify on the training machine", warn_only=True)
            else:
                check(name, hist["result_epochs"] == list(range(1, baseline_epoch + 1)), str(hist["result_epochs"]))

    # ---- conf_sweep.csv: conf_threshold picked on Validation
    srows = load_csv("conf_sweep.csv", C.SWEEP_COLUMNS)
    if srows and cfg:
        ts_expected = [f"{k / 100:.2f}" for k in C.SWEEP_K]
        for ckpt in ("best.pt", "last.pt"):
            check(f"conf_sweep.csv {ckpt}: t = 0.10..0.90 step 0.01",
                  [r["t"] for r in srows if r["ckpt"] == ckpt] == ts_expected)
        sel_rows = [r for r in srows if r["ckpt"] == cfg.get("selected_checkpoint")]
        if sel_rows and C.is_number(cfg.get("conf_threshold")):
            at = [float(r["smoothed_sa"]) for r in sel_rows if r["t"] == f"{cfg['conf_threshold']:.2f}"]
            top = max(float(r["smoothed_sa"]) for r in sel_rows)
            check("conf_threshold = argmax smoothed status_agreement (Validation)",
                  bool(at) and abs(at[0] - top) <= 0.0005, f"at t: {at[0] if at else None}, max {top}")

    # ---- curves.png, data.yaml, split.json
    png = results_dir / "curves.png"
    check("curves.png is a PNG", png.is_file() and png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", str(png))
    check("data.yaml copied", (results_dir / "data.yaml").is_file())
    split_path = results_dir / "split.json"
    split = json.loads(split_path.read_text(encoding="utf-8")) if split_path.is_file() else {}
    counts = C.split_counts(split)
    check("split.json train 1547 / val 486", counts == C.EXPECTED_COUNTS, f"{counts} {split_path}",
          warn_only=smoke)
    if cfg:
        data = cfg.get("data") or {}
        check("split.json = the split train-config.json was trained on",
              split_path.is_file() and counts == {"train": data.get("train_images"), "val": data.get("val_images")}
              and data.get("split_sha256") == C.sha256_file(split_path),
              f"config {data.get('train_images')} / {data.get('val_images')}")

    # ---- val_predictions.jsonl (phase eval)
    if args.stage == "eval":
        vp = results_dir / "val_predictions.jsonl"
        if check("val_predictions.jsonl exists", vp.is_file(), str(vp)) and cfg and split:
            lines = C.read_jsonl(vp)
            ds_root = args.dataset.expanduser()
            truth_by_id: dict[str, dict[str, int]] | None = None
            if ds_root.is_dir():
                err = io.StringIO()
                try:  # image counts are judged by the split.json check above; here only sha256 + labels
                    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                        truth_by_id = {it["id"]: it["truth"] for it in C.load_val_items(
                            C.Dataset(ds_root), split_path, verify_train=False, smoke=True)}
                    check("truth cross-checked against labels (sha256 of every val image)", True,
                          f"{len(truth_by_id)} images under {ds_root}")
                except SystemExit:
                    check("truth cross-checked against labels (sha256 of every val image)", False,
                          err.getvalue().strip())
            else:
                check("truth cross-checked against labels (sha256 of every val image)", False,
                      f"{ds_root} not found", warn_only=True)
            if truth_by_id is None:
                truth_by_id = {e["id"]: next((ln["truth"] for ln in lines if ln.get("id") == e["id"]), {})
                               for e in split["val"]}
            problems = C.check_val_prediction_lines(lines, truth_by_id, cfg["conf_threshold"], cfg["image_size"])
            check(f"val_predictions.jsonl {len(truth_by_id)} ids x 2 models, schema, config on every answer",
                  not problems,
                  "; ".join(problems[:5]) + (f" ... (+{len(problems) - 5})" if len(problems) > 5 else ""))
            in_process = sum(1 for ln in lines if ln.get("x_upstream") == "in-process")
            check("val_predictions.jsonl went through NGINX (not --local)", in_process == 0,
                  f"{in_process} in-process lines", warn_only=smoke)
            if not problems:
                recomputed = C.val_metrics_from_lines(lines, truth_by_id)
                stored = load_json("val_metrics.json")
                same = all(stored.get(m, {}).get(k) == recomputed[m][k]
                           for m in ("baseline", "trained") for k in recomputed[m])
                check("val_metrics.json = recomputed from val_predictions.jsonl", same)
                report.append(("INFO", "validation status_agreement",
                               f"trained {recomputed['trained']['status_agreement']} · baseline "
                               f"{recomputed['baseline']['status_agreement']} · gap {recomputed['gap_points']}"))
                check("trained beats Baseline by >= 5.0 points on validation", recomputed["gap_points"] >= 5.0,
                      str(recomputed["gap_points"]), warn_only=True)

    width = max(len(name) for _, name, _ in report)
    for status, name, detail in report:
        print(f"{status:4}  {name:<{width}}  {detail}".rstrip())
    fails = sum(1 for s, _, _ in report if s == "FAIL")
    warns = sum(1 for s, _, _ in report if s == "WARN")
    print(f"verify --stage {args.stage}{' --smoke' if smoke else ''}: {fails} FAIL, {warns} WARN, "
          f"{sum(1 for s, _, _ in report if s == 'PASS')} PASS · {results_dir}")
    return 1 if fails else 0


# --------------------------------------------------------------------------- CLI
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p_train = sub.add_parser("train", help="phase train: fine-tune, baseline, conf selection")
    p_train.add_argument("--results", type=Path, default=C.default_results_dir(),
                         help="results/train directory (default ~/hw/results/train or $HW_RESULTS_DIR/train)")
    p_train.add_argument("--dataset", type=Path, default=C.DATASET_DEFAULT)
    p_train.add_argument("--split", type=Path, default=None, help="split.json (default: results dir, "
                         "then ai/train/results/train/split.json)")
    p_train.add_argument("--device", default="0")
    p_train.add_argument("--model", default=C.BASE_MODEL)
    p_train.add_argument("--epochs", type=int, default=C.DEFAULT_EPOCHS)
    p_train.add_argument("--imgsz", type=int, default=C.DEFAULT_IMGSZ)
    p_train.add_argument("--batch", type=int, default=C.DEFAULT_BATCH)
    p_train.add_argument("--lr0", type=float, default=C.DEFAULT_LR0)
    p_train.add_argument("--workers", type=int, default=8)
    p_train.add_argument("--cache", default="ram", choices=["ram", "disk", "False"])
    p_train.add_argument("--fraction", type=float, default=1.0, help="< 1.0 only with --smoke")
    p_train.add_argument("--time-budget-s", type=float, default=C.TIME_BUDGET_S)
    p_train.add_argument("--run-dir", type=Path, default=RUN_DIR_DEFAULT)
    p_train.add_argument("--serve-env", type=Path, default=None,
                         help="default ai/train/serve.env (results dir with --smoke)")
    p_train.add_argument("--smoke", action="store_true",
                         help="test run: allows CPU, < 10 epochs, fraction < 1, another baseline epoch")
    p_train.add_argument("--baseline-epoch", type=int, default=None,
                         help="--smoke only (default min(3, epochs - 1)); a real run always uses 3")
    p_train.add_argument("--overwrite", action="store_true")
    p_train.add_argument("--ignore-phase", action="store_true")
    p_train.set_defaults(func=cmd_train)

    sub.add_parser("val-predict", help="same as eval_val.py (phase eval: val_predictions.jsonl)",
                   add_help=False)

    p_smoke = sub.add_parser("smoke", help="CPU smoke test end to end on a small synthetic dataset")
    p_smoke.add_argument("--out", type=Path, default=HERE / "smoke",
                         help="folder for dataset, results, logs (default ai/train/smoke)")
    p_smoke.add_argument("--model", default=C.BASE_MODEL, help="yolo11s.pt (downloaded by Ultralytics if absent)")
    p_smoke.add_argument("--epochs", type=int, default=2)
    p_smoke.add_argument("--imgsz", type=int, default=160)
    p_smoke.add_argument("--batch", type=int, default=8)
    p_smoke.add_argument("--n-train", type=int, default=192, help="nbs 64: about n-train / 64 optimizer steps per epoch")
    p_smoke.add_argument("--n-val", type=int, default=48)
    p_smoke.add_argument("--overwrite", action="store_true", help="replace an earlier smoke folder")
    p_smoke.set_defaults(func=cmd_smoke)

    p_self = sub.add_parser("selftest", help="rule/metric/schema checks without GPU")
    p_self.set_defaults(func=cmd_selftest)

    p_verify = sub.add_parser("verify", help="check the done criteria on the files of a run (read-only)")
    p_verify.add_argument("--results", type=Path, default=C.default_results_dir())
    p_verify.add_argument("--dataset", type=Path, default=C.DATASET_DEFAULT,
                          help="to cross-check truth against the labels (skipped with a WARN if absent)")
    p_verify.add_argument("--stage", choices=["train", "eval"], default="eval",
                          help="train: after phase train · eval: also val_predictions.jsonl")
    p_verify.add_argument("--smoke", action="store_true",
                          help="smoke run: smoke flag, epochs < 10, gpus 0, gpu_mem 0, in-process val become WARN")
    p_verify.set_defaults(func=cmd_verify)

    p_curves = sub.add_parser("curves", help="re-draw curves.png from the CSV logs")
    p_curves.add_argument("--results", type=Path, default=C.default_results_dir())
    p_curves.set_defaults(func=cmd_curves)
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["val-predict"]:  # kept for the command already written on the board
        import eval_val

        return eval_val.main(argv[1:], prog="train.py val-predict")
    args = build_parser().parse_args(argv)
    if getattr(args, "cache", None) == "False":
        args.cache = False
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
