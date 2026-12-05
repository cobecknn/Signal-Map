"use client";

import { useEffect, useRef, useState, useTransition } from "react";
import { useRouter } from "next/navigation";

type CollectionStatus = {
  status: "idle" | "running" | "ok" | "partial" | "failed" | "stopped";
  completed: number;
  total: number;
  startedAt?: string;
};

export function LiveCollection({ companyId, mode }: { companyId?: string; mode: "live" | "snapshot" }) {
  const router = useRouter();
  const [job, setJob] = useState<CollectionStatus | null>(null);
  const [error, setError] = useState(false);
  const [starting, setStarting] = useState(false);
  const [updating, startTransition] = useTransition();
  const inFlight = useRef(false);
  const previous = useRef<string | null>(null);

  useEffect(() => {
    let disposed = false;
    let timer: ReturnType<typeof setTimeout>;
    const controller = new AbortController();
    async function poll() {
      try {
        const response = await fetch("/api/collection", { cache: "no-store", signal: controller.signal });
        if (!response.ok) throw new Error("Collection status unavailable");
        const next: CollectionStatus = await response.json();
        if (disposed) return;
        setJob(next);
        setError(false);
        const signature = `${next.startedAt}:${next.completed}:${next.status}`;
        if (previous.current !== null && previous.current !== signature && mode === "live") {
          startTransition(() => router.refresh());
        }
        previous.current = signature;
      } catch {
        if (!disposed) setError(true);
      } finally {
        if (!disposed) timer = setTimeout(poll, 3000);
      }
    }
    void poll();
    return () => { disposed = true; clearTimeout(timer); controller.abort(); };
  }, [mode, router]);

  async function collect() {
    if (inFlight.current) return;
    inFlight.current = true;
    setStarting(true);
    setError(false);
    try {
      const query = companyId ? `?company_id=${encodeURIComponent(companyId)}` : "";
      const response = await fetch(`/api/collection${query}`, { method: "POST" });
      if (!response.ok) throw new Error("Collection could not start");
      setJob(await response.json());
    } catch { setError(true); }
    finally { inFlight.current = false; setStarting(false); }
  }

  const running = starting || job?.status === "running";
  const messages = {
    idle: "Collect public records to generate signals, charts and explanations. This may take several minutes.",
    running: `Checking public sources: ${job?.completed ?? 0} of ${job?.total || "…"} checks completed. Findings update as records arrive.`,
    ok: "Collection finished. Signals, charts and explanations are generated from the collected records.",
    partial: "Some sources were unavailable. Findings use the records collected successfully. You can retry collection.",
    failed: "Collection failed. Existing records are still available. Retry when public sources are reachable.",
    stopped: "Collection stopped. You can run it again to collect more records.",
  };
  return <div className="live-refresh">
    <button onClick={collect} disabled={running || updating || (!job && !error)}>
      {running ? "Collecting public records…" : "Run live collection"}
    </button>
    <span role="status">{error ? "Could not reach the collection service. Checking again shortly." : job ? messages[job.status] : "Checking collection status…"}
      {mode === "snapshot" && " This page shows a cached snapshot; live collection does not change it."}
    </span>
  </div>;
}
