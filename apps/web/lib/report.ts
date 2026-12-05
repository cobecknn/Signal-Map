export type ReportFormat = "html" | "markdown" | "json" | "pdf" | "docx";

// Reports are built by the API (packages/reporting) and reached through the /api proxy.
export function reportUrl(companyId: string, format: ReportFormat = "html"): string {
  if (!companyId.trim()) throw new Error("A company is required for a report");
  return `/api/companies/${encodeURIComponent(companyId)}/report?format=${format}`;
}

// Splits "text [1][2]." into plain text and citation numbers for linking.
export function citationParts(paragraph: string): Array<string | number> {
  return paragraph.split(/\[(\d+)\]/).map((part, index) => (index % 2 ? Number(part) : part)).filter((part) => part !== "");
}

export function addCompanyUrl(name: string, website: string): string {
  const query = new URLSearchParams({ name: name.trim() });
  if (website.trim()) query.append("domain", website.trim());
  return `/api/companies?${query}`;
}
