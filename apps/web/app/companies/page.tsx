import Link from "next/link";
import { ForecastRefresher } from "@/components/ForecastRefresher";
import { getCompanies } from "@/lib/api";

export default async function CompaniesPage() {
  const companies = await getCompanies();
  return (
    <div className="page">
      <div className="page-intro compact-intro"><p className="eyebrow">Tracked companies</p><h1>Companies</h1><p className="lede">Every tracked company. Companies whose records point to possible upcoming activity are listed first; the rest show their score, “No grouped signal yet” or their collection state.</p></div>
      <ForecastRefresher waiting={companies.some((company) => company.forecastPending || company.collecting)} />
      <section className="company-table" aria-label="Tracked companies">
        <div className="table-head"><span>Company</span><span>Current activity</span><span>Latest change</span><span>Sources used</span><span /></div>
        {companies.map((company) => (
          <Link href={`/companies/${company.id}`} className="company-row" key={company.id}>
            <div className="company-cell"><span className="company-monogram" aria-hidden="true">{company.name.split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase()}</span><span><strong>{company.name}</strong><small>{company.forecast?.headline ?? (company.collecting ? company.collectionLabel ?? "Collecting public records" : company.industry)}</small></span></div>
            <span className={`activity-label${company.collecting || !company.activeSourceFamilies || company.activityState === "No grouped signal yet" ? " quiet" : ""}`}><i aria-hidden="true" />{company.collecting ? company.collectionLabel ?? company.activityState : company.activityState}{!company.collecting && company.activityState === "No grouped signal yet" && company.forecast?.score != null ? ` · ${company.forecast.scoreName ?? "Evidence score"} ${company.forecast.score}/100` : ""}</span>
            <span>{company.latestMeaningfulEvent}</span>
            <span>{company.activeSourceFamilies} {company.activeSourceFamilies === 1 ? "public source" : "different public sources"}</span>
            <span className="row-arrow" aria-hidden="true">→</span>
          </Link>
        ))}
        {!companies.length && <p className="lede">No public records collected yet.</p>}
      </section>
    </div>
  );
}
