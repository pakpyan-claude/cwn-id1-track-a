import { buildInfo } from "../_lib/buildinfo";
import UtcClock from "./UtcClock";

/** `build-stamp` at the bottom of every page (FR-14 · DESIGN 7.4). */
export default function BuildStamp() {
  const b = buildInfo();
  return (
    <footer
      className="build-stamp"
      data-testid="build-stamp"
      data-tag={b.tag}
      data-ai-mode={b.aiMode}
      data-commit={b.commit}
      data-instance-id={b.instanceId ?? ""}
    >
      <span>{b.tag}</span>
      <span>AI_MODE={b.aiMode}</span>
      <span>commit {b.commit}</span>
      {b.instanceId !== null && <span>instance {b.instanceId}</span>}
      <UtcClock serverNow={Date.now()} />
    </footer>
  );
}
