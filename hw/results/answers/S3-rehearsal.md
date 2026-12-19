# ซ้อมก่อนเช่าเครื่อง · CoolerCheck (แทร็ก A)

วันที่ 2026-12-19 · เครื่องเรา (Windows · RTX 3050 Ti 4 GB · ใช้ CPU) · venv แยก `torch 2.16 CPU · ultralytics 8.4 · fastapi`
ไม่ใช่หลักฐานของระยะ M/C: ใช้ dataset สังเคราะห์และภาพ validation สังเคราะห์แทนชุดวัดผลลับ

| ขั้นที่ซ้อม | คำสั่ง | ผล |
|---|---|---|
| เทรน + eval + verify | `python ai/train/train.py smoke --out <tmp> --model yolo11s.pt` | ผ่านทุกขั้นใน 50 วินาที · train 2 epoch (192/48 ภาพ) → `eval_val.py --local` → `verify --smoke` ผ่าน → `verify` (เต็ม) ล้มตามที่ควร · ได้ `train-log.csv` · `val-log.csv` · `curves.png` · `model-card.json` · `conf_sweep.csv` · `baseline.pt` · `best.pt` · `serve.env` |
| Serving | `uvicorn server:app` (CPU · น้ำหนักจาก smoke) | `/healthz` 200 · `/v1/predict?model=trained` คืนกล่องและ `conf_threshold` |
| loadgen c1 | `loadgen.py --config c1 --levels 1,4` (48 ภาพ) | N=1 p95 47 ms · N=4 p95 71 ms · error 0% · `summary.json` ตามรูปแบบ |
| NGINX | `nginx -t` ใน `nginx:1.27-alpine` ทั้ง c1 · c2 · c3 | ผ่านทั้ง 3 ไฟล์ |
| Failover | server 2 ตัว (8101 · 8201) หลัง NGINX c3 · `loadgen.py --config failover` หยุด 8201 ที่วินาที 30 | หยุดที่ 30.01 s · `nginx_error.log` มีบรรทัด upstream 8201 ล้มในวินาทีเดียวกัน · หลังหยุด traffic ไป 8101 ทั้งหมด · error 0/0/0 · pass |
| Dashboard | `dashboard/index.html?train=…&val=…` กับ CSV ของ smoke | กราฟ loss/val แสดงและรีเฟรชทุก 5 วินาที |

## บั๊กที่เจอและแก้แล้ว

1. **NGINX ฝั่ง GPU ไม่มีรูปแบบล็อกของโจทย์** — `nginx_c1/c2/c3.conf` ไม่มี `log_format hw` · `access_log` · `error_log` และตั้ง `client_max_body_size 5m` (โจทย์ 32m) → เพิ่มตามหัวข้อ "รูปแบบล็อก NGINX" (ป้าย `hw-1a-cy85i0` · ไฟล์ใน `/root/hw/results/serving/`)
2. **ไม่มีขั้น Failover (C4)** — `loadgen.py` มีตัวเลือก `failover` แต่ไม่มีโค้ด → เพิ่มโหมด failover: N_f จาก `summary.json` (c3 × 0.5) · 90 วินาทีไม่มี warm-up · `--stop-cmd` ที่วินาที 30 · นับ error ช่วง [0,30) [30,40) [40,90) ตามกติกา · เขียน `failover_timeline.json` และ `summary["failover"]`
3. **loadgen ยิงพร้อมกันได้ไม่เกิน ~32 คน** — `asyncio.to_thread` ใช้ thread pool เริ่มต้น `min(32, cpu+4)` · ขั้น 48–256 คนจะถูกบีบเงียบ ๆ ทำให้ความจุผิด → ตั้ง executor ให้เท่ากับขั้นสูงสุด
4. **`start_c3.sh` ฆ่าทุก process เมื่อกลุ่มใดตาย** — ใช้ `wait -n` แล้ว `exit` → trap ปิด GPU 0 ด้วยตอนทดสอบ Failover → เปลี่ยนเป็น `wait` · เพิ่ม `start_gpu1.sh` สำหรับเปิดกลุ่ม GPU 1 กลับหลังครบ 90 วินาที

## ยังซ้อมไม่ได้

- `prepare_data.py` กับ soda-bottles v4 จริง: ยังไม่มี `ROBOFLOW_API_KEY`
- เวลาเทรนจริงบน GPU 24 GB · micro-batching บน GPU · loadgen ระดับสูง: ต้องใช้เครื่องเช่า
