export async function register(): Promise<void> {
  if (process.env.NEXT_RUNTIME === "nodejs") {
    const { startDispatcher } = await import("./lib/dispatcher");
    startDispatcher();
  }
}
