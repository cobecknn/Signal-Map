import type { HistoryPoint } from "@/lib/types";

export function ActivityChart({ data }: { data: { history: HistoryPoint[]; historicalAverage: number } }) {
  if (!data.history.length) {
    return <p className="chart-empty">No activity history has been saved yet.</p>;
  }
  const step = Math.max(1, Math.ceil(Math.max(...data.history.map((point) => point.count), data.historicalAverage) / 3));
  const max = step * 3;
  return (
    <div className="activity-chart" role="img" aria-label={`Saved activity history: ${data.history.map((point) => `${point.period} ${point.count}`).join(", ")}. Recent average: ${data.historicalAverage}.`}>
      <div className="chart-scale" aria-hidden="true">{[3, 2, 1, 0].map((tick) => <span key={tick}>{tick * step}</span>)}</div>
      <div className="chart-plot" style={{ gridTemplateColumns: `repeat(${data.history.length}, minmax(0, 1fr))` }}>
        <div className="average-line" style={{ bottom: `${(data.historicalAverage / max) * 100}%` }}><span>recent average</span></div>
        {data.history.map((point) => (
          <div className={`bar-column${point.current ? " current" : ""}`} key={point.period}>
            <span className="bar-value" style={{ bottom: `${(point.count / max) * 100}%` }}>{point.count}</span>
            <span className="bar" style={{ height: `${(point.count / max) * 100}%` }} />
            <span className="bar-label">{point.period}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
