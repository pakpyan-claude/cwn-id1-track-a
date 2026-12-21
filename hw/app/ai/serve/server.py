"""FastAPI YOLO serving process with bounded micro-batching."""

from __future__ import annotations

import asyncio
import io
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError
from ultralytics import YOLO


MAX_BATCH = max(1, int(os.getenv("MAX_BATCH", "32")))
BATCH_WAIT_MS = max(0, int(os.getenv("BATCH_WAIT_MS", "5")))
IMGSZ = max(32, int(os.getenv("IMGSZ", "960")))
CONF_THRESHOLD = float(os.getenv("CONF_THRESHOLD", "0.25"))
MIN_BOX_CONFIDENCE = 0.10
MAX_IMAGE_BYTES = 5 * 1024 * 1024
DEVICE = os.getenv("YOLO_DEVICE", "0")
GPU_ID = int(os.getenv("GPU_ID", os.getenv("CUDA_VISIBLE_DEVICES", "0").split(",")[0]))
HERE = Path(__file__).resolve().parent
BEST_MODEL = Path(os.getenv("BEST_MODEL", str(HERE.parent / "train" / "runs" / "detect" / "train" / "weights" / "best.pt")))
BASELINE_MODEL = Path(os.getenv("BASELINE_MODEL", str(BEST_MODEL.with_name("baseline.pt"))))

if not 0.10 <= CONF_THRESHOLD <= 0.90:
    raise ValueError("CONF_THRESHOLD must be between 0.10 and 0.90")


@dataclass
class PredictionJob:
    image: np.ndarray
    model_name: str
    future: asyncio.Future[dict[str, Any]]


class MicroBatcher:
    def __init__(self) -> None:
        self.queue: asyncio.Queue[PredictionJob] = asyncio.Queue()
        self.models: dict[str, YOLO] = {}
        self.worker: asyncio.Task[None] | None = None

    def load_models(self) -> None:
        for name, path in (("trained", BEST_MODEL), ("baseline", BASELINE_MODEL)):
            if not path.is_file():
                raise RuntimeError(f"{name} model weights not found: {path}")
            model = YOLO(str(path))
            model.to(f"cuda:{DEVICE}" if DEVICE.isdigit() else DEVICE)
            self.models[name] = model

    async def start(self) -> None:
        await asyncio.to_thread(self.load_models)
        self.worker = asyncio.create_task(self._run(), name="yolo-microbatcher")

    async def stop(self) -> None:
        if self.worker is not None:
            self.worker.cancel()
            try:
                await self.worker
            except asyncio.CancelledError:
                pass

    async def predict(self, image: np.ndarray, model_name: str) -> dict[str, Any]:
        loop = asyncio.get_running_loop()
        future: asyncio.Future[dict[str, Any]] = loop.create_future()
        await self.queue.put(PredictionJob(image=image, model_name=model_name, future=future))
        return await future

    async def _run(self) -> None:
        while True:
            first = await self.queue.get()
            jobs = [first]
            deadline = asyncio.get_running_loop().time() + BATCH_WAIT_MS / 1000
            while len(jobs) < MAX_BATCH:
                remaining = deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    break
                try:
                    jobs.append(await asyncio.wait_for(self.queue.get(), timeout=remaining))
                except asyncio.TimeoutError:
                    break

            # A batch contains a single weights file. Keep jobs using the other
            # model queued so they can form their own batch on the next pass.
            selected_model = first.model_name
            selected = [job for job in jobs if job.model_name == selected_model]
            deferred = [job for job in jobs if job.model_name != selected_model]
            for job in deferred:
                self.queue.put_nowait(job)
            try:
                responses = await asyncio.to_thread(self._infer, selected_model, selected)
                for job, response in zip(selected, responses):
                    if not job.future.done():
                        job.future.set_result(response)
            except Exception as exc:
                for job in selected:
                    if not job.future.done():
                        job.future.set_exception(HTTPException(status_code=500, detail=f"inference failed: {exc}"))
            finally:
                for _ in jobs:
                    self.queue.task_done()

    def _infer(self, model_name: str, jobs: list[PredictionJob]) -> list[dict[str, Any]]:
        results = self.models[model_name].predict(
            source=[job.image for job in jobs],
            imgsz=IMGSZ,
            conf=MIN_BOX_CONFIDENCE,
            device=DEVICE,
            verbose=False,
            stream=False,
        )
        output: list[dict[str, Any]] = []
        for result in results:
            boxes: list[dict[str, Any]] = []
            if result.boxes is not None:
                for box in result.boxes:
                    confidence = float(box.conf.item())
                    if confidence < MIN_BOX_CONFIDENCE:
                        continue
                    class_id = int(box.cls.item())
                    class_name = result.names.get(class_id, str(class_id))
                    coords = [int(round(float(value))) for value in box.xyxy[0].tolist()]
                    boxes.append({"cls": class_name, "conf": round(confidence, 4), "xyxy": coords})
            output.append({
                "boxes": boxes,
                "conf_threshold": CONF_THRESHOLD,
                "imgsz": IMGSZ,
                "model": model_name,
            })
        if len(output) != len(jobs):
            raise RuntimeError("model returned a different number of results than inputs")
        return output


batcher = MicroBatcher()
app = FastAPI(title="CoolerCheck YOLO Serving", version="1.0")


@app.on_event("startup")
async def startup() -> None:
    await batcher.start()


@app.on_event("shutdown")
async def shutdown() -> None:
    await batcher.stop()


@app.get("/healthz")
async def healthz() -> dict[str, Any]:
    return {"status": "ok", "gpu": GPU_ID}


@app.post("/v1/predict")
async def predict(
    file: UploadFile = File(...),
    model: str = "trained",
) -> dict[str, Any]:
    if model not in ("trained", "baseline"):
        raise HTTPException(status_code=400, detail="model must be trained or baseline")
    content = await file.read(MAX_IMAGE_BYTES + 1)
    if not content or len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="image must be between 1 byte and 5 MiB")
    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.format not in ("JPEG", "PNG"):
                raise HTTPException(status_code=415, detail="only JPEG and PNG images are supported")
            # Ultralytics treats numpy arrays as BGR (OpenCV order), like the files train.py validates on
            bgr = np.ascontiguousarray(np.asarray(image.convert("RGB"))[:, :, ::-1])
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="invalid image") from exc
    return await batcher.predict(bgr, model)
