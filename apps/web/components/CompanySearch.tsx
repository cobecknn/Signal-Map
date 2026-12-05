"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { addCompanyUrl } from "@/lib/report";
import type { AddedCompany } from "@/lib/types";

export function CompanySearch() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [website, setWebsite] = useState("");
  const [state, setState] = useState<"idle" | "working" | "error">("idle");
  const [message, setMessage] = useState("");

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!name.trim()) return;
    setState("working");
    try {
      const response = await fetch(addCompanyUrl(name, website), { method: "POST" });
      const body = await response.json();
      if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : "The company could not be added.");
      router.push(`/companies/${(body as AddedCompany).id}`);
    } catch (error) {
      setState("error");
      setMessage(error instanceof Error ? error.message : "The company could not be added.");
    }
  }

  return (
    <form className="company-search" onSubmit={submit} aria-label="Analyse a company">
      <label><span>Company</span><input value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Apple Inc." required maxLength={120} /></label>
      <label><span>Website (optional)</span><input value={website} onChange={(event) => setWebsite(event.target.value)} placeholder="apple.com" maxLength={253} /></label>
      <button type="submit" disabled={state === "working"}>{state === "working" ? "Starting…" : "Analyse company"}</button>
      <p role="status">{state === "error" ? message : "Any company works. Adding its website lets SignalMap check web certificates and domain records too."}</p>
    </form>
  );
}
