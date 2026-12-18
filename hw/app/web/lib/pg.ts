/**
 * PostgreSQL pool for the API routes (B06). One pool per process, kept on
 * globalThis so Next dev hot-reload does not open a new pool per reload.
 */
import { Pool, type PoolClient } from "pg";

const g = globalThis as unknown as { __ccApiPool?: Pool };

export function pool(): Pool {
  if (!g.__ccApiPool) {
    g.__ccApiPool = new Pool({
      connectionString:
        process.env.DATABASE_URL || "postgres://coolercheck:coolercheck-dev@localhost:5432/coolercheck",
      max: Number(process.env.PG_POOL_MAX || 10),
    });
    // An idle client error (e.g. db restart) must not crash the web process.
    g.__ccApiPool.on("error", (err) => console.error("[pg] idle client error:", err.message));
  }
  return g.__ccApiPool;
}

/** Run `fn` inside BEGIN … COMMIT; ROLLBACK on throw. */
export async function withTx<T>(fn: (c: PoolClient) => Promise<T>): Promise<T> {
  const c = await pool().connect();
  try {
    await c.query("BEGIN");
    const out = await fn(c);
    await c.query("COMMIT");
    return out;
  } catch (e) {
    await c.query("ROLLBACK").catch(() => undefined);
    throw e;
  } finally {
    c.release();
  }
}

/** Thrown inside withTx to roll back and answer with a specific HTTP response. */
export class Abort extends Error {
  constructor(public readonly response: Response) {
    super("abort");
  }
}
