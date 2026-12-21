/**
 * Values for `build-stamp` (FR-14): STUDENT_TAG · AI_MODE · short commit · server UTC time ·
 * Vast.ai instance id in GPU mode. Read at request time so `.env` changes need no rebuild.
 */
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";

export interface BuildInfo {
  tag: string;
  aiMode: string;
  commit: string;
  instanceId: string | null;
}

let cachedCommit: string | null = null;
let cachedAt = 0;

/** HEAD of a git dir without the git binary (the compose file mounts the repo's .git read-only at /repo-git). */
function readGitHead(dir: string): string {
  try {
    const head = readFileSync(path.join(dir, "HEAD"), "utf8").trim();
    if (!head.startsWith("ref:")) return head;
    const ref = head.slice(4).trim();
    try {
      return readFileSync(path.join(dir, ref), "utf8").trim();
    } catch {
      const packed = readFileSync(path.join(dir, "packed-refs"), "utf8");
      const line = packed.split("\n").find((l) => l.trim().endsWith(" " + ref));
      return line ? line.split(" ")[0] : "";
    }
  } catch {
    return "";
  }
}

function shortCommit(): string {
  if (cachedCommit && Date.now() - cachedAt < 30_000) return cachedCommit;
  const fromEnv =
    process.env.GIT_COMMIT || process.env.COMMIT_SHA || process.env.SOURCE_COMMIT || process.env.NEXT_PUBLIC_GIT_COMMIT;
  let c = fromEnv?.trim() || "";
  if (!c) {
    // A file written at image build time (e.g. `git rev-parse --short HEAD > web/COMMIT`).
    for (const f of [path.join(process.cwd(), "COMMIT"), path.join(process.cwd(), ".commit")]) {
      try {
        c = readFileSync(f, "utf8").trim();
        if (c) break;
      } catch {
        /* not there */
      }
    }
  }
  if (!c) {
    c = readGitHead(process.env.GIT_DIR_MOUNT || "/repo-git");
  }
  if (!c) {
    try {
      c = execFileSync("git", ["rev-parse", "--short", "HEAD"], { stdio: ["ignore", "pipe", "ignore"], timeout: 2000 })
        .toString()
        .trim();
    } catch {
      /* no git in the container */
    }
  }
  cachedCommit = /^[0-9a-f]{7,40}$/i.test(c) ? c.slice(0, 7) : c || "unknown";
  cachedAt = Date.now();
  return cachedCommit;
}

export function buildInfo(): BuildInfo {
  const aiMode = process.env.AI_MODE || "mock";
  const instanceId =
    process.env.VAST_INSTANCE_ID || process.env.VAST_CONTAINERLABEL || process.env.CONTAINER_ID || null;
  return {
    tag: process.env.STUDENT_TAG || "hw-1a-cy85i0",
    aiMode,
    commit: shortCommit(),
    instanceId: aiMode === "gpu" ? instanceId || "unknown" : null,
  };
}
