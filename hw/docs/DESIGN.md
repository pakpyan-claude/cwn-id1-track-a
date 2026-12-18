# Design · CoolerCheck (แทร็ก A ข้อ 10)

อ้างอิง: [REQUIREMENTS.md](REQUIREMENTS.md) · ป้ายเครื่อง `hw-1a-cy85i0` · nonce `cy85i013nsye`

ระบบมี 2 ฝั่งที่คุยกันด้วย HTTP โดยตรง ไม่มีโบรกเกอร์ข้อความ: **เครื่องเรา** (เว็บ · PostgreSQL · Dispatcher) กับ **เครื่องเช่า 1 โหนด × 2 GPU** (NGINX · โมเดล YOLO11s ที่เทรนเอง) · เครื่องเช่าเรียกกลับมาหาเครื่องเราไม่ได้ Dispatcher จึงเป็นฝ่ายเรียก NGINX เสมอ · **กติกา R1–R4 คิดที่เว็บ** ฝั่ง GPU ส่งกลับเฉพาะกรอบที่ตรวจพบ

## 1. Architecture

```mermaid
flowchart LR
  subgraph local["เครื่องเรา (docker compose)"]
    B["เบราว์เซอร์<br/>staff · reviewer · admin"] -->|HTTP :3430| W["web<br/>Next.js"]
    W <-->|SQL| DB[("db<br/>PostgreSQL<br/>Outbox")]
    D["Dispatcher<br/>(worker ใน web)"] <-->|FOR UPDATE SKIP LOCKED| DB
  end
  subgraph mock["โหมดจำลอง (เครื่องเรา)"]
    NM["nginx<br/>least_conn :8080"] --> M0["mock-ai-0"]
    NM --> M1["mock-ai-1"]
  end
  subgraph gpu["โหมด GPU · เครื่องเช่า 2 GPU"]
    NG["NGINX least_conn :8080<br/>ตรวจ API key · Failover"]
    NG --> G0["GPU 0<br/>FastAPI 8101–8104"]
    NG --> G1["GPU 1<br/>FastAPI 8201–8204"]
  end
  D -->|"POST /v1/predict<br/>Bearer AI_API_KEY"| NM
  D -->|"POST /v1/predict<br/>Bearer AI_API_KEY"| NG
```

| ส่วน | ทำงานที่ | เทคโนโลยี | หน้าที่ |
|---|---|---|---|
| `web` | เครื่องเรา พอร์ต 3430 | Next.js (App Router) · Node 20 | หน้าจอทั้งหมด · ตรวจสิทธิ์ · ตรวจ G1–G3 · G6 · คิดสถานะ R1–R4 · G7 · รายงาน · `/telemetry` · API ทดสอบ |
| Dispatcher | process เดียวกับ `web` (worker 4 ตัวในลูปพื้นหลัง) | Node · `pg` | หยิบรายการตาม G4 → เรียก NGINX → บันทึกผล · ลองซ้ำตาม G5 |
| `db` | เครื่องเรา | PostgreSQL 16 | บัญชี · รายการ · ผล · ประวัติการแก้ · Outbox · สถานะ Dispatcher |
| `nginx` (โหมดจำลอง) | เครื่องเรา | nginx 1.27 | `least_conn` + Failover · log format `hw` เขียนที่ `hw/app/logs/nginx_access.log` |
| `mock-ai-0` · `mock-ai-1` | เครื่องเรา | Python FastAPI | ตอบจากชื่อไฟล์ตามรูปแบบจำลอง · `poison` · `fail2` |
| NGINX (โหมด GPU) | เครื่องเช่า พอร์ต 8080 | nginx ≥ 1.18 (`apt install nginx`) | ตรวจ API key · `least_conn` · `proxy_next_upstream error timeout non_idempotent` · `max_fails=1 fail_timeout=10s` · log ที่ `~/hw/results/serving/` |
| โมเดล | GPU 0: 8101–8104 (`CUDA_VISIBLE_DEVICES=0`) · GPU 1: 8201–8204 (`CUDA_VISIBLE_DEVICES=1`) | FastAPI + Ultralytics · Micro-batching (`MAX_BATCH=32` รอ 5 ms) | ตรวจขวด 3 คลาสด้วย `best.pt` หรือ `baseline.pt` |

## 2. ER Diagram

```mermaid
erDiagram
  USERS ||--o{ BATCHES : submits
  BATCHES ||--|{ ITEMS : contains
  ITEMS ||--o{ OVERRIDES : "has history"
  USERS ||--o{ OVERRIDES : makes
  USERS {
    int id PK
    text username UK
    text password_hash
    text role "staff | reviewer | admin"
    text unit "U1 | U2 | null"
  }
  BATCHES {
    int id PK
    int user_id FK
    text unit
    bool urgent
    timestamptz created_at
  }
  ITEMS {
    bigint id PK
    int batch_id FK
    int item_no "1..30"
    text filename
    bytea image
    text unit
    bool urgent
    text state "QUEUED | PROCESSING | DONE"
    text status "OK | WARN | ALERT | INVALID | ERROR"
    text original_status
    int seq "first pick, global"
    int attempts "0..3"
    text upstream
    text request_id
    jsonb raw
    int cola
    int fanta
    int sprite
    text last_error
    timestamptz created_at
    timestamptz finished_at
  }
  OVERRIDES {
    bigint id PK
    bigint item_id FK
    text old_status
    text new_status
    text reason
    int reviewer_id FK
    timestamptz created_at
  }
  DISPATCHER_STATE {
    int id PK "always 1"
    bool paused
    int next_seq
    int urgent_streak
  }
  UPSTREAM_STATS {
    text upstream PK
    int count
    text last_result "ok | fail"
    timestamptz last_ok_at
    timestamptz last_fail_at
  }
```

ดัชนีหลัก: `items (state, urgent, created_at, id)` สำหรับหยิบงาน · `items (unit, created_at DESC)` สำหรับ `/results` · `items ((created_at AT TIME ZONE 'Asia/Bangkok')::date, unit)` สำหรับรายงาน

## 3. Sequence Diagram (ชุดปกติ 1 ชุด)

```mermaid
sequenceDiagram
  actor U as พนักงานขาย
  participant W as web
  participant DB as PostgreSQL
  participant D as Dispatcher
  participant N as NGINX :8080
  participant G as upstream GPU 0 / GPU 1
  U->>W: POST /api/batches (ไฟล์ 1–30 ภาพ, urgent)
  W->>W: ตรวจสิทธิ์ · G1 · G2 · G3
  W->>DB: BEGIN · pg_advisory_xact_lock · นับ P (G6)
  alt P + n > 200 และไม่ด่วน
    W-->>U: 429 + Retry-After
  else ผ่าน
    W->>DB: INSERT batch + items (QUEUED) · COMMIT
    W-->>U: 201 รับแล้ว
  end
  loop worker 4 ตัว จนคิวว่าง
    D->>DB: เลือกรายการถัดไปตาม G4 · ตั้ง PROCESSING · seq
    loop attempt 1..3 (G5)
      D->>N: POST /v1/predict + Bearer key (timeout 60 s)
      N->>G: least_conn
      G-->>N: 200 boxes
      N-->>D: 200 + X-Upstream + X-Request-Id
    end
    D->>DB: บันทึก raw · นับ 3 ยี่ห้อ · คิด R1–R4 + G7 · DONE
  end
  U->>W: GET /results
  W->>DB: SELECT ตามสิทธิ์ (หน่วยงาน)
  W-->>U: result-row พร้อม data-status
```

## 4. State Diagram ของรายการ

```mermaid
stateDiagram-v2
  [*] --> QUEUED: ชุดผ่าน G1–G3 · G6
  QUEUED --> PROCESSING: Dispatcher หยิบ (ให้ seq ครั้งแรก)
  PROCESSING --> PROCESSING: ไม่สำเร็จ และ attempts < 3
  PROCESSING --> OK: สำเร็จ · R1–R4 + G7
  PROCESSING --> WARN: สำเร็จ · R1–R4 + G7
  PROCESSING --> ALERT: สำเร็จ · R1–R4 + G7
  PROCESSING --> INVALID: สำเร็จ · R4
  PROCESSING --> ERROR: ไม่สำเร็จครบ 3 ครั้ง
  OK --> WARN: reviewer แก้ผล (G8)
  WARN --> OK: reviewer แก้ผล (G8)
  ALERT --> OK: reviewer แก้ผล (G8)
  INVALID --> ALERT: reviewer แก้ผล (G8)
  ERROR --> [*]: ผู้ส่งงานส่งภาพใหม่เป็นรายการใหม่
  OK --> [*]
  WARN --> [*]
  ALERT --> [*]
  INVALID --> [*]
```

การแก้ผลเปลี่ยนได้ระหว่างสถานะสุดท้าย `OK` · `WARN` · `ALERT` · `INVALID` ทุกคู่ (ภาพแสดงบางเส้นเพื่อให้อ่านง่าย) · `original_status` เก็บสถานะที่ระบบให้ครั้งแรกและไม่เปลี่ยนอีก · `ERROR` แก้ไม่ได้ ให้ส่งภาพใหม่

## 5. API contract ระหว่าง Dispatcher กับ NGINX

ใช้ contract เดียวกันทั้ง `mock-ai-*` และโมเดลบน GPU · NGINX ไม่แก้ body

### คำขอ

```http
POST /v1/predict?model=trained HTTP/1.1
Host: <AI_BASE_URL>
Authorization: Bearer <AI_API_KEY>
Content-Type: multipart/form-data; boundary=...

file=<ไบต์ของภาพ JPG หรือ PNG ไม่เกิน 5 MB> ; filename="a9_f7_s5.jpg"
```

| ส่วน | ค่า |
|---|---|
| `model` (query) | `trained` (ค่าตั้งต้น ใช้ `best.pt`) หรือ `baseline` (ใช้ `baseline.pt`) · ใช้ตอนวัดชุดลับและ validation |
| `file` | ภาพต้นฉบับ ไม่ย่อก่อนส่ง · ฝั่ง AI ย่อเป็น `imgsz` เอง |
| `Authorization` | ต้องตรงกับ key ใน `api_key.conf` ที่ `include` เข้า `nginx.conf` (ไม่ commit) · ไม่ตรงหรือไม่มี → NGINX ตอบ **401** โดยไม่ส่งต่อ upstream |
| timeout ฝั่ง Dispatcher | 60 วินาทีต่อครั้ง |

### คำตอบสำเร็จ (200)

```json
{
  "boxes": [
    {"cls": "coca-cola", "conf": 0.9134, "xyxy": [412, 120, 498, 388]},
    {"cls": "sprite", "conf": 0.2210, "xyxy": [1500, 610, 1580, 860]}
  ],
  "conf_threshold": 0.25,
  "imgsz": 960,
  "model": "trained"
}
```

| ช่อง | ความหมาย |
|---|---|
| `boxes` | **ทุกกรอบที่ `conf` ≥ 0.10** · `cls` เป็น `coca-cola` · `fanta` · `sprite` · `conf` ทศนิยม 4 ตำแหน่ง · `xyxy` เป็นพิกเซลของภาพต้นฉบับ 1920 × 1080 |
| `conf_threshold` | ค่าเดียวที่เลือกจาก validation และใช้ตลอด (0.10–0.90) · ค่าข้างบนเป็นตัวอย่าง |
| `imgsz` | ขนาดภาพที่โมเดลใช้ · ค่าข้างบนเป็นตัวอย่าง |

header ที่ NGINX แนบ: `X-Upstream: 127.0.0.1:8201` (มีหลายค่าคั่นด้วยจุลภาคเมื่อ NGINX ลองซ้ำ) · `X-Request-Id: <32 ตัวอักษรฐาน 16>` · Dispatcher บันทึกทั้งสองค่าตามที่ได้รับ ไม่สร้างเอง

### การแปลงเป็น `answer` (ที่เว็บ)

```text
cola   = จำนวนกรอบ cls = "coca-cola" และ conf ≥ conf_threshold
fanta  = จำนวนกรอบ cls = "fanta"     และ conf ≥ conf_threshold
sprite = จำนวนกรอบ cls = "sprite"    และ conf ≥ conf_threshold
```

### คำตอบไม่สำเร็จ

| กรณี | ผล |
|---|---|
| 401 (key ผิด) · 5xx · 502/504 จาก NGINX · เชื่อมต่อไม่ได้ · เกิน 60 วินาที · body แปลงเป็น JSON ไม่ได้ | นับเป็น attempt ที่ล้มเหลวตาม G5 |
| `GET /healthz` | upstream ตอบ `{"status":"ok","gpu":0}` · ใช้ตรวจก่อนเปิดรับงาน |

### mock-ai

สร้างกรอบจากชื่อไฟล์ `a<cola>_f<fanta>_s<sprite>` (regex `^a(\d+)_f(\d+)_s(\d+)`): สร้าง `cola` กรอบคลาส `coca-cola` ที่ `conf` 0.9000 ฯลฯ · ชื่อแบบอื่นใช้ `a8_f8_s8` · รอ `MOCK_DELAY_MS` · `poison` ในชื่อ → 500 ทุกครั้ง · `fail2` ในชื่อ → 500 ใน 2 ครั้งแรกของชื่อนั้น (นับใน memory ของ mock ทั้งสองตัวรวมกันผ่านตาราง `mock_attempts` ใน db) แล้วตอบปกติ

## 6. การออกแบบ Outbox และ Dispatcher (G3 · G4 · G5 · G6)

### G3 · งานด่วน (ที่ API ส่งชุด)

- `urgent = true` และจำนวนภาพ > 5 → 400 `"ชุดด่วนมีได้ไม่เกิน 5 ภาพ"` ก่อนเขียนฐานข้อมูล
- ทุกรายการในชุดได้ `urgent` เดียวกัน · แสดงเป็น `data-urgent="true"`

### G6 · เพดาน 429 (ที่ API ส่งชุด)

```sql
BEGIN;
SELECT pg_advisory_xact_lock(6006);                -- ทุกการส่งชุดเข้าคิวทีละชุด กันนับซ้อน
SELECT count(*) FROM items WHERE urgent = false AND state IN ('QUEUED','PROCESSING');  -- P
-- ชุดปกติ: ถ้า P + n > 200 → ROLLBACK แล้วตอบ 429
--   Retry-After = max(60, ceil((P + n - 200) / 8.0) * 60)
-- ชุดด่วน: ข้ามการตรวจนี้
INSERT INTO batches ...; INSERT INTO items ... state = 'QUEUED';
COMMIT;
```

การตรวจ G1 · G2 · G3 ทำก่อน G6 · ปฏิเสธด้วยกติกาใดก็ไม่มีแถวใดถูกบันทึก

### G4 · ลำดับด่วน 4 : ปกติ 1 (Dispatcher)

worker 4 ตัวเรียกฟังก์ชันหยิบงานเดียวกัน · การเลือกทำใน transaction ที่ล็อกแถว `dispatcher_state` จึงเกิดทีละครั้งและ `seq` เรียงตามลำดับการหยิบจริง

```sql
BEGIN;
SELECT paused, next_seq, urgent_streak FROM dispatcher_state WHERE id = 1 FOR UPDATE;
-- paused = true → COMMIT แล้วรอ 200 ms
-- has_urgent = EXISTS (urgent QUEUED) · has_normal = EXISTS (ปกติ QUEUED)
-- เลือกกลุ่ม:
--   has_urgent และ (urgent_streak < 4 หรือ ไม่มี has_normal) → ด่วน  · urgent_streak += 1
--   ไม่เช่นนั้น ถ้า has_normal                               → ปกติ · urgent_streak = 0
SELECT id FROM items WHERE state = 'QUEUED' AND urgent = :group
 ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED;
UPDATE items SET state = 'PROCESSING', seq = :next_seq WHERE id = :id;
UPDATE dispatcher_state SET next_seq = next_seq + 1, urgent_streak = :streak WHERE id = 1;
COMMIT;
```

- `seq` ให้เฉพาะครั้งแรกที่หยิบ เริ่มที่ 1 · `POST /api/test/reset` ตั้ง `next_seq = 1` · `urgent_streak = 0` · `paused = false`
- ตัวอย่าง: หยุด Dispatcher → ส่งปกติ 10 · ด่วน 5 + 5 → เปิด → ลำดับ `seq` คือ ด่วน 4 · ปกติ 1 · ด่วน 4 · ปกติ 1 · ด่วน 2 · ปกติ 8 → ด่วนทุกรายการถูกหยิบก่อนปกติรายการที่ 3

### G5 · ลองซ้ำ 3 ครั้ง (Dispatcher)

- worker ที่หยิบรายการถือรายการนั้นไว้ในสถานะ `PROCESSING` ตลอดทุก attempt (รายการยังนับใน P ของ G6)
- แต่ละ attempt: `attempts += 1` บันทึกลงฐานข้อมูลก่อนส่ง → เรียก NGINX ด้วย `AbortController` 60 วินาที
- สำเร็จ (200 และ JSON ถูกรูปแบบ) → บันทึกผลและสถานะ · ไม่สำเร็จและ `attempts < 3` → รอ 500 ms แล้วส่งใหม่ · ไม่สำเร็จและ `attempts = 3` → `status = 'ERROR'` `state = 'DONE'` · ไม่มี attempt ที่ 4
- ผู้ส่งงานส่งภาพที่ `ERROR` ใหม่ได้ โดยสร้างเป็นรายการใหม่ในชุดใหม่
- ผลแต่ละครั้งอัปเดต `upstream_stats` ของ upstream ที่อยู่ใน `X-Upstream` (หรือ `"unknown"` เมื่อไม่มี header)

## 7. ข้อกำหนดของเว็บเพื่อการตรวจ

### 7.1 การเปิดระบบ

```bash
cd hw/app
cp .env.example .env
docker compose up -d --build
```

- `GET http://127.0.0.1:3430/api/health` ตอบ 200 `{"status":"ok"}` ภายใน 600 วินาที โดยไม่ต้องแก้ไฟล์ใด (web รอ db พร้อม แล้วรัน migration และ seed บัญชีเอง)
- `.env.example`: `AI_MODE=mock` · `ENABLE_TEST_API=1` · `TEST_KEY=hw-test-key` · `BUG_MODE=0` · `MOCK_DELAY_MS=200` · `STUDENT_TAG=hw-1a-cy85i0` · `AI_BASE_URL=http://nginx:8080` · `AI_API_KEY=mock-key`
- service ใน `docker-compose.yml`: `web` · `db` · `nginx` · `mock-ai-0` · `mock-ai-1`
- `nginx` โหมดจำลองใช้ `least_conn` + Failover และ log format `hw` เขียนที่ `hw/app/logs/nginx_access.log` (mount ออกนอก container)
- ชุด 30 ภาพได้สถานะสุดท้ายครบภายใน 60 วินาที (worker 4 ตัว × 200 ms ต่อภาพ ≈ 2 วินาที)

### 7.2 บัญชีทดสอบ

รหัสผ่านทุกบัญชี `Hw-test-pass` (seed เฉพาะโหมดจำลอง)

| ชื่อผู้ใช้ | บทบาท | หน่วยงาน |
|---|---|---|
| `staff1` | ผู้ส่งงาน (พนักงานขายเขตเหนือ) | `U1` |
| `staff2` | ผู้ส่งงาน (พนักงานขายเขตใต้) | `U2` |
| `reviewer1` | ผู้ตรวจทาน (หัวหน้าเขตขาย) | ทุกหน่วยงาน |
| `admin1` | ผู้ดูแลระบบ (เจ้าหน้าที่ไอที) | — |

### 7.3 ตัวประมวลผลจำลองและ API สำหรับทดสอบ

- `mock-ai-0` · `mock-ai-1` ใช้ contract ในหัวข้อ 5 · ผลมาจากชื่อไฟล์ตามรูปแบบจำลอง · มีข้อความต่อท้ายได้ เช่น `a9_f7_s5_a.jpg` · ใช้เวลา `MOCK_DELAY_MS` ต่อภาพ
- `poison` → 500 ทุกครั้ง · `fail2` → 500 ใน 2 ครั้งแรกแล้วตอบปกติครั้งที่ 3
- API ทดสอบ (เปิดเมื่อ `ENABLE_TEST_API=1` · ต้องมี `X-Test-Key: hw-test-key` ไม่ตรง → 403)

| API | ผล |
|---|---|
| `POST /api/test/reset` | ลบ items · batches · overrides · upstream_stats · mock_attempts คงบัญชี · `paused = false` · `next_seq = 1` · `urgent_streak = 0` |
| `POST /api/test/dispatcher` body `{"paused": true}` หรือ `{"paused": false}` | หยุดหรือเปิด Dispatcher |

### 7.4 หน้าเว็บและ data-testid

| หน้า | เส้นทาง | `data-testid` |
|---|---|---|
| เข้าสู่ระบบ | `/login` | `login-username` · `login-password` · `login-submit` · `login-error` |
| ส่งงาน | `/submit` | `submit-files` (`<input type=file multiple accept=".jpg,.jpeg,.png">`) · `submit-urgent` · `submit-send` · `submit-error` |
| ผล | `/results` | `result-row` · ปุ่ม `override-open` (เฉพาะ reviewer) |
| แก้ผล | กล่องโต้ตอบ | `override-status` · `override-reason` · `override-submit` · `override-error` |
| รายงานรายวัน | `/report` | `report-date` · `report-row` · `report-export-csv` |
| สถานะระบบ | `/telemetry` | `telemetry-pending` · `upstream-row` |
| ทุกหน้า | — | `build-stamp`: `STUDENT_TAG` · `AI_MODE` · commit สั้น · เวลา UTC · (โหมด GPU) instance id |

| องค์ประกอบ | แอตทริบิวต์ |
|---|---|
| `result-row` | `data-item` (ชื่อไฟล์) · `data-unit` · `data-urgent` · `data-status` · `data-original-status` · `data-seq` · `data-attempts` · `data-upstream` · `data-request-id` · แสดง `cola` · `fanta` · `sprite` · T |
| `report-row` | `data-unit` · `data-ok-rate` · `data-alert` (`red`/`none`) · `data-total` · `data-n-ok` · `data-n-warn` · `data-n-alert` · `data-n-invalid` · `data-n-error` |
| `upstream-row` | `data-upstream` · `data-state` (`up`/`down`) · `data-count` |

- `/results` ไม่แบ่งหน้า (≥ 300 แถว) รายการใหม่อยู่บน · หน้าโหลดผลใหม่ทุก 1 วินาทีจนรายการในหน้าได้สถานะสุดท้ายครบ
- `/report` เปิดมาเป็นวันนี้ตามเวลา Asia/Bangkok · `total` = OK + WARN + ALERT + INVALID + ERROR
- `upstream-row` `down` เมื่อคำขอล่าสุดไป upstream นั้นล้มเหลว หรือไม่มีคำตอบจาก upstream นั้นใน 30 วินาทีล่าสุดขณะที่ upstream อื่นมี
- คำขอที่ถูกปฏิเสธแสดงข้อความใน `submit-error` หรือ `override-error` และไม่บันทึกรายการใดในชุด · G6 ตอบ 429 พร้อม `Retry-After` ที่ API ส่งชุด
- ผู้ใช้ที่ไม่มีสิทธิ์ถูกพากลับ `/login` (หน้าเว็บ) หรือได้ 403 (API)

### 7.5 สิ่งที่ชุดทดสอบของผู้สอนตรวจ (V1–V17) และวิธีรองรับ

| รหัส | ตรวจ | รองรับด้วย |
|---|---|---|
| V1 | health · ล็อกอิน 4 บัญชี · รหัสผิด · รายการปกติได้ `OK` | FR-01 · FR-18 · ไฟล์ชื่ออื่น → `a8_f8_s8` → `OK` |
| V2–V5 | R1–R4 ที่ค่าขอบ 3 จุด | BR-R1–R4 · ลำดับการคิดสถานะใน REQUIREMENTS |
| V6 | G7 | ลำดับ `INVALID` > `ALERT` > `WARN` > `OK` |
| V7 | G1 · G2 | ตรวจที่ API ส่งชุดก่อนเขียนฐานข้อมูล |
| V8 | G3 · `data-urgent` | หัวข้อ 6 G3 |
| V9 | G4 | หัวข้อ 6 G4 (`dispatcher_state` + `urgent_streak`) |
| V10 | G5 | หัวข้อ 6 G5 · mock `fail2` / `poison` |
| V11 | G6 | หัวข้อ 6 G6 (advisory lock) |
| V12 | G8 | API แก้ผลตรวจบทบาทและความยาวเหตุผล · ตาราง `overrides` |
| V13 | G9 · G10 · G11 | คิดอัตราด้วยจำนวนเต็ม: `floor((2000 × ok + den) ÷ (2 × den)) ÷ 10` |
| V14 | G12 | middleware ตรวจบทบาททุกหน้าและทุก API |
| V15 | กระจาย 2 upstream | NGINX `least_conn` + worker 4 ตัว |
| V16 | `docker compose stop mock-ai-1` | `max_fails=1 fail_timeout=10s` · `proxy_next_upstream error timeout non_idempotent` + G5 |
| V17 | `BUG_MODE=1` ผิด ≥ 3 กติกา | [BUGS-SECRET.md](BUGS-SECRET.md) |
