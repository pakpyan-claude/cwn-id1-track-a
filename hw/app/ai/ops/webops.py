#!/usr/bin/env python3
"""Web side of phase C on the LOCAL machine (web in AI_MODE=gpu, NGINX reached via ssh tunnel).

  python ai/ops/webops.py e2e --hidden <dir> --out hw/results/deploy/E2E.md
      C1: logs in as staff1, sends the first 10 images of ORDER as ONE batch through the web,
      waits until every item is DONE, writes E2E.md (id, request_id, x_upstream, status)
  python ai/ops/webops.py trickle --hidden <dir> --seconds 120 [--every 2]
      keeps sending 1-image batches so the /telemetry counters move during `load` / `failover`
  python ai/ops/webops.py gif --path /telemetry --seconds 20 --out evidence/gif/gpu-load.gif
      records the page (logged in as admin1: /telemetry is the admin page) with Playwright, then ffmpeg -> GIF 10 fps 960 px
      (<= 20 s, <= 3 MB: lowers the colours if bigger)

The test account (staff1 / Hw-test-pass) comes from web/db/schema.sql (seed data).
"""

from __future__ import annotations

import argparse
import hashlib
import http.cookiejar
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

NONCE = "cy85i013nsye"
USER, PASSWORD = "staff1", "Hw-test-pass"


class Web:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def req(self, method: str, path: str, body: bytes | None = None, ctype: str | None = None) -> dict:
        r = urllib.request.Request(self.base + path, data=body, method=method,
                                   headers={"Accept": "application/json", **({"Content-Type": ctype} if ctype else {})})
        with self.opener.open(r, timeout=60) as resp:
            return json.loads(resp.read() or b"{}")

    def login(self) -> None:
        self.req("POST", "/api/auth/login", json.dumps({"username": USER, "password": PASSWORD}).encode(),
                 "application/json")

    def batch(self, files: list[Path]) -> dict:
        boundary = f"----hw{uuid.uuid4().hex}"
        parts = []
        for f in files:
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{f.name}"\r\n'
                         f"Content-Type: image/jpeg\r\n\r\n".encode() + f.read_bytes() + b"\r\n")
        body = b"".join(parts) + f"--{boundary}--\r\n".encode()
        return self.req("POST", "/api/batches", body, f"multipart/form-data; boundary={boundary}")


def ordered_files(hidden: Path) -> list[Path]:
    import csv

    with (hidden / "manifest.csv").open(newline="", encoding="utf-8") as fh:
        ids = [r["id"].strip() for r in csv.DictReader(fh)]
    ids.sort(key=lambda i: hashlib.sha256(f"{NONCE}:{i}".encode()).hexdigest())
    out = []
    for i in ids:
        p = hidden / i
        out.append(p if p.is_file() else next(hidden.glob(f"{i}.*")))
    return out


def cmd_e2e(a) -> int:
    web = Web(a.base)
    web.login()
    files = ordered_files(a.hidden)[:10]
    created = web.batch(files)
    bid = created.get("batchId")
    print(f"batch {bid}: {len(files)} items sent", flush=True)
    t0 = time.time()
    while True:
        res = web.req("GET", f"/api/results?batch={bid}")
        items = res.get("items", [])
        if items and res.get("allFinal"):
            break
        if time.time() - t0 > a.timeout:
            sys.exit(f"not all DONE after {a.timeout} s")
        time.sleep(2)
    by_name = {it["filename"]: it for it in items}
    rows = ["# E2E · C1 (AI_MODE=gpu)", "",
            f"เวลา UTC: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} · batch {bid} · "
            f"10 รายการแรกของ `ORDER` ส่งผ่านเว็บ http://127.0.0.1:3430 → NGINX บนเครื่องที่เช่า", "",
            "| # | id | request_id | x_upstream | สถานะ |", "|---|---|---|---|---|"]
    groups = set()
    for n, f in enumerate(files, 1):
        it = by_name.get(f.name, {})
        up = it.get("upstream") or ""
        groups |= {"GPU 0" if ":81" in u else "GPU 1" if ":82" in u else "?" for u in up.split(",") if u}
        rows.append(f"| {n} | `{f.stem}` | `{it.get('requestId')}` | `{up}` | {it.get('status')} |")
    rows += ["", f"กลุ่ม GPU ที่ตอบ: {', '.join(sorted(groups))}", ""]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text("\n".join(rows), encoding="utf-8")
    print("\n".join(rows))
    return 0 if {"GPU 0", "GPU 1"} <= groups else 1


def cmd_trickle(a) -> int:
    web = Web(a.base)
    web.login()
    files = ordered_files(a.hidden)
    end = time.time() + a.seconds
    n = 0
    while time.time() < end:
        try:
            web.batch([files[n % len(files)]])
        except Exception as exc:  # keep going: failover makes some calls slow
            print(f"batch failed: {exc}", flush=True)
        n += 1
        time.sleep(a.every)
    print(f"{n} one-image batches sent")
    return 0


def cmd_gif(a) -> int:
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory() as tmp:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, channel="chromium")
            ctx = browser.new_context(viewport={"width": 1280, "height": 720})
            page = ctx.new_page()
            page.goto(a.base + "/login")
            page.request.post(a.base + "/api/auth/login", data={"username": a.user, "password": PASSWORD})
            vctx = browser.new_context(viewport={"width": 1280, "height": 720}, storage_state=ctx.storage_state(),
                                       record_video_dir=tmp, record_video_size={"width": 1280, "height": 720})
            vpage = vctx.new_page()
            vpage.goto(a.base + a.path, wait_until="domcontentloaded")
            vpage.wait_for_timeout(int(a.seconds * 1000))
            video = vpage.video.path()
            vctx.close()
            browser.close()
        a.out.parent.mkdir(parents=True, exist_ok=True)
        for colors in (128, 64, 32):
            vf = (f"fps=10,scale=960:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors={colors}[p];"
                  f"[s1][p]paletteuse")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-t", str(min(a.seconds, 20)),
                            "-vf", vf, str(a.out)], check=True)
            if a.out.stat().st_size <= 3 * 1024 * 1024:
                break
    print(f"wrote {a.out} ({a.out.stat().st_size // 1024} KB)")
    return 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="phase C web helpers")
    p.add_argument("--base", default="http://127.0.0.1:3430")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("e2e"); e.add_argument("--hidden", type=Path, required=True)
    e.add_argument("--out", type=Path, required=True); e.add_argument("--timeout", type=float, default=300)
    t = sub.add_parser("trickle"); t.add_argument("--hidden", type=Path, required=True)
    t.add_argument("--seconds", type=float, default=120); t.add_argument("--every", type=float, default=2)
    g = sub.add_parser("gif"); g.add_argument("--path", default="/telemetry")
    g.add_argument("--seconds", type=float, default=20); g.add_argument("--out", type=Path, required=True)
    g.add_argument("--user", default="admin1", help="/telemetry is the admin page (G12)")
    a = p.parse_args()
    return {"e2e": cmd_e2e, "trickle": cmd_trickle, "gif": cmd_gif}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
