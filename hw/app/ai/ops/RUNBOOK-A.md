# RUNBOOK · แทร็ก A CoolerCheck บนเครื่องเช่า 2 GPU

ลำดับคำสั่งตั้งแต่เช่าเครื่องจนลบเครื่อง ใช้คู่กับ README "ระบบหลักฐาน" · ป้ายเครื่อง `hw-1a-cy85i0` · nonce `cy85i013nsye`

ไฟล์ลับทั้งหมดอยู่นอก repo ใน `D:\AI Coding\cwn-id1-kit\` (`track-a\.env` = `GH_EVIDENCE_TOKEN` · `vast_state.json` · `devtoolSSH`) · `ROBOFLOW_API_KEY` และ `VAST_API_KEY` อยู่ใน `.env` ของคอร์ส · ค่าลับส่งเข้าเครื่องเช่าทาง stdin เท่านั้น ไม่เขียนลงไฟล์ใน repo

## ตัวแปรบนเครื่องเรา (Git Bash)

```bash
cd "/d/AI Coding/cwn-id1-track-a/hw/app"
KIT="/d/AI Coding/cwn-id1-kit"; CENV="/d/AI Coding/Teaching_CWN2026/03_week03/01_VastAi_Skill/.env"
PY=/c/Users/Admin/AppData/Local/Programs/Python/Python313/python.exe
val() { grep -m1 "^$1=" "$2" | cut -d= -f2- | tr -d '\r'; }     # อ่านค่าโดยไม่แสดง
# หลังเช่า: IID=<instance id> H=<ssh host> P=<ssh port> RATE=<$/h>
SSH="ssh -i $KIT/devtoolSSH -p $P -o StrictHostKeyChecking=accept-new root@$H"
SCP="scp -i $KIT/devtoolSSH -P $P"
```

## 0 · เช่าเครื่อง (เริ่มเสียเงิน)

```bash
$PY ai/ops/rent.py search --max-dph 0.7          # เลือก RTX 3090 / A5000 2x24GB, rel >= 0.99
$PY ai/ops/rent.py create <offer_id> --label hw-1a-cy85i0 --disk 60
$PY ai/ops/rent.py wait <IID>                    # running + ssh_host/ssh_port (เกิน 15 นาที = destroy แล้วเลือกใหม่)
```

## 1 · recorder เป็นงานแรก (phase `setup`)

```bash
$SCP "$KIT/track-a/recorder.py" "$KIT/track-a/hidden_eval_p10_coolercheck.zip" ai/ops/remote_a.sh root@$H:~/
val GH_EVIDENCE_TOKEN "$KIT/track-a/.env" | $SSH "bash ~/remote_a.sh recorder $IID"   # ส่ง instance id ให้ recorder ด้วย
```

```bash
$PY ai/ops/rent.py show $IID --out /tmp/vast_instance_start.json      # ลบ extra_env jupyter_token onstart ssh_key แล้ว
$SCP /tmp/vast_instance_start.json root@$H:~/evidence/evidence/live/
```

## 2 · setup

```bash
# remote_a.sh ถูกคัดลอกขึ้นไปแล้วในข้อ 1
val ROBOFLOW_API_KEY "$CENV" | $SSH 'bash ~/remote_a.sh setup'      # ต้องเห็น "True 2" และ split.json 1547/486
$SSH 'bash ~/remote_a.sh feed '$IID' '$RATE
```

เปิดอีก 2 แท็บบนเครื่องเรา:
```bash
ssh -i "$KIT/devtoolSSH" -p $P -N -L 8090:127.0.0.1:8090 root@$H          # แท็บ tunnel
$PY ai/ops/timelapse.py --state "$KIT/vast_state.json" --ssh-host $H --ssh-port $P --ssh-key "$KIT/devtoolSSH"
```
timelapse จับภาพเฉพาะตอน phase เป็น `train` / `eval` · ตรวจว่า log ขึ้น `scp ok` ทุกภาพ

## 3 · train (≤ 60 นาที · train.py หยุดเองที่ 45 นาที)

```bash
$SSH 'echo train > ~/hw/PHASE && cd ~/hw/app && setsid nohup python3 ai/train/train.py train --device 0 < /dev/null > ~/train.log 2>&1 &'
$SSH 'tail -3 ~/train.log; tail -2 ~/hw/results/train/train-log.csv'      # ดูเป็นระยะ
$SSH 'cd ~/hw/app && python3 ai/train/train.py verify --stage train'     # หลังจบ ต้อง PASS
```
weights ถูกเขียนที่ `~/hw/results/train/weights/{best.pt,baseline.pt}` (K5)

## 4 · eval (≤ 60 นาที)

```bash
AIK=$(openssl rand -hex 24); printf 'AI_API_KEY=%s\n' "$AIK" > "$KIT/track-a/ai_api_key.env"
$SSH 'echo eval > ~/hw/PHASE'
echo "$AIK" | $SSH 'bash ~/remote_a.sh serve c3'                           # healthz 200
echo "$AIK" | $SSH 'read -r AI_API_KEY; export AI_API_KEY; cd ~/hw/app && python3 ai/train/eval_val.py --endpoint http://127.0.0.1:8080'
echo "$AIK" | $SSH 'read -r AI_API_KEY; export AI_API_KEY; cd ~/hw/app && python3 ai/train/eval_hidden.py --hidden ~/hidden_eval'
$SSH 'cd ~/hw/app && python3 ai/train/train.py verify'
```
จากนั้นหยุด timelapse (Ctrl-C) แล้วทำวิดีโอบนเครื่องเช่า:
```bash
$SSH 'cd ~/evidence/evidence/live/timelapse && for k in train eval; do ffmpeg -y -loglevel error -framerate 1 -i frames/${k}_%04d.jpg -vf scale=1280:-2 -c:v libx264 -crf 28 -preset slow -pix_fmt yuv420p $k.mp4; done; ls -la'
```

## 5 · serve · C1 (เว็บบนเครื่องเรา AI_MODE=gpu)

```bash
$SSH 'echo serve > ~/hw/PHASE'
ssh -i "$KIT/devtoolSSH" -p $P -N -L 18080:127.0.0.1:8080 root@$H         # แท็บ tunnel ที่ 2
```
แก้ `hw/app/.env` (gitignored): `AI_MODE=gpu` · `AI_BASE_URL=http://host.docker.internal:18080` · `AI_API_KEY=<ค่าใน ai_api_key.env>` · `VAST_INSTANCE_ID=$IID` · `GIT_COMMIT=$(git rev-parse --short HEAD)` แล้ว `docker compose up -d --build`

```bash
$PY ai/ops/webops.py gif --path /telemetry --seconds 20 --out ../evidence/gif/gpu-e2e.gif &   # อัดระหว่างส่ง
$PY ai/ops/webops.py e2e --hidden "$KIT/track-a/hidden_eval" --out ../results/deploy/E2E.md # ต้องเห็นทั้ง GPU 0 และ GPU 1
```

## 6 · load (c1 → c2 → c3)

```bash
$SSH 'echo load > ~/hw/PHASE'
for c in c1 c2 c3; do
  echo "$AIK" | $SSH "bash ~/remote_a.sh serve $c"
  echo "$AIK" | $SSH "read -r AI_API_KEY; export AI_API_KEY; cd ~/hw && python3 app/ai/loadgen/loadgen.py --config $c --nonce cy85i013nsye --manifest ~/hidden_eval/manifest.csv --images ~/hidden_eval"
done
```
ระหว่าง c3: `webops.py trickle --seconds 90` + `webops.py gif --seconds 20 --out ../evidence/gif/gpu-load.gif`

## 7 · failover

```bash
$SSH 'echo failover > ~/hw/PHASE'
echo "$AIK" | $SSH "bash ~/remote_a.sh serve c3"
echo "$AIK" | $SSH "read -r AI_API_KEY; export AI_API_KEY; cd ~/hw && python3 app/ai/loadgen/loadgen.py --config failover --nonce cy85i013nsye --manifest ~/hidden_eval/manifest.csv --images ~/hidden_eval --restart-cmd 'bash ~/hw/app/ai/serve/start_gpu1.sh'"
```
ระหว่างนั้น `webops.py trickle --seconds 100` และเริ่ม `webops.py gif --seconds 20 --out ../evidence/gif/gpu-failover.gif` ที่วินาที 25

## 8 · teardown (ตามขั้นที่ 7 ของ README)

```bash
$SSH 'echo teardown > ~/hw/PHASE'
$PY ai/ops/rent.py show $IID --out /tmp/vast_instance_end.json && $SCP /tmp/vast_instance_end.json root@$H:~/evidence/evidence/live/
$SCP -r root@$H:~/hw/results ./_results_from_rental        # ห้ามแก้ไฟล์ใด ๆ หลังจากนี้
$SSH 'kill $(pgrep -f recorder.py); sleep 30; tail -2 ~/recorder.log'   # ต้องเห็น final_push=ok (ห้าม kill -9)
$PY ai/ops/rent.py destroy $IID && $PY ai/ops/rent.py list > instances_empty.txt
```
แล้วทำ `vast_backcheck.mp4` ภายใน 60 นาที · `vast_billing.csv` หลัง 1–24 ชั่วโมง · push ไฟล์ปิดงานขึ้น `evidence-live` · ลบ token `hw-evidence-1a`

## รูปแบบการส่งค่าลับ

ทุกขั้นที่ต้องใช้ค่าลับ ให้คัดลอก `remote_a.sh` ขึ้นเครื่องก่อน (`$SCP ai/ops/remote_a.sh root@$H:~/`) แล้วส่งค่าลับเป็น stdin บรรทัดเดียว:
```bash
val GH_EVIDENCE_TOKEN "$KIT/track-a/.env" | $SSH "bash ~/remote_a.sh recorder $IID"
val ROBOFLOW_API_KEY "$CENV"              | $SSH "bash ~/remote_a.sh setup"
echo "$AIK"                               | $SSH "bash ~/remote_a.sh serve c3"
```
ค่าจะไม่ปรากฏบนหน้าจอ ไม่อยู่ในประวัติคำสั่ง และไม่ถูกเขียนลงไฟล์บนเครื่องเช่า (ยกเว้น `/etc/nginx/api_key.conf` ที่อยู่นอก repo และ token ใน remote URL ของ `~/evidence` ตามที่ README กำหนด)
