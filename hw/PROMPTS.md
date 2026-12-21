# PROMPTS · CoolerCheck (แทร็ก A ข้อ 10)

พรอมต์ที่ใช้จริงในแต่ละขั้น · คำตอบของ AI เก็บใน `hw/results/answers/` · เครื่องมือ: Claude Code (Claude Opus 5.5)

## ระยะ A · Requirement และ Design

### A0 · สรุปงานจากโจทย์

```text
อ่านโฟลเดอร์ 05_Final_Homework แล้วสรุปเป็นขั้นตอนงานที่ต้องทำ ในแต่ละ step
โดยผู้สอบ สุ่มข้อสอบ แทร็ก A + B ได้หัวข้อเป็น
ID: 1
แทร็ก A : 10 CoolerCheck
แทร็ก B : 2 VoiceOfCustomer
```

คำตอบ: [results/answers/A0-overview.md](results/answers/A0-overview.md)

### A1–A4 · เอกสารระยะ A

```text
เริ่ม Step 1
```

บริบทที่ให้ AI ใช้: บทสัมภาษณ์ลูกค้า (หัวข้อ 1.1) · กติกา R1–R4 · ตัวชี้วัด · SLO ในไฟล์โจทย์ข้อ 10 · กติกากลาง G1–G12 · ข้อกำหนดของเว็บเพื่อการตรวจ · เกณฑ์คะแนน A1–A4 ในโจทย์กลาง

ผลลัพธ์: `docs/USER-STORIES.md` · `docs/REQUIREMENTS.md` · `docs/DESIGN.md` · `docs/TEST-DATA.md` · `docs/BUGS-SECRET.md` · บันทึกคำตอบ [results/answers/A1-A4.md](results/answers/A1-A4.md)

## ระยะ B · Planning และ Build

### B1–B2 · แตกบล็อก · DAG · Gantt · What-if

```text
เริ่ม Step 2
```

บริบทที่ให้ AI ใช้: สกิล `dag-planner` (กติกาแตกบล็อก · ตารางสกิล · ฟิลด์ของ `blocks.json`) · `docs/DESIGN.md` · ข้อกำหนด "วิธีสร้าง" และเกณฑ์ B1–B2 ในโจทย์กลาง · บัญชีที่มี Claude 2 + Codex 1

คำสั่งที่รัน (สคริปต์ `dag-planner/scripts/dagplan.py` บนเครื่องเรา โควตาเป็นค่าสมมติ):

```bash
dagplan.py dag coolercheck --blocks hw/plan/blocks.json
dagplan.py plan coolercheck --accounts yolo1:80,yolo2:80,cyolo1:80
dagplan.py plan coolercheck-whatif --accounts yolo1:80,yolo2:0,cyolo1:80
dagplan.py plan coolercheck-fix --accounts yolo1:80,yolo2:0,cyolo1:80    # B08 เปลี่ยนเป็น yolo
```

ผลลัพธ์: `plan/blocks.json` · `plan/PLAN.md` · `plan/dag.png` · `plan/gantt-plan.png` · `plan/gantt-whatif.png` · `plan/gantt-whatif-fix.png`

### B3 · ให้ทีม agent สร้างโค้ดจริง

```text
แทร็ก A ก่อน
```

บริบทที่ให้ AI ใช้: `plan/blocks.json` · `docs/` · `spec/PROBLEM.md` · `spec/HOMEWORK.md` (คัดลอกเข้า `/workspace/plans/coolercheck/` ใน container `multi-account`) · สกิล `dag-planner` และ `agent-team`

คำสั่งที่รัน (ใน container):

```bash
team.py check --json && team.py quota --json
dagplan.py plan coolercheck            # โควตาจริง
dagplan.py export coolercheck
dagplan.py run coolercheck --detach    # รอบ 1: ok 9
# แก้ B02 (image → cyolo วาดด้วย Pillow) และเกณฑ์ done ของ B10 แล้ว export ใหม่
team.py run graph.json --resume 20261218-225208-kstw   # รอบ 2: ok 14/14
dagplan.py report coolercheck
```

ตรวจซ้ำบนเครื่องเรา: `docker compose up -d --build` · `api-smoke.mjs` 73/73 · `node --test web/lib/rules.test.mts` 19/19

ผลลัพธ์: `app/` · `agent-team/` (board.md · state.json · ledger.jsonl) · `plan/REPORT.md` · `plan/gantt-actual.png` · `plan/compare.png` · `plan/blocks.run1.json`

## ซ้อมก่อนเช่าเครื่อง (Step 3)

```text
เริ่ม Step 3
```

บริบทที่ให้ AI ใช้: checklist ข้อ "ซ้อมเทรน 1 epoch, eval, loadgen, dashboard กับ mock หรือข้อมูลชุดเล็ก" · หัวข้อ "การวัด Serving" · "รูปแบบล็อก NGINX" · "รูปแบบของไฟล์ผล" ในโจทย์กลาง

ผลและบั๊กที่แก้: `results/answers/S3-rehearsal.md`

## Step 5 prep · เครื่องมือบนเครื่องเช่า (ก่อนเช่า)

พรอมต์: "เตรียมเลย" (ตอบคำถาม "ให้เตรียมสคริปต์ timelapse และขั้นตอนบนเครื่องเช่าของแทร็ก A ก่อนเช่าเลยไหม")

ผล: `hw/app/ai/ops/` — `rent.py` (Vast.ai API: search · create · wait · show ลบค่าลับ · destroy) · `remote_a.sh` (recorder → setup → serve c1/c2/c3 → feed · ค่าลับผ่าน stdin) · `feed.py` (nvidia-smi + ไฟล์ผล ให้ dashboard ผ่าน tunnel) · `timelapse.py` (จับ dashboard ทุก 20 วินาที เบลออีเมล/ยอดเงิน/API key แล้ว scp ทันที) · `webops.py` (C1 E2E · trickle · GIF /telemetry) · `RUNBOOK-A.md` · และ `ai/train/eval_hidden.py` (C2 ชุดลับ 200 ภาพตาม ORDER) · ทดสอบบนเครื่องเรา: timelapse กับ feed จำลอง · E2E และ GIF กับเว็บโหมด mock

## Step 5–6 · ระยะ M และ C บนเครื่องที่เช่า

```text
เช่าเลย
```

```text
เทรนถึงไหนแล้ว
```

```text
ทำ eval ต่อเลย
```

```text
รับทราบ ทำต่อได้เลย
```

บริบทที่ให้ AI ใช้: `app/ai/ops/RUNBOOK-A.md` · หัวข้อ "ระบบหลักฐาน" "การวัดคุณภาพบนชุดวัดผลลับ" "การวัด Serving" ของโจทย์กลาง · ไฟล์โจทย์ 10 หัวข้อ 3 · 6 · 8 · ผู้สอบเป็นผู้ยืนยันก่อนเช่าเครื่องและก่อนแต่ละช่วงที่ใช้เครดิต

ผล: `results/train/` · `results/quality/` · `results/serving/` · `results/deploy/E2E.md` · `evidence/gif/gpu-*.gif` · คำตอบ `results/answers/M1-M4.md` · `results/answers/C1-C5.md`

## Step 6 หลังคืนเครื่อง · COMPARE และ SERVING (M4 · C5)

```text
เขียนคำตอบใน results/answers ต่อเลย
```

AI เขียน `results/train/COMPARE.md` และ `results/serving/SERVING.md` บนเครื่องเรา (ไม่ได้อยู่ใน heartbeat จึงไม่กระทบกติกา sha256) · คำนวณตัวชี้วัด Validation ซ้ำด้วยสคริปต์แยก · ตรวจภาพชุดวัดผลลับด้วยตาจากภาพที่วาดกรอบของโมเดลที่เทรน · อ้างการใช้ GPU จาก `heartbeat.jsonl`

## Step 7 · ระยะ D (โหมดจำลอง)

```text
ระหว่างรอ เริ่ม Phase D ทำ Playwright tests
```

```text
ติดตั้ง playwright-cli แล้วทำ D1 ต่อเลย
```

```text
Go to D3 first
```

```text
แก้ F1 กับ F4 ต่อเลย การแก้จะไม่ผิดกฏอะไรของอาจารย์ใช่ไหม
```

D3 ใช้ Codex บัญชี `cyolo1` ผ่านสกิล `cyolo` · พรอมต์ที่ส่งให้ผู้ตรวจอยู่ใน `test/evidence/plan-review/prompt.txt`

ผล: `test/` ทั้งโฟลเดอร์ · `evidence/gif/TC-*.gif` · คำตอบ `results/answers/D1-D5.md`

## Step 8 · ปิดงาน

```text
ระหว่างรอ เขียน cost.md กับเตรียม Release ไว้ก่อน
```

```text
Yes, after 13:57
```

ผล: ไฟล์ปิดงานบน `evidence-live` (`instances_empty.txt` · `vast_backcheck.mp4` · `vast_billing.csv`) · `results/cost.md` · คำตอบ `results/answers/E1.md`
