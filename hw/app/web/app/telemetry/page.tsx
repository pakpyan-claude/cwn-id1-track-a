/**
 * /telemetry (FR-13 · US-24 · DESIGN 7.4): telemetry-pending (normal QUEUED + PROCESSING, the G6 P)
 * and one upstream-row per upstream with data-state (up/down) · data-count. admin only (G12).
 */
import { requirePage } from "../_lib/auth";
import { loadTelemetry } from "@/lib/telemetry";
import TelemetryView, { type TelemetryData } from "./TelemetryView";

export const dynamic = "force-dynamic";

export default async function TelemetryPage() {
  await requirePage("/telemetry");
  const t: TelemetryData = JSON.parse(JSON.stringify(await loadTelemetry()));
  return (
    <>
      <h1>สถานะระบบ</h1>
      <TelemetryView initial={t} />
    </>
  );
}
