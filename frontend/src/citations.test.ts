// Run with: npm test   (Node's own test runner, no extra packages)
import { test } from "node:test";
import assert from "node:assert/strict";
import { splitAnswer, unitsInText, unitOfSection } from "./citations.ts";

test("one section with sub-parts", () => {
  assert.deepEqual(unitsInText("[Section 163(2)(d)]"), [{ unit: "Section", number: "163" }]);
});

test("a list of sections", () => {
  const numbers = unitsInText("Sections 40, 41, and 45").map((u) => u.number);
  assert.deepEqual(numbers, ["40", "41", "45"]);
});

test("sub-section numbers are not sections", () => {
  assert.deepEqual(unitsInText("[Section 141 (2) and (3)]"), [{ unit: "Section", number: "141" }]);
});

test("Act-named citations under All", () => {
  assert.deepEqual(unitsInText("[Labour Act, Section 7]"), [{ unit: "Section", number: "7" }]);
  assert.deepEqual(unitsInText("[Constitution, Article 18(4)]"), [{ unit: "Article", number: "18" }]);
});

test("schedules and the preamble", () => {
  assert.deepEqual(unitsInText("[Constitution, Schedule 5]"), [{ unit: "Schedule", number: "5" }]);
  assert.deepEqual(unitsInText("[Preamble]"), [{ unit: "Preamble", number: "Preamble" }]);
});

test("splitting an answer keeps all the text", () => {
  const answer = "Yes [Section 31]. Also see [note].";
  const parts = splitAnswer(answer);
  assert.equal(parts.map((p) => p.text).join(""), answer);
  assert.deepEqual(parts.map((p) => p.isCitation), [false, true, false, false, false]);
});

test("section numbers from the API", () => {
  assert.deepEqual(unitOfSection("Schedule 5", "Article"), { unit: "Schedule", number: "5" });
  assert.deepEqual(unitOfSection("17", "Article"), { unit: "Article", number: "17" });
});
