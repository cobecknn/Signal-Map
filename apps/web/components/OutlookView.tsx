import Link from "next/link";
import { LiveCollection } from "./LiveCollection";
import { OutlookPanel } from "./OutlookPanel";
import { reportUrl } from "@/lib/report";
import type { Report } from "@/lib/types";

const when = (value: string) => value
  ? new Intl.DateTimeFormat("en-AU", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" }).format(new Date(value))
  : "—";

// Shown for companies that have records (or none yet) but no grouped signal.
export function OutlookView({ report }: { report: Report }) {
  return (
    <div className="investigation-page">
      <header className="investigation-hero">
        <div className="breadcrumb"><Link href="/companies">Companies</Link><span>/</span><span>{report.companyName}</span></div>
        <div className="company-title-row"><div><p className="eyebrow">Company outlook</p><h1>{report.companyName}</h1></div><div className="source-count"><span>Records collected</span><strong>{report.recordCount ?? report.evidence.length}</strong></div></div>
      </header>
      <main className="investigation-content">
        <section className="source-rail" aria-label="Collection"><LiveCollection companyId={report.profileId} mode={report.mode} /></section>
        <OutlookPanel report={report} />
        {!report.collecting && report.scoring.dimensions.length > 0 && <section className="strength-section"><div className="strength-score"><span>{report.scoring.name ?? "Signal strength"}</span><strong>{report.scoring.overall ?? "—"}<small>/100</small></strong><p>{report.scoring.label}</p></div><div className="strength-dimensions">{report.scoring.dimensions.map((d) => <div className="strength-row" key={d.label}><span>{d.label}</span><div className="strength-track"><i style={{ width: `${d.score ?? 0}%` }} /></div><strong>{d.score ?? "—"}</strong><small>{d.detail}</small></div>)}</div></section>}
        <EvidenceTable report={report} />
        <footer className="investigation-footer"><strong>About this outlook</strong><p>{report.disclaimer}</p><div className="report-links"><a href={reportUrl(report.profileId)} target="_blank" rel="noreferrer">Open outlook report <span aria-hidden="true">↗</span></a><a href={reportUrl(report.profileId, "pdf")} download>Download PDF</a><a href={reportUrl(report.profileId, "docx")} download>Download Word</a></div></footer>
      </main>
    </div>
  );
}

export function EvidenceTable({ report }: { report: Report }) {
  return (
    <section className="evidence-table-section" aria-labelledby="all-evidence">
      <p className="eyebrow">Evidence</p>
      <h2 id="all-evidence">All evidence ({report.evidence.length})</h2>
      {(report.recordCount ?? report.evidence.length) > report.evidence.length && <p className="lede">{report.recordCount} collected records. Rows that came from one listing or one source response are shown as one item.</p>}
      {report.evidence.length === 0 ? <p className="lede">No public records have been collected for this company yet. Run a live collection to check the public sources.</p> :
        <div className="table-scroll"><table className="evidence-table">
          <thead><tr><th>#</th><th>Published</th><th>First seen</th><th>Source</th><th>Description</th><th>Status</th><th>Record</th></tr></thead>
          <tbody>{report.evidence.map((item) => (
            <tr key={item.obsId} id={`record-${item.number}`} className={item.keyRecord ? "key-record" : undefined}>
              <td>{item.number}</td><td>{when(item.publishedAt)}{item.dated === false && <small className="record-text">collection date (the source gives no publication date)</small>}</td><td>{when(item.firstSeenAt)}</td>
              <td>{item.sourceLabel}</td><td>
                {item.description || item.about}{item.timing && <small> · {item.timing}</small>}
                {item.descriptionSource === "language model" && <small className="record-text">Written by a local language model. Record text: {item.about}</small>}
                {item.records && item.records.length > 1 && <details className="grouped-records"><summary>Show all {item.records.length} records</summary><ul>{item.records.map((member) => (
                  <li key={member.obsId}><a href={member.sourceUrl} target="_blank" rel="noreferrer">{member.title || member.about}</a>{member.keyRecord && <strong> · key record</strong>}</li>
                ))}</ul></details>}
              </td>
              <td>{item.status}</td><td><a href={item.sourceUrl} target="_blank" rel="noreferrer">Original ↗</a></td>
            </tr>
          ))}</tbody>
        </table></div>}
    </section>
  );
}
