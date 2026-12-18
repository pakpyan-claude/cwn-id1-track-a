# CoolerCheck Integration · B14

Run from a fresh checkout in this directory:

```sh
cp .env.example .env
docker compose up -d --build
curl --fail http://127.0.0.1:3430/api/health
```

Expected health response: `{"status":"ok"}`. The stack comprises `web`, `db`, `nginx`, `mock-ai-0`, and `mock-ai-1`; PostgreSQL initializes from `web/db/schema.sql`. Dispatcher starts with the web Node runtime and uses the mock API key configured in `.env.example`.

## Verification record

Run date: 2026-12-19 (UTC; app timezone Asia/Bangkok). Commands were run from the application root.

| Check | Result |
|---|---|
| Docker Compose build/start | Passed; all five services started, PostgreSQL healthy. The final image build used the lockfile (`npm ci`). |
| `GET http://127.0.0.1:3430/api/health` | HTTP 200, `{"status":"ok"}`; ready shortly after the Compose start completed (well under 600 s). |
| Unit tests: `node --test web/lib/rules.test.mts` | 19 passed, 0 failed. |
| API smoke: `web/scripts/api-smoke.mjs` | 73 passed, 0 failed. Run in the web container with `BASE=http://127.0.0.1:3000` and `DATABASE_URL=postgres://coolercheck:coolercheck-dev@db:5432/coolercheck`; it resets development data. |
| 30-image batch named `a9_f7_s5_00.jpg` … `a9_f7_s5_29.jpg` | 30/30 reached final states in 1.57 s. Both upstreams were observed (`172.19.0.3:8000` and `172.19.0.4:8000`), resolving to `mock-ai-1` and `mock-ai-0` on the Compose network. |

The API and 30-image checks used the test API reset endpoint before and after the run; the database was left empty. The test credentials are the documented development values in `.env.example`.

## Integration changes

- Corrected the mock service build context in `docker-compose.yml` to `./mock-ai`.
- Added the Next.js package manifest, lockfile, TypeScript config, standalone build config, and production Dockerfile under `web/`.
- Added `web/instrumentation.ts` so the Dispatcher starts with the Node.js web runtime.
- Added `mock-ai/Dockerfile` with FastAPI, multipart, and PostgreSQL client dependencies.
- Made the report fixture in `web/scripts/api-smoke.mjs` pause the Dispatcher before it inserts direct SQL test data, preventing background processing from racing the fixture.

The first Docker attempt encountered a broken credential-helper configuration in this environment. For this run, public images were pulled with a temporary empty Docker config (`DOCKER_CONFIG=/tmp/coolercheck-docker-config`); no credential files or project configuration were changed for that workaround. On a normal Docker setup, use the three commands at the top of this document.
