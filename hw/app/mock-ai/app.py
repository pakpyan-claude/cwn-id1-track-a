import os
import re
import asyncio

import psycopg
from fastapi import FastAPI, File, HTTPException, UploadFile

app = FastAPI()

_COUNTS = re.compile(r"^a(\d+)_f(\d+)_s(\d+)")
_CLASSES = (("coca-cola", "cola"), ("fanta", "fanta"), ("sprite", "sprite"))


def fail2_attempt(filename: str) -> int:
    """Atomically count filename attempts in the shared PostgreSQL table."""
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is required for shared fail2 accounting")
    with psycopg.connect(database_url) as connection:
        row = connection.execute(
            """INSERT INTO mock_attempts (filename, attempts) VALUES (%s, 1)
               ON CONFLICT (filename) DO UPDATE
               SET attempts = mock_attempts.attempts + 1
               RETURNING attempts""",
            (filename,),
        ).fetchone()
        return row[0]


@app.get("/healthz")
def healthz():
    return {"status": "ok", "gpu": 0}


@app.post("/v1/predict")
async def predict(file: UploadFile = File(...)):
    filename = file.filename or ""
    delay_ms = max(0, int(os.environ.get("MOCK_DELAY_MS", "200")))
    if delay_ms:
        await asyncio.sleep(delay_ms / 1000)

    if "poison" in filename.lower():
        raise HTTPException(status_code=500, detail="poison filename")
    if "fail2" in filename.lower() and fail2_attempt(filename) <= 2:
        raise HTTPException(status_code=500, detail="simulated transient failure")

    match = _COUNTS.match(filename)
    counts = tuple(map(int, match.groups())) if match else (8, 8, 8)
    boxes = []
    for (class_name, _), count in zip(_CLASSES, counts):
        for _ in range(count):
            boxes.append({"cls": class_name, "conf": 0.9, "xyxy": [0, 0, 1, 1]})
    return {
        "boxes": boxes,
        "conf_threshold": 0.25,
        "imgsz": 960,
        "model": "trained",
    }
