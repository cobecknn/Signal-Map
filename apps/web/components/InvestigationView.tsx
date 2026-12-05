"use client";

import { useEffect, useState } from "react";
import { LiveCollection } from "./LiveCollection";
import { reportUrl } from "@/lib/report";
import Link from "next/link";
import type { EvidenceEvent, Investigation, Report } from "@/lib/types";
import { OutlookPanel } from "./OutlookPanel";
import { EvidenceTable } from "./OutlookView";
import { ActivityChart } from "./ActivityChart";

const monthDay = (value: string) =>
  new Intl.DateTimeFormat("en-AU", { month: "short", day: "2-digit", timeZone: "UTC" }).format(new Date(value));

const exactDate = (value: string) =>
  new Intl.DateTimeFormat("en-AU", { dateStyle: "long", timeStyle: "short", timeZone: "UTC" }).format(new Date(value));

const sourceNames: Record<string, string> = {
  us_fcc_experimental: "Wireless licensing",
  us_nhtsa_vpic: "Vehicle information",
  global_certificate_transparency: "Web certificates",
  global_domain_rdap: "Domain registration",
  us_federal_register: "US government notices",
  us_sec_proxy: "US securities filings",
  us_sec_registration: "Securities registrations",
  sector_clinical_trials: "Clinical trial registrations",
};

const displayValue = (value: unknown) => Array.isArray(value) ? value.join(" · ") : String(value ?? "—");


function EvidenceDrawer({ event, onClose }: { event: EvidenceEvent; onClose: () => void }) {
  useEffect(() => {
    const closeOnEscape = (keyboardEvent: KeyboardEvent) => keyboardEvent.key === "Escape" && onClose();
    document.addEventListener("keydown", closeOnEscape);
    document.body.classList.add("drawer-open");
    return () => { document.removeEventListener("keydown", closeOnEscape); document.body.classList.remove("drawer-open"); };
  }, [onClose]);

  return (
    <div className="drawer-layer">
      <button className="drawer-backdrop" onClick={onClose} aria-label="Close evidence details" />
      <aside className="evidence-drawer" role="dialog" aria-modal="true" aria-labelledby="evidence-title">
        <div className="drawer-header">
          <div><span className="classification observed">Public record</span><h2 id="evidence-title">{event.analysis.sourceLabel}</h2></div>
          <button className="close-button" onClick={onClose} aria-label="Close evidence details">×</button>
        </div>
        <div className="drawer-content">
          <section><h3>What we observed</h3><p className="drawer-lead">{event.evidence.observedClaims[0].text}</p></section>
          <section className="record-meta"><div><span>When it appeared</span><strong>{exactDate(event.sourceFirstSeenAt)}</strong></div><div><span>Source record ID</span><strong className="mono">{event.sourceRecordId}</strong></div></section>
          <section><h3>Original record</h3><dl className="raw-fields">{Object.entries(event.evidence.capturedFields).map(([key, value]) => <div key={key}><dt>{key.replaceAll("_", " ")}</dt><dd className={key.includes("host") || key.includes("record") || key.includes("DNS") ? "mono" : ""}>{displayValue(value)}</dd></div>)}</dl></section>
          <section><h3>{event.analysis.noiseFilter?.kept === false ? "Why this record was excluded from signals" : "Why SignalMap kept it"}</h3><ul className="reason-list">{event.analysis.retentionReasons.map((reason) => <li key={reason}><span aria-hidden="true">✓</span>{reason}</li>)}</ul></section>
          <section className="fixture-evidence"><span>{event.analysis.evidenceLabel}</span><strong>Public source · collected {exactDate(event.provenance.fetchedAt)}</strong><p>The link opens the original public record saved with this finding.</p><a href={event.sourceRecordUrl} target="_blank" rel="noreferrer">Open original record <span aria-hidden="true">↗</span></a></section>
          <details><summary>View saved record details</summary><pre>{JSON.stringify({ recordId: event.sourceRecordId, capturedFields: event.evidence.capturedFields, source: event.sourceRecordUrl, retrievedAt: event.provenance.fetchedAt }, null, 2)}</pre></details>
        </div>
      </aside>
    </div>
  );
}

export function InvestigationView({ data, report }: { data: Investigation; report?: Report | null }) {
  const [selected, setSelected] = useState<EvidenceEvent | null>(null);
  const [showNoise, setShowNoise] = useState(false);
  const [showAllRecords, setShowAllRecords] = useState(false);
  const timelineEvents = showAllRecords ? (data.allEvents ?? data.events) : data.events;
  return (
    <div className="investigation-page">
      <header className="investigation-hero">
        <div className="breadcrumb"><Link href="/companies">Companies</Link><span>/</span><span>{data.company.name}</span></div>
        <div className="company-title-row"><div><p className="eyebrow">Company outlook</p><h1>{data.company.name}</h1><div className="company-meta"><span>{data.company.industry}</span><span>{data.company.monitoredPeriod}</span></div></div><div className="source-count"><span>Sources used</span><strong>{data.collection.sources.length}</strong></div></div>
        <div className="finding-banner"><div className="finding-mark" aria-hidden="true"><span /></div><div><p className="finding-label">Possible upcoming activity</p><h2>{data.headline}</h2><p>{data.summary}</p></div><a href="#evidence">Review evidence <span aria-hidden="true">↓</span></a></div>
      </header>

      <main className="investigation-content">
        <section className="source-rail" aria-label="Public source collection status">
          <div className="source-rail-intro"><span>Sources used</span><strong>{data.collection.checked} records checked</strong><small>Last checked {exactDate(data.collection.sources[0].collectedAt)}</small></div>
          {data.collection.sources.map((source) => <div className="source-lane" key={source.sourceId}><i aria-hidden="true" /><span>{sourceNames[source.sourceId] ?? source.sourceId}</span><strong>{source.recordsChecked}</strong><small>records</small></div>)}
          <LiveCollection key={data.company.id} companyId={data.company.id} mode={data.mode} />
        </section>
        {report && <OutlookPanel report={report} />}
        {data.signalStrength && <section className="strength-section" aria-labelledby="strength-heading">
          <div className="strength-score"><span>How strong is this?</span><strong>{data.signalStrength.overall}<small>/100</small></strong><p>{data.signalStrength.label}: how likely these records are to be about the same change</p></div>
          <div className="strength-dimensions"><h2 id="strength-heading">What affects the score</h2>{data.signalStrength.dimensions.map((dimension) => <div className="strength-row" key={dimension.id}><span>{dimension.label}</span><div className="strength-track"><i style={{ width: `${dimension.score ?? 0}%` }} /></div><strong>{dimension.score === null ? "—" : dimension.score}</strong><small>{dimension.detail}</small></div>)}</div>
        </section>}
        <section className="baseline-section" aria-labelledby="activity-heading">
          <div className="section-copy"><p className="eyebrow">01 · Compare with history</p><h2 id="activity-heading">Past and current activity</h2><p>SignalMap compares {data.company.name} with its own saved public records.</p><div className="activity-stats"><div><span>Usual</span><strong>{data.baseline.typicalLabel}</strong></div><div className="current-stat"><span>Now</span><strong>{data.baseline.currentLabel}</strong></div></div></div>
          <div className="chart-card"><div className="chart-heading"><span>Public changes found in each period</span><span>{data.baseline.history.length ? [data.baseline.history[0].period, data.baseline.history.at(-1)!.period].filter((period, index, periods) => index === 0 || period !== periods[0]).join(" – ") : "No saved periods"}</span></div><ActivityChart data={data.baseline} /><p>{data.baseline.explanation}</p></div>
        </section>

        <section className="timeline-section" id="evidence" aria-labelledby="timeline-heading">
          <div className="section-heading"><div><p className="eyebrow">02 · Check the records</p><h2 id="timeline-heading">What changed, and when</h2></div><p>{showAllRecords ? "Every public record is shown in date order." : "One key record from each source is shown."} Select a record to see all its details.</p></div>
          {(data.allEvents?.length ?? 0) > data.events.length && <button className="text-button timeline-toggle" onClick={() => setShowAllRecords(!showAllRecords)} aria-expanded={showAllRecords}>{showAllRecords ? "Show key records" : `View all ${data.allEvents?.length} records`} <span aria-hidden="true">{showAllRecords ? "↑" : "↓"}</span></button>}
          <div className="evidence-timeline">
            <div className="timeline-line" aria-hidden="true" />
            {timelineEvents.map((event, index) => (
              <button className="timeline-event" onClick={() => setSelected(event)} key={event.eventId} aria-label={`Open evidence for ${event.analysis.sourceLabel} on ${monthDay(event.officialPublishedAt)}`}>
                <div className="timeline-date"><span>{monthDay(event.officialPublishedAt).split(" ")[1]}</span>{monthDay(event.officialPublishedAt).split(" ")[0]}</div>
                <div className="timeline-dot"><span>0{index + 1}</span></div>
                <div className="timeline-card"><span className="classification observed">Public record</span><h3>{event.analysis.sourceLabel}</h3><p>{event.subject.summary}</p><span className="view-record">View original record <b aria-hidden="true">→</b></span></div>
              </button>
            ))}
          </div>
        </section>

        <section className="correlation-section" aria-labelledby="grouped-heading">
          <div className="correlation-reasons"><p className="eyebrow">03 · Check the connection</p><h2 id="grouped-heading">Why these records appear together</h2><p>The records have some things in common, which may point to upcoming activity. They do not prove the company has a plan.</p><ul>{data.correlation.reasons.map((reason) => <li key={reason}><span aria-hidden="true">✓</span>{reason}</li>)}</ul></div>
          <div className="inference-panel"><span className="classification inferred">Possible explanation</span><h2>{data.interpretation.title}</h2><p>{data.interpretation.summary}</p><div className="inference-warning"><span aria-hidden="true">i</span><strong>This is an evidence-based possibility, not a confirmed company announcement.</strong></div>{data.interpretation.alternatives?.length ? <div className="not-claimed"><span>Other possible explanations</span><ul>{data.interpretation.alternatives.map((claim) => <li key={claim}>{claim}</li>)}</ul></div> : null}<div className="not-claimed"><span>What the evidence does not establish</span><ul>{data.interpretation.notClaimed.map((claim) => <li key={claim}>{claim}</li>)}</ul></div></div>
        </section>

        <section className="filter-section" aria-labelledby="filter-heading">
          <div><p className="eyebrow">04 · Reduce repeats</p><h2 id="filter-heading">How records are reviewed</h2><p>Routine certificate records are excluded from signals. Repeated rows count as one change, and older records provide history. Saved records remain available in the full timeline.</p></div>
          <div className="filter-flow" aria-label={`${data.filtering.checked} records checked, ${data.filtering.filtered} records set aside, ${data.filtering.retained} key records shown`}><div><strong>{data.filtering.checked}</strong><span>records checked</span></div><i aria-hidden="true">→</i><div className="muted-number"><strong>{data.filtering.filtered}</strong><span>records set aside</span></div><i aria-hidden="true">→</i><div className="retained-number"><strong>{data.filtering.retained}</strong><span>key records shown</span></div></div>
          <button className="text-button" onClick={() => setShowNoise(!showNoise)} aria-expanded={showNoise}>{showNoise ? "Hide details" : "See the review breakdown"} <span aria-hidden="true">{showNoise ? "↑" : "↓"}</span></button>
          {showNoise && <div className="noise-breakdown">{data.filtering.buckets.map((bucket) => <div key={bucket.reason}><span>{bucket.reason}</span><strong>{bucket.count}</strong></div>)}</div>}
        </section>

        {report && <EvidenceTable report={report} />}

        <footer className="investigation-footer"><strong>About this outlook</strong><p>{data.disclaimer}</p><div className="report-links"><a href={reportUrl(data.company.id)} target="_blank" rel="noreferrer">Open outlook report <span aria-hidden="true">↗</span></a><a href={reportUrl(data.company.id, "pdf")} download>Download PDF</a><a href={reportUrl(data.company.id, "docx")} download>Download Word</a></div></footer>
      </main>
      {selected && <EvidenceDrawer event={selected} onClose={() => setSelected(null)} />}
    </div>
  );
}
