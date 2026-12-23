// Run with: npm test
import { test } from "node:test";
import assert from "node:assert/strict";
import { chipsForBracket, numberSources, refusalExplanation, toBlocks, toTokens, withoutDisclaimer } from "./answerText.ts";
import type { Section } from "./api.ts";

const UNITS = { labour: "Section", constitution: "Article" };

function section(act: string, number: string): Section {
  const name = act === "labour" ? "Labour Act, Section " : "Constitution, Article ";
  return { act, act_name: "", number, label: name + number, title: "", heading: "", chapter: "", text: "" };
}

test("the disclaimer is removed (it is shown once in the footer)", () => {
  assert.equal(withoutDisclaimer("Yes [Section 7].\n\nThis is information, not legal advice."), "Yes [Section 7].");
});

test("sources are numbered by first mention and collect every cited sub-section", () => {
  const answer = "One day [Section 144(1)(a)]. Seven days [Section 144(1)(b)]. Pay [Section 6].";
  const sources = numberSources(answer, [section("labour", "6"), section("labour", "144")], UNITS);
  assert.deepEqual(sources.map((s) => s.section.number), ["144", "6"]);
  assert.deepEqual(sources[0].partsList, [["1", "a"], ["1", "b"]]);
  assert.deepEqual(sources[1].partsList, []);
});

test("each chip highlights only the sub-section its bracket names", () => {
  const answer = "One day [Section 144(1)(a)]. Seven days [Section 144(1)(b)].";
  const sources = numberSources(answer, [section("labour", "144")], UNITS);
  const chips = chipsForBracket("[Section 144(1)(b)]", sources, UNITS);
  assert.equal(chips.length, 1);
  assert.equal(chips[0].source.index, 1);
  assert.deepEqual(chips[0].parts, ["1", "b"]);
});

test("a bracket that names no real section gives no chip", () => {
  const sources = numberSources("[Section 7]", [section("labour", "7")], UNITS);
  assert.deepEqual(chipsForBracket("[Section 999]", sources, UNITS), []);
});

test("Section and Article with the same number are told apart under Both laws", () => {
  const answer = "[Labour Act, Section 18] and [Constitution, Article 18(4)]";
  const sources = numberSources(answer, [section("labour", "18"), section("constitution", "18")], UNITS);
  assert.deepEqual(sources.map((s) => s.section.label), ["Labour Act, Section 18", "Constitution, Article 18"]);
  assert.deepEqual(sources[1].partsList, [["4"]]);
});

test("bullets, paragraphs and bold", () => {
  const blocks = toBlocks("The notice is:\n\n*   One day [Section 144(1)(a)].\n*   Seven days.\n\nDone.");
  assert.deepEqual(blocks.map((b) => b.kind), ["paragraph", "list", "paragraph"]);
  assert.deepEqual(toTokens("a **b** [Section 1]").map((t) => t.kind), ["text", "bold", "text", "bracket"]);
});

test("a refusal's explanation is what follows the refusal sentence", () => {
  const answer = "The provided sections of the Labour Act do not answer this question.\n\nThe nearest sections are about leave.\n\nThis is information, not legal advice.";
  assert.equal(refusalExplanation(answer), "The nearest sections are about leave.");
});
