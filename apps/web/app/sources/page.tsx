import { getSources } from "@/lib/api";

export default async function SourcesPage() {
  const sources = await getSources();
  return (
    <div className="page sources-page">
      <div className="page-intro compact-intro"><p className="eyebrow">Sources used</p><h1>Where the evidence came from</h1><p className="lede">These are the public sources used in the signals you can currently see. A record can establish one fact, but it cannot prove a company&apos;s plans on its own.</p></div>
      <div className="source-list">
        {sources.map((source, index) => (
          <article className="source-explainer" key={source.id}>
            <span className="source-index">0{index + 1}</span>
            <div><h2>{source.label}</h2><p>{source.description}</p></div>
            <div className="source-status"><span>How it is used</span><strong><i aria-hidden="true" />{source.status}</strong></div>
          </article>
        ))}
      </div>
      <aside className="source-note"><strong>Why more than one source matters</strong><p>Several records from the same place can repeat the same fact. A finding is more useful when different public sources report related changes.</p></aside>
    </div>
  );
}
