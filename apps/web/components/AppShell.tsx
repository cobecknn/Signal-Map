import Link from "next/link";
import type { ReactNode } from "react";

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="app-shell">
      <header className="site-header">
        <Link className="brand" href="/" aria-label="SignalMap overview">
          <span className="brand-mark" aria-hidden="true">S</span>
          <span>SignalMap</span>
        </Link>
        <nav aria-label="Primary navigation">
          <Link href="/">Signals</Link>
          <Link href="/companies">Companies</Link>
          <Link href="/sources">Sources</Link>
        </nav>
        <div className="dataset-pill"><span aria-hidden="true" /> Public records</div>
      </header>
      <main>{children}</main>
    </div>
  );
}
