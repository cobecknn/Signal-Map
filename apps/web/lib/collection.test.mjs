import assert from "node:assert/strict";
import test from "node:test";
import { collectionOutcome } from "./collection.ts";

test("focused collection handles complete, partial and total source failures", () => {
  assert.equal(collectionOutcome({ results: [{ fetched: 0 }], errors: [], status: "ok" }), "done");
  assert.equal(collectionOutcome({ results: [{ fetched: 3 }], errors: [{ sourceId: "fcc" }], status: "partial" }), "partial");
  assert.equal(collectionOutcome({ results: [], errors: [{ sourceId: "fcc" }], status: "partial" }), "failed");
});

test("universe collection checks each source result", () => {
  assert.equal(collectionOutcome({ results: [{ status: "ok", fetched: 0 }] }), "done");
  assert.equal(collectionOutcome({ results: [{ status: "ok", fetched: 4 }, { status: "failed" }] }), "partial");
  assert.equal(collectionOutcome({ results: [{ status: "failed" }] }), "failed");
  assert.equal(collectionOutcome({ results: [] }), "failed");
});

test("unexpected responses never report successful collection", () => {
  for (const value of [null, {}, { results: null }, { results: [null] }, { results: [{}] }, { results: [{ status: "pending" }] }]) {
    assert.throws(() => collectionOutcome(value));
  }
});
