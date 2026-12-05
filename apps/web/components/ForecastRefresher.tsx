"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

// Reloads the page data while the local model is still writing forecasts, so cards fill in by themselves.
export function ForecastRefresher({ waiting }: { waiting: boolean }) {
  const router = useRouter();
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => router.refresh(), 5000);
    return () => clearInterval(timer);
  }, [waiting, router]);
  return null;
}
