import Link from "next/link";
import { LiveCollection } from "@/components/LiveCollection";
import { CompanySearch } from "@/components/CompanySearch";
import { ForecastRefresher } from "@/components/ForecastRefresher";
import { getDiscoveries } from "@/lib/api";
import type { Company } from "@/lib/types";

function forecastLine(company: Company): string {
  if (company.forecast?.headline) return company.forecast.headline;
  if (company.collecting) return company.collectionLabel ?? "Collecting public records";
  if (!company.activeSourceFamilies) return company.activityState;
  return "The local model is writing the forecast";
}

export default async function OverviewPage() {
  const data = await getDiscoveries();
  const rankingsByCompanyId = new Map(data.rankings.map((ranking) => [ranking.entityRef.split(":").at(-1), ranking]));
  return (
    <div className="page overview-page">
      <div className="page-intro split-intro">
        <div>
          <p className="eyebrow">Company outlook</p>
          <h1>What companies may be preparing next.</h1>
          <p className="lede">SignalMap checks recent public records against each company’s past activity, then estimates what new project or activity the changes may point to, with every record cited.</p>
        </div>
        <div className="queue-summary" aria-label="Queue summary">
          <span>{data.rankings.length}</span>
          <p>{data.rankings.length === 1 ? "company with a signal" : "companies with signals"}</p>
        </div>
      </div>

      <ForecastRefresher waiting={data.companies.some((company) => company.forecastPending || company.collecting)} />
      <CompanySearch />
      <LiveCollection mode={data.mode} />

      <section aria-labelledby="recent-signals">
        <div className="section-heading">
          <div><p className="eyebrow">Recent signals</p><h2 id="recent-signals">Possible upcoming projects</h2></div>
          <span className="updated">Latest public-record findings</span>
        </div>
        {data.companies.map((company, index) => {
          const ranking = rankingsByCompanyId.get(company.id);
          if (!ranking) return <Link href={`/companies/${company.id}`} className="signal-row quiet" key={company.id}>
            <div className="company-monogram" aria-hidden="true">{company.name.split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase()}</div>
            <div className="signal-company"><strong>{company.name}</strong><span>{company.industry}</span></div>
            <div className="signal-change"><span className="column-label">Forecast</span><strong>{forecastLine(company)}</strong></div>
            <div className="signal-meaning"><span className="column-label">Estimated likelihood</span><strong>{company.forecast?.score != null ? `${company.forecast.score}/100 · ${company.forecast.band}${company.forecast.provisional ? " (provisional)" : ""}` : company.activeSourceFamilies ? "Scoring the records" : "Scored once records arrive"}</strong><span className="source-line">{company.collecting ? (company.activeSourceFamilies ? `${company.collectionLabel ?? "Collecting"}; records so far in ${company.activeSourceFamilies} public ${company.activeSourceFamilies === 1 ? "source" : "sources"}` : "No records collected yet") : company.activeSourceFamilies ? `${company.forecast?.scoreName ?? "Evidence score"} from records in ${company.activeSourceFamilies} public ${company.activeSourceFamilies === 1 ? "source" : "sources"}; no grouped signal yet` : "No records collected yet"}</span></div>
            <div className="investigate-link">Open outlook <span aria-hidden="true">→</span></div>
          </Link>;
          return <Link href={`/companies/${company.id}`} className="signal-row" key={company.id}>
            <div className="company-monogram" aria-hidden="true">{company.name.split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase()}</div>
            <div className="signal-company"><strong>{company.name}</strong><span>{company.industry} · priority {String(index + 1).padStart(2, "0")}</span></div>
            <div className="signal-change"><span className="column-label">Forecast</span><strong>{forecastLine(company)}</strong><span className="source-line">Records from {ranking.independentSources} different public sources</span></div>
            <div className="signal-meaning"><span className="column-label">Estimated likelihood</span><strong>{company.collecting ? company.forecast?.score != null ? `${company.forecast.score}/100 · ${company.forecast.band} (provisional)` : "Scored when its checks finish" : ranking.signalStrength ? `${ranking.signalStrength.overall}/100 · ${ranking.signalStrength.label}` : "Check the records"}</strong><span className="source-line">{ranking.baselineReady ? "Compared with past activity" : "Still collecting enough history"}</span></div>
            <div className="investigate-link">Open outlook <span aria-hidden="true">→</span></div>
          </Link>;
        })}
        {!data.companies.length && <p className="lede">No outlooks yet. Collection may still be running, or the collected records may not meet the threshold. Findings appear here when records from independent sources qualify.</p>}
      </section>

      <section className="method-strip" aria-label="How SignalMap works">
        <div><span>01</span><strong>Observe</strong><p>Collect public records without probing company systems.</p></div>
        <div><span>02</span><strong>Compare</strong><p>Check what changed against the company’s own history.</p></div>
        <div><span>03</span><strong>Connect</strong><p>Group records about the same company from different public sources.</p></div>
        <div><span>04</span><strong>Check</strong><p>Show the public records behind every possible explanation.</p></div>
      </section>
    </div>
  );
}
