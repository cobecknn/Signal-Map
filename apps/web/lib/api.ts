import type { Company, DiscoveryResponse, Investigation, Report, Source } from "./types";

const API_URL = process.env.BACKEND_URL ?? process.env.SIGNALMAP_API_URL ?? "http://127.0.0.1:8010";

async function api<T>(path: string): Promise<T> {
  let lastError: unknown;
  for (let attempt = 0; attempt < 6; attempt += 1) {
    try {
      const response = await fetch(`${API_URL}${path}`, { cache: "no-store" });
      if (!response.ok) throw new Error(`SignalMap API returned ${response.status}`);
      return response.json() as Promise<T>;
    } catch (error) {
      lastError = error;
      if (attempt < 5) await new Promise((resolve) => setTimeout(resolve, 150));
    }
  }
  throw lastError;
}

export const getInvestigation = (id = "general-motors") =>
  api<Investigation>(`/companies/${id}/investigation`);

// A company can exist without a grouped signal, so a 404 here is an answer, not a failure.
async function optional<T>(path: string): Promise<T | null> {
  const response = await fetch(`${API_URL}${path}`, { cache: "no-store" }).catch(() => null);
  if (response?.status === 404) return null;
  if (!response?.ok) return api<T>(path);
  return response.json() as Promise<T>;
}

export const findInvestigation = (id: string) =>
  optional<Investigation>(`/companies/${encodeURIComponent(id)}/investigation`);

export const findReport = (id: string) =>
  optional<Report>(`/companies/${encodeURIComponent(id)}/report`);

export async function getCompanies(): Promise<Company[]> {
  return (await api<{ companies: Company[] }>("/companies")).companies;
}

export async function getSources(): Promise<Source[]> {
  return (await api<{ sources: Source[] }>("/signal-sources")).sources;
}

export const getDiscoveries = () => api<DiscoveryResponse>("/discoveries");
