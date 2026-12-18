"use client";
import { useEffect, useState } from "react";

function fmt(ms: number): string {
  return new Date(ms).toISOString().replace("T", " ").slice(0, 19) + " UTC";
}

/** Server UTC time: starts at the server's clock and keeps ticking with the same offset. */
export default function UtcClock({ serverNow }: { serverNow: number }) {
  const [now, setNow] = useState(serverNow);
  useEffect(() => {
    const offset = serverNow - Date.now();
    const tick = () => setNow(Date.now() + offset);
    tick();
    const t = setInterval(tick, 1000);
    return () => clearInterval(t);
  }, [serverNow]);
  return (
    <time data-utc={new Date(now).toISOString()} suppressHydrationWarning>
      {fmt(now)}
    </time>
  );
}
