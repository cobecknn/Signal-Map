export type CollectionOutcome = "done" | "partial" | "failed";

// The focused collector returns failures separately; the universe collector
// includes them alongside successful source runs.
export function collectionOutcome(value: unknown): CollectionOutcome {
  if (!value || typeof value !== "object" || !("results" in value) || !Array.isArray(value.results)) {
    throw new Error("Invalid collection response");
  }
  const errors = "errors" in value && Array.isArray(value.errors) ? value.errors.length : 0;
  let succeeded = 0;
  let failed = errors;
  for (const result of value.results) {
    if (!result || typeof result !== "object") throw new Error("Invalid source result");
    if (result.status === "failed") failed += 1;
    else if ((result.status === "ok" || result.status === undefined) && typeof result.fetched === "number") succeeded += 1;
    else throw new Error("Invalid source result");
  }
  if (!succeeded) return "failed";
  return failed || ("status" in value && value.status === "partial") ? "partial" : "done";
}
