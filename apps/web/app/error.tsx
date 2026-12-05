"use client";

export default function ErrorState({ reset }: { reset: () => void }) {
  return <div className="page error-state"><p className="eyebrow">Temporarily unavailable</p><h1>SignalMap could not load the latest public records.</h1><p>The local service may still be starting. Run <code>npm run dev</code> from the repository root if it is not already running, then try again.</p><button onClick={reset}>Try again</button></div>;
}
