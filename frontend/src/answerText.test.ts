// Run with: npm test
import { test } from "node:test";
import assert from "node:assert/strict";
import { cardLabels, openToRead, previewText, chipsForCitation, citedKeys, citesBothLaws, fullLabel, isCitationOnly, numberSources, pointersNotGiven, refusalChips, refusalExplanation, shortLabel, toBlocks, toTokens, withoutDisclaimer } from "./answerText.ts";
import type { Section } from "./api.ts";
import { readFileSync } from "node:fs";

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
  const chips = chipsForCitation("[Section 144(1)(b)]", sources, UNITS);
  assert.equal(chips.length, 1);
  assert.equal(chips[0].source.index, 1);
  assert.deepEqual(chips[0].parts, ["1", "b"]);
});

test("a bracket that names no real section gives no chip", () => {
  const sources = numberSources("[Section 7]", [section("labour", "7")], UNITS);
  assert.deepEqual(chipsForCitation("[Section 999]", sources, UNITS), []);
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

// ---------- Citations outside brackets, and the examples shared with the Python tests ----------

test("every shared citation case is read the same way as metrics.cited_units", () => {
  const path = new URL("../../tests/citation_cases.json", import.meta.url);
  const cases: { text: string; filter: string; cited: string[] }[] = JSON.parse(readFileSync(path, "utf8")).cases;
  assert.ok(cases.length > 0);
  for (const item of cases) {
    assert.deepEqual([...citedKeys(item.text, item.filter)].sort(), item.cited, item.text);
  }
});

test("a citation in round brackets keeps its words and gets a chip", () => {
  const answer = "Leave is 98 days (Section 45).";
  assert.deepEqual(toTokens(answer).map((t) => t.kind), ["text", "mention", "text"]);
  assert.equal(toTokens(answer)[1].text, "Section 45");
  const sources = numberSources(answer, [section("labour", "45")], UNITS);
  const chips = chipsForCitation("Section 45", sources, UNITS);
  assert.equal(chips.length, 1);
  assert.equal(chips[0].source.index, 1);
});

test("sources are numbered in reading order across brackets and mentions", () => {
  // Constitution row 38: "Schedule-6" is named in the text, the Article in brackets
  const answer = "Matters in Schedule-6 need the provinces' consent [Article 274].";
  const sources = numberSources(answer, [section("constitution", "274"), section("constitution", "Schedule 6")], UNITS);
  assert.deepEqual(sources.map((s) => s.section.number), ["Schedule 6", "274"]);
});

test("a mention inside bold stays bold", () => {
  const tokens = toTokens("**Section 45** gives leave.");
  assert.deepEqual(tokens.map((t) => [t.kind, t.bold ?? false]), [["mention", true], ["text", false]]);
});

test("a list with a repeated unit word is one mention", () => {
  assert.deepEqual(toTokens("See Section 52(6), Section 53(6) too").map((t) => t.text), ["See ", "Section 52(6), Section 53(6)", " too"]);
});

// ---------- A citation alone on its own line joins the sentence before it ----------

test("a citation in its own paragraph joins the end of the paragraph before it", () => {
  // The shape of the Both laws answers, e.g. Labour row 12 under "all"
  const answer = "You must also inform the concerned Labour Office.\n\n[Labour Act, Section 121]";
  assert.deepEqual(toBlocks(answer), [{ kind: "paragraph", text: "You must also inform the concerned Labour Office. [Labour Act, Section 121]" }]);
});

test("a citation alone after a list joins the last bullet", () => {
  const blocks = toBlocks("The notice is:\n\n*   One day.\n*   Seven days.\n\n[Section 144]");
  assert.deepEqual(blocks.map((b) => b.kind), ["paragraph", "list"]);
  assert.deepEqual(blocks[1], { kind: "list", items: ["One day.", "Seven days. [Section 144]"] });
});

test("a citation on its own line inside a list keeps the list", () => {
  const blocks = toBlocks("*   One day.\n[Section 144(1)(a)]\n*   Seven days [Section 144(1)(b)].");
  assert.deepEqual(blocks, [{ kind: "list", items: ["One day. [Section 144(1)(a)]", "Seven days [Section 144(1)(b)]."] }]);
});

test("only a line of citations counts as a lone citation", () => {
  assert.equal(isCitationOnly("[Labour Act, Section 45]"), true);
  assert.equal(isCitationOnly("[Section 31] [Section 19]."), true);
  assert.equal(isCitationOnly("[note]"), false);
  assert.equal(isCitationOnly("Leave is paid [Section 45]."), false);
  // A citation that is the whole answer has nothing before it, so it stays
  assert.deepEqual(toBlocks("[Section 45]"), [{ kind: "paragraph", text: "[Section 45]" }]);
});

// ---------- Citation buttons: one per sub-section, labelled with the place in the law ----------

test("one citation naming several sub-sections gives one button each, without repeats", () => {
  const answer = "Apply within seven days, and it is settled in fifteen [Section 77(5), 77(6), 77(5)].";
  const sources = numberSources(answer, [section("labour", "77")], UNITS);
  assert.deepEqual(sources[0].partsList, [["5"], ["6"]]);
  const chips = chipsForCitation("[Section 77(5), 77(6), 77(5)]", sources, UNITS);
  assert.deepEqual(chips.map((chip) => chip.parts), [["5"], ["6"]]);
  assert.equal(chips[0].source, chips[1].source);
});

test("what the scoring counts does not change: citedKeys still gives one key per section", () => {
  assert.deepEqual([...citedKeys("[Section 77(5), 77(6)]", "labour")], ["77"]);
});

test("button labels: the place in the law; Sec. / Art. when both laws are cited or no sub-section is named", () => {
  const s77 = section("labour", "77");
  const a17 = section("constitution", "17");
  assert.equal(shortLabel(s77, ["5"], UNITS, false), "77(5)");
  assert.equal(shortLabel(s77, ["1", "a"], UNITS, false), "77(1)(a)");
  assert.equal(shortLabel(s77, [], UNITS, false), "Sec. 77");
  assert.equal(shortLabel(s77, [], UNITS, true), "Sec. 77");
  assert.equal(shortLabel(a17, [], UNITS, false), "Art. 17");
  assert.equal(shortLabel(s77, ["5"], UNITS, true), "Sec. 77(5)");
  assert.equal(shortLabel(a17, ["2"], UNITS, true), "Art. 17(2)");
  assert.equal(shortLabel(section("constitution", "Schedule 5"), [], UNITS, false), "Sch. 5");
  assert.equal(shortLabel(section("constitution", "Schedule 5"), [], UNITS, true), "Sch. 5");
  assert.equal(shortLabel(section("constitution", "Preamble"), [], UNITS, true), "Preamble");
  assert.equal(fullLabel(s77, ["5"]), "Labour Act, Section 77(5)");
});

test("both laws are detected from the cited sources, not from the filter", () => {
  const both = numberSources("[Labour Act, Section 18] [Constitution, Article 34]", [section("labour", "18"), section("constitution", "34")], UNITS);
  assert.equal(citesBothLaws(both), true);
  const one = numberSources("[Section 18]", [section("labour", "18")], UNITS);
  assert.equal(citesBothLaws(one), false);
});

test("a source card shows the same labels as its buttons", () => {
  const answer = "Whole [Section 77]. Parts [Section 77(5)] and [Section 77(6)].";
  const sources = numberSources(answer, [section("labour", "77")], UNITS);
  assert.deepEqual(cardLabels(sources[0], UNITS, false), ["Sec. 77", "77(5)", "77(6)"]);
  const onlyParts = numberSources("[Section 77(6)]", [section("labour", "77")], UNITS);
  assert.deepEqual(cardLabels(onlyParts[0], UNITS, false), ["77(6)"]);
});

// ---------- Source card previews: the cited part, or an honest "Open to read" ----------

test("a whole-section citation shows no preview; a cited sub-section shows its own text", () => {
  const s77 = section("labour", "77");
  s77.text = "77. Direction to stop the work: (1) The Office may stop the work.\n(2) The employer may apply within seven days.";
  s77.title = "Direction to stop the work";
  const whole = numberSources("[Section 77]", [s77], UNITS);
  assert.equal(previewText(whole[0]), null);
  const part = numberSources("[Section 77(2)]", [s77], UNITS);
  assert.equal(previewText(part[0]), "(2) The employer may apply within seven days.");
  const missing = numberSources("[Section 77(9)]", [s77], UNITS);
  assert.equal(previewText(missing[0]), null);
});

test("the Open to read words match the kind of unit", () => {
  assert.equal(openToRead(section("labour", "77"), UNITS), "Open to read the section");
  assert.equal(openToRead(section("constitution", "17"), UNITS), "Open to read the article");
  assert.equal(openToRead(section("constitution", "Schedule 5"), UNITS), "Open to read the schedule");
  assert.equal(openToRead(section("constitution", "Preamble"), UNITS), "Open to read the Preamble");
});

test("refusal chips: the sections the explanation names (if sent) first, then search order, no repeats, at most 5", () => {
  const given = ["64", "164", "78", "170", "87", "84", "76"].map((n) => section("constitution", n));
  const named76 = { ...section("constitution", "76"), was_given: true };
  const named87 = { ...section("constitution", "87"), was_given: true };
  const notSent = { ...section("constitution", "99"), was_given: false };
  assert.deepEqual(refusalChips([named87, named76, notSent], given).map((s) => s.number), ["87", "76", "64", "164", "78"]);
  assert.deepEqual(pointersNotGiven([named87, named76, notSent]).map((s) => s.number), ["99"]);
  // a named section already in the search's top ones is not shown twice
  assert.deepEqual(refusalChips([{ ...section("constitution", "164"), was_given: true }], given).map((s) => s.number), ["164", "64", "78", "170", "87"]);
  // nothing named, only unsent ones, or an older response without the field: search order
  for (const pointers of [[], [notSent], undefined]) {
    assert.deepEqual(refusalChips(pointers, given).map((s) => s.number), ["64", "164", "78", "170", "87"]);
  }
  assert.equal(refusalChips(undefined, given.slice(0, 2)).length, 2);
});
