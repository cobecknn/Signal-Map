import assert from "node:assert/strict";
import test from "node:test";
import { addCompanyUrl, citationParts, reportUrl } from "./report.ts";

test("report links go through the API proxy with the chosen format", () => {
  assert.equal(reportUrl("general-motors"), "/api/companies/general-motors/report?format=html");
  assert.equal(reportUrl("general-motors", "markdown"), "/api/companies/general-motors/report?format=markdown");
  assert.equal(reportUrl("general-motors", "pdf"), "/api/companies/general-motors/report?format=pdf");
  assert.equal(reportUrl("general-motors", "docx"), "/api/companies/general-motors/report?format=docx");
});

test("company ids are encoded and required", () => {
  assert.equal(reportUrl("a/b c"), "/api/companies/a%2Fb%20c/report?format=html");
  assert.throws(() => reportUrl(" "));
});

test("citations are split out of narrative text", () => {
  assert.deepEqual(citationParts("Grant issued [1][2]. Later [3]."), ["Grant issued ", 1, 2, ". Later ", 3, "."]);
  assert.deepEqual(citationParts("No citations"), ["No citations"]);
});

test("adding a company sends the name and optional website", () => {
  assert.equal(addCompanyUrl(" Apple Inc. ", ""), "/api/companies?name=Apple+Inc.");
  assert.equal(addCompanyUrl("Apple", "apple.com"), "/api/companies?name=Apple&domain=apple.com");
});
