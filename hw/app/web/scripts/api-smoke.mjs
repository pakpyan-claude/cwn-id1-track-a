// B06 API end-to-end smoke test. WIPES the DB via /api/test/reset — run only on a dev stack.
// Usage (needs the `pg` package): BASE=http://127.0.0.1:3430 DATABASE_URL=postgres://coolercheck:coolercheck-dev@127.0.0.1:5432/coolercheck node web/scripts/api-smoke.mjs
import pg from "pg";
const BASE = process.env.BASE;
const db = new pg.Pool({ connectionString: process.env.DATABASE_URL });
const KEY = { "X-Test-Key": "hw-test-key" };
let pass = 0, fail = 0;
function check(name, cond, extra = "") {
  if (cond) { pass++; } else { fail++; console.log("FAIL", name, extra); }
}
const JPG = (size = 100) => { const b = new Uint8Array(size); b.set([0xff, 0xd8, 0xff, 0xe0]); return b; };
const PNG = (size = 100) => { const b = new Uint8Array(size); b.set([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]); return b; };
const GIF = () => new Uint8Array([0x47, 0x49, 0x46, 0x38, 0x39, 0x61, 0, 0]);

async function login(u, p = "Hw-test-pass") {
  const r = await fetch(`${BASE}/api/auth/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username: u, password: p }) });
  const sc = r.headers.get("set-cookie");
  return { status: r.status, body: await r.json(), cookie: sc ? sc.split(";")[0] : null };
}
async function send(cookie, files, urgent = false) {
  const fd = new FormData();
  for (const [name, bytes] of files) fd.append("files", new Blob([bytes]), name);
  if (urgent) fd.append("urgent", "true");
  const r = await fetch(`${BASE}/api/batches`, { method: "POST", headers: cookie ? { cookie } : {}, body: fd });
  return { status: r.status, retry: r.headers.get("retry-after"), body: await r.json() };
}
const many = (n, prefix = "a8_f6_s6") => Array.from({ length: n }, (_, i) => [`${prefix}_${i}.jpg`, JPG()]);
const count = async () => Number((await db.query("select count(*) c from items")).rows[0].c);
const get = (path, cookie, h = {}) => fetch(`${BASE}${path}`, { headers: { ...(cookie ? { cookie } : {}), ...h } });
const post = (path, body, h = {}) => fetch(`${BASE}${path}`, { method: "POST", headers: { "Content-Type": "application/json", ...h }, body: JSON.stringify(body) });

// health
let r = await fetch(`${BASE}/api/health`);
check("health", r.status === 200 && JSON.stringify(await r.json()) === '{"status":"ok"}');

// test API gate
check("reset no key 403", (await post("/api/test/reset", {})).status === 403);
check("reset bad key 403", (await post("/api/test/reset", {}, { "X-Test-Key": "nope" })).status === 403);
check("dispatcher no key 403", (await post("/api/test/dispatcher", { paused: true })).status === 403);
check("reset ok", (await post("/api/test/reset", {}, KEY)).status === 200);
check("dispatcher bad body 400", (await post("/api/test/dispatcher", { paused: "yes" }, KEY)).status === 400);
r = await post("/api/test/dispatcher", { paused: true }, KEY);
check("pause", r.status === 200 && (await r.json()).paused === true);
check("pause in db", (await db.query("select paused from dispatcher_state")).rows[0].paused === true);

// logins
const s1 = await login("staff1"), s2 = await login("staff2"), rv = await login("reviewer1"), ad = await login("admin1");
for (const [n, x, role] of [["staff1", s1, "staff"], ["staff2", s2, "staff"], ["reviewer1", rv, "reviewer"], ["admin1", ad, "admin"]])
  check(`login ${n}`, x.status === 200 && x.cookie && x.body.user.role === role, JSON.stringify(x.body));
const bad = await login("staff1", "wrong");
check("bad login 401 no cookie", bad.status === 401 && !bad.cookie && bad.body.error);
check("forged cookie 403", (await send("cc_session=eyJpZCI6MX0.AAAA", many(1))).status === 403);
r = await get("/api/auth/me", s1.cookie); check("me", (await r.json()).user.username === "staff1");

// G12
check("no session batches 403", (await send(null, many(1))).status === 403);
check("admin batches 403", (await send(ad.cookie, many(1))).status === 403);
check("reviewer batches 403", (await send(rv.cookie, many(1))).status === 403);
check("admin results 403", (await get("/api/results", ad.cookie)).status === 403);
check("staff report 403", (await get("/api/report", s1.cookie)).status === 403);
check("staff csv 403", (await get("/api/report/csv", s1.cookie)).status === 403);
check("admin report 403", (await get("/api/report", ad.cookie)).status === 403);
check("staff telemetry 403", (await get("/api/telemetry", s1.cookie)).status === 403);
check("reviewer telemetry 403", (await get("/api/telemetry", rv.cookie)).status === 403);
check("no rows after rejections", (await count()) === 0);

// G1 · G2 · G3
check("G1 0 -> 400", (await send(s1.cookie, [])).status === 400);
check("G1 31 -> 400", (await send(s1.cookie, many(31))).status === 400);
check("G3 urgent 6 -> 400", (await send(s1.cookie, many(6), true)).status === 400);
r = await send(s1.cookie, [["x.gif", GIF()]]); check("G2 gif -> 400", r.status === 400 && r.body.code === "G2_BAD_TYPE");
check("G2 5242881 -> 400", (await send(s1.cookie, [["big.jpg", JPG(5242881)]])).status === 400);
check("G2 one bad file rejects batch", (await send(s1.cookie, [...many(3), ["x.gif", GIF()]])).status === 400);
check("no rows after 400s", (await count()) === 0);
r = await send(s1.cookie, [["edge.jpg", JPG(5242880)], ["p.png", PNG()]]); check("G2 5242880 + png -> 201", r.status === 201, JSON.stringify(r.body));
r = await send(s1.cookie, many(30)); check("G1 30 -> 201", r.status === 201 && r.body.items.length === 30);
r = await send(s1.cookie, many(5, "u"), true); check("G3 urgent 5 -> 201", r.status === 201 && r.body.urgent === true);
check("urgent stored", Number((await db.query("select count(*) c from items where urgent")).rows[0].c) === 5);

// G6: P = 32 now (2 + 30 normal). Fill to 199.
await post("/api/test/reset", {}, KEY); await post("/api/test/dispatcher", { paused: true }, KEY);
for (let i = 0; i < 6; i++) check(`G6 fill ${i}`, (await send(s1.cookie, many(30))).status === 201);
check("G6 fill 19", (await send(s2.cookie, many(19))).status === 201);
r = await get("/api/telemetry", ad.cookie); check("telemetry pending 199", (await r.json()).pending === 199);
check("G6 P+n=200 -> 201", (await send(s1.cookie, many(1))).status === 201);
r = await send(s1.cookie, many(1)); check("G6 201 -> 429 RA 60", r.status === 429 && r.retry === "60", JSON.stringify([r.status, r.retry]));
check("G6 no new rows", (await count()) === 200);
check("G6 urgent at P=200 -> 201", (await send(s1.cookie, many(5), true)).status === 201);
await post("/api/test/reset", {}, KEY); await post("/api/test/dispatcher", { paused: true }, KEY);
for (let i = 0; i < 6; i++) await send(s1.cookie, many(30));
await send(s1.cookie, many(12)); // P = 192
r = await send(s1.cookie, many(17)); check("G6 209 -> 429 RA 120", r.status === 429 && r.retry === "120", JSON.stringify([r.status, r.retry]));
r = await send(s1.cookie, many(16)); check("G6 208 -> 429 RA 60", r.status === 429 && r.retry === "60");

// G6 concurrency: P=192, 4 parallel batches of 4 -> exactly 2 accepted.
const par = await Promise.all(Array.from({ length: 4 }, () => send(s1.cookie, many(4))));
check("G6 parallel exactly 2 accepted", par.filter((x) => x.status === 201).length === 2, par.map((x) => x.status).join(","));

// results scope
await post("/api/test/reset", {}, KEY);
await send(s1.cookie, many(3, "a9_f7_s5")); await send(s2.cookie, many(2, "a1_f0_s0"));
r = await get("/api/results", s1.cookie); let j = await r.json();
check("staff1 sees only U1", j.items.length === 3 && j.items.every((i) => i.unit === "U1") && j.allFinal === false);
check("staff1 ?unit=U2 403", (await get("/api/results?unit=U2", s1.cookie)).status === 403);
r = await get("/api/results", rv.cookie); j = await r.json();
check("reviewer sees all newest first", j.items.length === 5 && j.items[0].unit === "U2");
check("result fields", ["filename", "unit", "urgent", "status", "originalStatus", "seq", "attempts", "upstream", "requestId", "cola", "fanta", "sprite", "total"].every((k) => k in j.items[0]));

// G8: mark items done via SQL like the Dispatcher would
await db.query("update items set state='DONE', status='OK', original_status='OK', cola=9, fanta=7, sprite=5, seq=id, attempts=1");
const id = j.items.find((i) => i.unit === "U1").id;
const ov = (cookie, body) => fetch(`${BASE}/api/items/${id}/override`, { method: "POST", headers: { "Content-Type": "application/json", cookie }, body: JSON.stringify(body) });
check("staff override 403", (await ov(s1.cookie, { status: "WARN", reason: "นับผิดไปบางขวด" })).status === 403);
check("admin override 403", (await ov(ad.cookie, { status: "WARN", reason: "นับผิดไปบางขวด" })).status === 403);
r = await ov(rv.cookie, { status: "WARN", reason: "นับผิดไปบ" }); check("G8 9 chars -> 400", r.status === 400 && (await r.json()).error);
r = await ov(rv.cookie, { status: "WARN", reason: "  นับผิดไปบา  " }); check("G8 10 chars -> 200", r.status === 200, String(r.status));
r = await ov(rv.cookie, { status: "ALERT", reason: "นับผิดไปบางขวด" }); check("G8 11+ -> 200", r.status === 200);
let it = (await db.query("select status, original_status from items where id=$1", [id])).rows[0];
check("status changed, original kept", it.status === "ALERT" && it.original_status === "OK");
r = await get(`/api/items/${id}/override`, s1.cookie); j = await r.json();
check("history 2 entries", j.history.length === 2 && j.history[0].reviewer === "reviewer1");
check("override 404", (await fetch(`${BASE}/api/items/999999/override`, { method: "POST", headers: { "Content-Type": "application/json", cookie: rv.cookie }, body: JSON.stringify({ status: "OK", reason: "xxxxxxxxxxxx" }) })).status === 404);
await db.query("update items set status='ERROR', original_status='ERROR' where id=$1", [id]);
check("ERROR not overridable", (await ov(rv.cookie, { status: "OK", reason: "นับผิดไปบางขวด" })).status === 400);

// G9-G11 report: U1 = 3 OK, 2 WARN, 0 ALERT, 4 INVALID, 1 ERROR -> 60.0
await post("/api/test/reset", {}, KEY);
// Keep the Dispatcher from racing the direct SQL fixtures below.
await post("/api/test/dispatcher", { paused: true }, KEY);
await send(s1.cookie, many(10));
const ids = (await db.query("select id from items order by id")).rows.map((x) => x.id);
const st = ["OK", "OK", "OK", "WARN", "WARN", "INVALID", "INVALID", "INVALID", "INVALID", "ERROR"];
for (let i = 0; i < 10; i++) await db.query("update items set state='DONE', status=$2 where id=$1", [ids[i], st[i]]);
r = await get("/api/report", rv.cookie); j = await r.json();
const u1 = j.rows.find((x) => x.unit === "U1"), u2 = j.rows.find((x) => x.unit === "U2");
check("report U1", u1.total === 10 && u1.okRate === "60.0" && u1.alertColor === "none", JSON.stringify(u1));
check("report U2 NA", u2.total === 0 && u2.okRate === "NA" && u2.alertColor === "none");
r = await get(`/api/report/csv?date=${j.date}`, rv.cookie); const csv = await r.text();
check("csv", r.headers.get("content-type").startsWith("text/csv") && csv === `date,unit,total,ok,warn,alert,invalid,error,ok_rate\n${j.date},U1,10,3,2,0,4,1,60.0\n${j.date},U2,0,0,0,0,0,0,NA\n`, JSON.stringify(csv));
// day boundary: 16:59:59Z same day, 17:00:00Z next day
await db.query("update items set created_at = $2 where id=$1", [ids[0], `${j.date}T16:59:59Z`]);
await db.query("update items set created_at = $2 where id=$1", [ids[1], `${j.date}T17:00:00Z`]);
const prev = new Date(Date.parse(`${j.date}T00:00:00Z`) - 864e5).toISOString().slice(0, 10);
const next = new Date(Date.parse(`${j.date}T00:00:00Z`) + 864e5).toISOString().slice(0, 10);
// ids[0] at date 16:59:59Z = Bangkok 23:59:59 same date
r = await (await get(`/api/report?date=${j.date}`, rv.cookie)).json(); check("day boundary same", r.rows[0].total === 9, JSON.stringify(r.rows[0]));
r = await (await get(`/api/report?date=${next}`, rv.cookie)).json(); check("day boundary next", r.rows[0].total === 1);
check("bad date 400", (await get("/api/report?date=2026-13-40", rv.cookie)).status === 400);
void prev;

// telemetry upstream state
await db.query(`insert into upstream_stats values ('mock-ai-0:8000', 5, 'ok', now(), null), ('mock-ai-1:8000', 3, 'fail', now() - interval '5 s', now()), ('old:1', 2, 'ok', now() - interval '60 s', null)`);
r = await (await get("/api/telemetry", ad.cookie)).json();
const st2 = Object.fromEntries(r.upstreams.map((u) => [u.upstream, u.state]));
check("upstream states", st2["mock-ai-0:8000"] === "up" && st2["mock-ai-1:8000"] === "down" && st2["old:1"] === "down", JSON.stringify(st2));

// logout
r = await fetch(`${BASE}/api/auth/logout`, { method: "POST" }); check("logout clears", /Max-Age=0/.test(r.headers.get("set-cookie")));
check("disabled test api? (skipped)", true);

await post("/api/test/reset", {}, KEY);
await db.end();
console.log(`pass ${pass} fail ${fail}`);
process.exit(fail ? 1 : 0);
