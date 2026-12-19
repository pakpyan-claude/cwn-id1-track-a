#!/usr/bin/env python3
"""Download soda-bottles v4 and prepare the documented train/validation split.

Requires ``ROBOFLOW_API_KEY`` in the environment and the ``roboflow`` Python
package. The downloaded test split is never opened or included in outputs.

    python ai/train/prepare_data.py [--dataset DIR] [--results DIR]

Outputs (M1, phase ``setup``): <results>/split.json and <results>/DATA-CARD.md, where
<results> defaults to the same folder train.py uses (~/hw/results/train or
$HW_RESULTS_DIR/train), plus ai/train/data.yaml (class ids for train.py).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Iterable


HERE = Path(__file__).resolve().parent
DATASET_DIR = HERE / "datasets" / "soda-bottles-4"


def default_results_dir() -> Path:
    """Same rule as common.default_results_dir(), so train.py finds split.json."""
    env = os.environ.get("HW_RESULTS_DIR")
    return (Path(env).expanduser() if env else Path("~/hw/results").expanduser()) / "train"
EXPECTED = {"train": 1547, "valid": 486}
CLASS_NAMES = ("coca-cola", "fanta", "sprite")


def image_files(directory: Path) -> list[Path]:
    return sorted(
        (p for p in directory.rglob("*") if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}),
        key=lambda p: p.as_posix(),
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def find_split_dirs(root: Path) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for split in EXPECTED:
        candidates = [p for p in root.rglob(split) if p.is_dir() and p.name == split]
        # Roboflow's standard export is root/{train,valid}/images. Also accept
        # the common nested `.../{train,valid}` form while requiring uniqueness.
        candidates = [p for p in candidates if (p / "images").is_dir() or image_files(p)]
        if len(candidates) != 1:
            raise RuntimeError(f"Expected one {split!r} directory under {root}, found {len(candidates)}")
        found[split] = candidates[0]
    return found


def labels_for(image: Path, split_dir: Path) -> Path:
    # YOLO exports generally mirror images/... as labels/...; some exports put
    # the label next to the image. Resolve locally without ever scanning test.
    images_root = split_dir / "images"
    if images_root.is_dir() and images_root in image.parents:
        relative = image.relative_to(images_root)
        label = split_dir / "labels" / relative.with_suffix(".txt")
        if label.is_file():
            return label
    label = image.with_suffix(".txt")
    return label if label.is_file() else Path()


def class_counts(images: Iterable[Path], split_dir: Path) -> Counter[int]:
    counts: Counter[int] = Counter()
    for image in images:
        label_path = labels_for(image, split_dir)
        if not label_path.is_file():
            raise RuntimeError(f"Missing YOLO label for image: {image}")
        for line_no, line in enumerate(label_path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                class_id = int(line.split()[0])
            except (ValueError, IndexError) as exc:
                raise RuntimeError(f"Invalid label {label_path}:{line_no}") from exc
            if not 0 <= class_id < len(CLASS_NAMES):
                raise RuntimeError(f"Unexpected class id {class_id} in {label_path}:{line_no}")
            counts[class_id] += 1
    return counts


def main() -> int:
    global DATASET_DIR
    parser = argparse.ArgumentParser(description="Download soda-bottles v4 and write split.json + DATA-CARD.md")
    parser.add_argument("--dataset", type=Path, default=DATASET_DIR)
    parser.add_argument("--results", type=Path, default=default_results_dir())
    args = parser.parse_args()
    DATASET_DIR = args.dataset.resolve()
    RESULTS_DIR = args.results.expanduser().resolve()
    api_key = os.environ.get("ROBOFLOW_API_KEY")
    if not api_key:
        raise SystemExit("ROBOFLOW_API_KEY is required in the environment")

    try:
        from roboflow import Roboflow
    except ImportError as exc:
        raise SystemExit("Install the Roboflow SDK first: python -m pip install roboflow") from exc

    DATASET_DIR.parent.mkdir(parents=True, exist_ok=True)
    if not DATASET_DIR.exists():
        project = Roboflow(api_key=api_key).workspace("roboflow-100").project("soda-bottles")
        project.version(4).download("yolov11", location=str(DATASET_DIR))

    split_dirs = find_split_dirs(DATASET_DIR)
    split_images: dict[str, list[Path]] = {}
    for split, directory in split_dirs.items():
        images = image_files(directory / "images") if (directory / "images").is_dir() else image_files(directory)
        if len(images) != EXPECTED[split]:
            raise RuntimeError(f"{split}: expected {EXPECTED[split]} images, found {len(images)}")
        split_images[split] = images

    # Record portable IDs relative to the dataset root and content hashes.
    records = {
        "train": [
            {"id": path.relative_to(DATASET_DIR).as_posix(), "sha256": sha256_file(path)}
            for path in split_images["train"]
        ],
        "val": [
            {"id": path.relative_to(DATASET_DIR).as_posix(), "sha256": sha256_file(path)}
            for path in split_images["valid"]
        ],
    }
    counts = {split: class_counts(split_images[split], split_dirs[split]) for split in EXPECTED}

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "split.json").write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    yaml_path = (DATASET_DIR / "data.yaml").resolve().as_posix()
    data_yaml = (
        f"path: {DATASET_DIR.resolve().as_posix()}\n"
        f"train: {split_dirs['train'].relative_to(DATASET_DIR).as_posix()}/images\n"
        f"val: {split_dirs['valid'].relative_to(DATASET_DIR).as_posix()}/images\n"
        "names:\n"
        + "".join(f"  {index}: {name}\n" for index, name in enumerate(CLASS_NAMES))
    )
    del yaml_path
    (HERE / "data.yaml").write_text(data_yaml, encoding="utf-8")

    rows = [
        "# DATA-CARD · soda-bottles v4",
        "",
        "Roboflow Universe `roboflow-100/soda-bottles`, version 4, YOLOv11 export. Licensed CC BY 4.0.",
        "Only train (1,547 images) and validation (486 images) are included. The test split is not used.",
        "Counts below are labeled object instances per class, not image counts.",
        "",
        "| Split | Images | coca-cola | fanta | sprite | Objects total |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for split in ("train", "valid"):
        class_total = sum(counts[split].values())
        rows.append(
            f"| {split} | {len(split_images[split])} | "
            + " | ".join(str(counts[split][i]) for i in range(len(CLASS_NAMES)))
            + f" | {class_total} |"
        )
    rows.extend(["", "Class IDs: `0=coca-cola`, `1=fanta`, `2=sprite`.", ""])
    (RESULTS_DIR / "DATA-CARD.md").write_text("\n".join(rows), encoding="utf-8")
    print(f"Prepared {EXPECTED['train']} train and {EXPECTED['valid']} validation images.")
    print(f"Wrote {RESULTS_DIR / 'split.json'}, {RESULTS_DIR / 'DATA-CARD.md'}, and {HERE / 'data.yaml'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
