import { ActivityChart } from "./ActivityChart";
import { citationParts } from "@/lib/report";
import type { Report } from "@/lib/types";

export function OutlookPanel({ report }: { report: Report }) {
  const { outlook } = report;
  if (report.collecting) return (
    <section className="outlook-panel" aria-labelledby="outlook-heading">
      <div className="outlook-facts">
        <p className="eyebrow">Outlook</p>
        <h2 id="outlook-heading">{outlook.text.headline}</h2>
        <p>{outlook.text.summary}</p>
      </div>
    </section>
  );
  return (
    <section className="outlook-panel" aria-labelledby="outlook-heading">
      <div className="outlook-facts">
        <p className="eyebrow">Outlook</p>
        {report.provisional && <p className="provisional-note">{report.provisional}</p>}
        <h2 id="outlook-heading">{outlook.text.headline}</h2>
        <dl>
          <div><dt>Estimated likelihood</dt><dd><span className="likelihood-band">{outlook.likelihood.score == null ? outlook.likelihood.band : `${outlook.likelihood.band} · ${outlook.likelihood.score}/100`}</span>{outlook.text.likelihood}</dd></div>
          <div><dt>Activity trend</dt><dd>{outlook.text.trend}</dd></div>
          <div><dt>Stage</dt><dd>{outlook.text.stage}</dd></div>
          <div><dt>What to watch for next</dt><dd><ul>{outlook.text.watchFor.map((item) => <li key={item}>{item}</li>)}</ul></dd></div>
        </dl>
        {outlook.trend.history.length > 0 && <div className="outlook-trends">
          <h3>Activity over time</h3>
          <ActivityChart data={{ historicalAverage: outlook.trend.historicalAverage ?? 0, history: outlook.trend.history.map((point, index, all) => ({ ...point, current: index === all.length - 1 })) }} />
          {!!outlook.trend.bySource?.length && <table className="trend-table"><thead><tr><th>Source</th><th>Last 6 months</th><th>6 months before</th><th>Trend</th><th>Latest</th></tr></thead>
            <tbody>{outlook.trend.bySource.map((row) => <tr key={row.source}><td>{row.source}</td><td>{row.recent}</td><td>{row.earlier}</td><td className={`trend-${row.change}`}>{row.change === "up" ? "Rising" : row.change === "down" ? "Falling" : "Steady"}</td><td>{row.latest}</td></tr>)}</tbody></table>}
          {!!outlook.trend.byYear?.length && <p className="trend-years">Public changes by year: {outlook.trend.byYear.map((row) => `${row.year} ${row.count}`).join(" · ")}</p>}
        </div>}
        {!!outlook.coverage?.length && <div className="outlook-trends">
          <h3>Sources checked</h3>
          <table className="trend-table"><thead><tr><th>Source</th><th>Result of the latest collection</th></tr></thead>
            <tbody>{outlook.coverage.map((row) => <tr key={row.sourceId}><td>{row.source}</td><td className={row.found ? undefined : "coverage-empty"}>{row.status}</td></tr>)}</tbody></table>
        </div>}
        <p className="outlook-caveat">{outlook.text.caveat}{outlook.text.note ? ` ${outlook.text.note}` : ""}</p>
      </div>
      <div className="outlook-narrative">
        <span className="classification inferred">{report.narrativeMode === "llm" ? "Written by a local language model (Qwen) from the cited records" : "Written from fixed rules and the cited records"}</span>
        {report.narrativeParagraphs.map((paragraph) => (
          <p key={paragraph}>{citationParts(paragraph).map((part, index) => typeof part === "number"
            ? <a key={index} href={`#record-${part}`} className="citation">[{part}]</a>
            : <span key={index}>{part}</span>)}</p>
        ))}
      </div>
    </section>
  );
}
