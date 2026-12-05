export type HistoryPoint = { period: string; count: number; current?: boolean };
export type SignalDimension = { id: string; label: string; score: number | null; detail: string };
export type SignalStrength = { overall: number; label: string; dimensions: SignalDimension[] };

export type EvidenceEvent = {
  eventId: string;
  sourceId: string;
  sourceRecordId: string;
  sourceRecordUrl: string;
  sourceFirstSeenAt: string;
  officialPublishedAt: string;
  eventType: string;
  subject: { title: string; summary: string; topics: string[]; locations: string[] };
  evidence: {
    rawContentHash: string;
    capturedFields: Record<string, unknown>;
    observedClaims: Array<{ text: string; source_fields: string[] }>;
  };
  provenance: { fetchedAt: string; parserVersion: string; independenceGroup: string };
  analysis: {
    classification: "observed";
    noiseFilter?: { kept: boolean; filterReasons: string[]; filterVersion: string };
    retentionReasons: string[];
    filterVersion: string;
    baselineVersion: string;
    sourceLabel: string;
    technicalLabel: string;
    evidenceLabel: string;
    collectionMode: "cached-public-snapshot" | "live";
  };
};

export type Investigation = {
  mode: "snapshot" | "live";
  datasetLabel: string;
  datasetVersion: string;
  company: { id: string; name: string; industry: string; monitoredPeriod: string };
  headline: string;
  summary: string;
  baseline: {
    history: HistoryPoint[];
    typicalLabel: string;
    currentLabel: string;
    historicalAverage: number;
    explanation: string;
    version: string;
  };
  events: EvidenceEvent[];
  allEvents?: EvidenceEvent[];
  signalStrength?: SignalStrength;
  correlation: {
    reasons: string[];
    windowDays: number;
    version: string;
    sourceIds: string[];
    explanation: string;
  };
  interpretation: {
    classification: "inferred";
    title: string;
    label: string;
    summary: string;
    notClaimed: string[];
    reasoningMode?: "rules";
    evidenceIds?: string[];
    alternatives?: string[];
  };
  filtering: {
    checked: number;
    filtered: number;
    retained: number;
    buckets: Array<{ reason: string; count: number }>;
    version: string;
  };
  collection: {
    mode: "cached-public-snapshot" | "live";
    checked: number;
    sources: Array<{ sourceId: string; recordsChecked: number; collectedAt: string; endpoint: string }>;
  };
  disclaimer: string;
};

export type Company = {
  id: string;
  name: string;
  industry: string;
  activityState: string;
  latestMeaningfulEvent: string | null;
  activeSourceFamilies: number;
  configuredSourceFamilies?: number;
  datasetLabel: string;
  coverageTier?: string;
  lastCollectedAt?: string;
  recentEvents?: number;
  rankScore?: number;
  // The latest outlook headline written for this company (by the local model unless source is "rules").
  forecast?: { headline: string; source: string; generatedAt: string; score?: number | null; band?: string; scoreName?: string; provisional?: boolean } | null;
  // True while the local model is writing forecasts for companies that have none yet.
  forecastPending?: boolean;
  collecting?: boolean;
  // "Collecting public records" or "Waiting to collect" while its collection has not finished.
  collectionLabel?: string | null;
};

export type DiscoveryResponse = {
  mode: "snapshot" | "live";
  datasetLabel?: string;
  universe: { canonicalCompanies: number; registryMakeNames: number | null; registrySource?: string; note?: string };
  rankings: Array<{ entityRef: string; recentEvents: number; baselineEventsPerMonth: number; independentSources: number; hasCrossSourceCluster: boolean; rankScore: number; reasons: string[]; eventIds: string[]; representativeEventIds?: string[]; baselineReady?: boolean; coverageDays?: number; signalStrength?: SignalStrength }>;
  companies: Company[];
  deepCompanies?: Array<{ id: string; name: string; sourceFamilies: string[] }>;
};

export type Source = {
  id: string;
  label: string;
  description: string;
  status: string;
};

export type ReportEvidence = {
  number: number;
  obsId: string;
  publishedAt: string;
  firstSeenAt: string;
  sourceLabel: string;
  technicalLabel: string;
  title: string;
  about: string;
  /** Plain-English description: written by the local language model, or the record text. */
  description?: string;
  descriptionSource?: "language model" | "record text";
  /** False when the source gives no publication date and the time shown is only when SignalMap collected it. */
  dated?: boolean;
  /** The collected records behind this item; more than one when a source returned them together. */
  records?: Array<{ obsId: string; title: string; about: string; status: string; keyRecord: boolean; sourceRecordId: string; sourceUrl: string }>;
  topics: string[];
  timing: string;
  keyRecord: boolean;
  status: string;
  sourceRecordId: string;
  sourceUrl: string;
};

export type Report = {
  profileId: string;
  companyName: string;
  mode: "snapshot" | "live";
  generatedAt: string;
  outlook: {
    hasSignal: boolean;
    possibleProject: string;
    // What each source found for this company in its latest collection.
    coverage?: Array<{ sourceId: string; source: string; status: string; found: number; checkedAt: string }>;
    // Every sentence here is written by the local model; source "rules" marks the fallback.
    text: { headline: string; summary: string; likelihood: string; trend: string; stage: string; watchFor: string[]; caveat: string; source: string; note?: string };
    likelihood: { band: string; score: number | null; meaning: string };
    trend: {
      direction: string;
      summary: string;
      historicalAverage?: number;
      history: Array<{ period: string; count: number }>;
      bySource?: Array<{ source: string; recent: number; earlier: number; change: "up" | "down" | "same"; latest: string; total: number }>;
      byYear?: Array<{ year: number; count: number }>;
    };
    stage: { summary: string };
    watchFor: string[];
    alternatives: string[];
    notClaimed: string[];
    caveat: string;
  };
  narrativeParagraphs: string[];
  narrativeMode: string;
  // True while a collection for this company is still running: no forecast or score yet.
  collecting?: boolean;
  // Set while the company's checks are still running: the report uses the records collected so far.
  provisional?: string;
  descriptionMode?: string;
  recordCount?: number;
  scoring: {
    name?: string;
    overall: number | null;
    label: string;
    dimensions: Array<{ label: string; score: number | null; detail: string }>;
    recordsChecked: number | null;
    recordsSetAside: number | null;
  };
  evidence: ReportEvidence[];
  disclaimer: string;
};

export type AddedCompany = { id: string; name: string; created: boolean; domains: string[] };
