// Run with: npm test   (Node's own test runner, no extra packages)
import { test } from "node:test";
import assert from "node:assert/strict";
import { EXAMPLE_CHIPS } from "./examples.ts";

const FILTERS = ["labour", "constitution", "all"] as const;

test("every law has four chips", () => {
  for (const filter of FILTERS) {
    assert.equal(EXAMPLE_CHIPS[filter].length, 4, filter);
  }
});

test("labels are short and complete, so they never need cutting", () => {
  for (const filter of FILTERS) {
    for (const chip of EXAMPLE_CHIPS[filter]) {
      assert.ok(chip.label.length <= 26, chip.label);
      assert.ok(!chip.label.endsWith("…") && !chip.label.endsWith("..."), chip.label);
    }
  }
});

test("labels and questions are different within one law", () => {
  for (const filter of FILTERS) {
    const labels = EXAMPLE_CHIPS[filter].map((chip) => chip.label);
    const questions = EXAMPLE_CHIPS[filter].map((chip) => chip.question);
    assert.equal(new Set(labels).size, labels.length, filter);
    assert.equal(new Set(questions).size, questions.length, filter);
  }
});

test("each chip asks a full question, not its short label", () => {
  for (const filter of FILTERS) {
    for (const chip of EXAMPLE_CHIPS[filter]) {
      assert.ok(chip.question.length > chip.label.length, chip.label);
      assert.ok(chip.question.endsWith("?"), chip.question);
    }
  }
});
