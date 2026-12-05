import { notFound } from "next/navigation";
import { InvestigationView } from "@/components/InvestigationView";
import { OutlookView } from "@/components/OutlookView";
import { findInvestigation, findReport } from "@/lib/api";

export default async function CompanyPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [investigation, report] = await Promise.all([findInvestigation(id), findReport(id)]);
  if (investigation) return <InvestigationView data={investigation} report={report} />;
  if (report) return <OutlookView report={report} />;
  notFound();
}
