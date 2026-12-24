// Run with: npm test
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { findCited, reflowSection } from "./reflow.ts";

const SECTION_45 = `45. Maternity leave: (1) A pregnant female labour shall get a maternity leave of a
total of fourteen weeks before or after delivery.
(2) A pregnant labour shall compulsorily take leave from at least two
weeks before the expected date of delivery.
(3) A female labour who takes the maternity leave referred to in sub-
section (1) shall get full remuneration for sixty days.
(7) If a male labour's wife is going to deliver a baby, he shall get paid
maternity care leave for a period of fifteen days.`;

test("the heading is removed and clauses become paragraphs", () => {
  const paragraphs = reflowSection(SECTION_45, "Maternity leave");
  assert.equal(paragraphs[0].text.startsWith("(1) A pregnant"), true);
  assert.deepEqual(paragraphs.map((p) => p.marker), ["1", "2", "3"]);
});

test("PDF line breaks are joined, and a line-end hyphen is kept without a space", () => {
  const third = reflowSection(SECTION_45, "Maternity leave")[2];
  assert.equal(third.text.includes("referred to in sub-section (1) shall"), true);
  assert.equal(third.text.includes("\n"), false);
});

test("a clause out of order is not a new paragraph", () => {
  // (7) comes after (3): it stays joined, so a reference like "(7) of Section 30" is never split off
  const paragraphs = reflowSection(SECTION_45, "Maternity leave");
  assert.equal(paragraphs.length, 3);
  assert.equal(paragraphs[2].text.includes("(7) If a male"), true);
});

test("a title over two lines is removed", () => {
  const text = "14. Continuity of existence despite change in\nownership: (1) In the case of a change.\n(2) For the purpose.";
  const paragraphs = reflowSection(text, "Continuity of existence despite change in ownership");
  assert.equal(paragraphs[0].text, "(1) In the case of a change.");
});

const SECTION_WITH_PARTS = `12. Example: (1) First clause.
(2) Second clause with parts:
(a) part a,
(b) part b with a
long line,
Provided that a proviso to clause (2).
(3) Third clause.`;

test("sub-clauses and provisos", () => {
  const paragraphs = reflowSection(SECTION_WITH_PARTS, "Example");
  assert.deepEqual(paragraphs.map((p) => p.kind), ["clause", "clause", "subclause", "subclause", "proviso", "clause"]);
  assert.equal(paragraphs[3].text, "(b) part b with a long line,");
});

test("finding a cited clause includes its sub-clauses and provisos", () => {
  const paragraphs = reflowSection(SECTION_WITH_PARTS, "Example");
  assert.deepEqual(findCited(paragraphs, ["2"]), [1, 4]);
  assert.deepEqual(findCited(paragraphs, ["3"]), [5, 5]);
});

test("finding a cited sub-clause", () => {
  const paragraphs = reflowSection(SECTION_WITH_PARTS, "Example");
  assert.deepEqual(findCited(paragraphs, ["2", "b"]), [3, 3]);
});

test("nothing is highlighted when the citation has no sub-section or it does not exist", () => {
  const paragraphs = reflowSection(SECTION_WITH_PARTS, "Example");
  assert.equal(findCited(paragraphs, []), null);
  assert.equal(findCited(paragraphs, ["9"]), null);
  assert.equal(findCited(paragraphs, ["2", "z"]), null);
});

test("Explanation definitions are not main clauses (Labour Act Section 85)", () => {
  const text = `85. Construction: (1) The obligations shall be as follows:
(a) To provide tools,
Explanation: For the purpose of this Section, -
(1) "Construction work" means building.
(2) "Construction labour" means a labour.
(3) Any person who takes a contract shall be the employer.`;
  const paragraphs = reflowSection(text, "Construction");
  assert.deepEqual(paragraphs.map((p) => p.kind + ":" + (p.marker ?? "")),
    ["clause:1", "subclause:a", "proviso:", "provisoItem:1", "provisoItem:2", "clause:3"]);
  assert.deepEqual(findCited(paragraphs, ["3"]), [5, 5]);
});

// On the real texts: every word is kept, in order (only the heading is removed)
for (const name of ["labour_act_2074_ready", "constitution_2072_ready"]) {
  test("no word is lost or moved: " + name, () => {
    const sections = JSON.parse(readFileSync(new URL("../../data/clean/" + name + ".json", import.meta.url), "utf8"));
    for (const s of sections) {
      if (s.section_no.startsWith("Schedule ")) {
        continue; // their title line sits after a note and is removed on purpose
      }
      const got = reflowSection(s.text, s.section_title).map((p) => p.text).join(" ").split(/\s+/).filter(Boolean);
      const all = s.text.replace(/-\n(?!\()/g, "-").split(/\s+/).filter(Boolean);
      assert.deepEqual(got, all.slice(all.length - got.length), "Section " + s.section_no);
    }
  });
}

test("the real Section 45(7) of the Labour Act is found", () => {
  const sections = JSON.parse(readFileSync(new URL("../../data/clean/labour_act_2074_ready.json", import.meta.url), "utf8"));
  const s45 = sections.find((s: { section_no: string }) => s.section_no === "45");
  const paragraphs = reflowSection(s45.text, s45.section_title);
  const cited = findCited(paragraphs, ["7"]);
  assert.notEqual(cited, null);
  assert.equal(paragraphs[cited![0]].text.includes("fifteen days"), true);
});

// ---------- Lettered lists that continue after a proviso or a nested numbered list ----------

function realUnit(file: string, number: string) {
  const sections = JSON.parse(readFileSync(new URL("../../data/clean/" + file + ".json", import.meta.url), "utf8"));
  const s = sections.find((x: { section_no: string }) => x.section_no === number);
  return reflowSection(s.text, s.section_title);
}

function citedText(paragraphs: ReturnType<typeof reflowSection>, parts: string[]): string | null {
  const range = findCited(paragraphs, parts);
  if (range === null) {
    return null;
  }
  return paragraphs.slice(range[0], range[1] + 1).map((p) => p.text).join(" ");
}

test("Section 2(m) is found: the proviso after (e) ends when (f) starts", () => {
  const section2 = realUnit("labour_act_2074_ready", "2");
  assert.equal(citedText(section2, ["m"])?.startsWith('(m) "Employer" means'), true);
  assert.equal(citedText(section2, ["f"])?.startsWith("(f) “Prescribed”"), true);
  assert.equal(citedText(section2, ["l"])?.startsWith('(l) "Main employer"'), true);
  assert.equal(citedText(section2, ["x"])?.startsWith('(x) "Labour" means'), true);
  // (e) keeps its proviso apart from (f): the proviso is a separate paragraph, not inside (f)
  assert.equal(citedText(section2, ["f"])?.includes("Provided that"), false);
});

test("Section 2(o) owns its numbered list (1)-(4), and the letters go on with (p)", () => {
  const section2 = realUnit("labour_act_2074_ready", "2");
  const o = citedText(section2, ["o"]) ?? "";
  assert.equal(o.startsWith('(o) "Employment period"'), true);
  assert.equal(o.includes("(4) Period of leave taken for medical treatment"), true);
  assert.equal(citedText(section2, ["o", "3"])?.startsWith("(3) Period of unpaid leave"), true);
  assert.equal(citedText(section2, ["p"])?.startsWith("(p)"), true);
});

test("a lettered list after a proviso is found (Section 72(1)(e))", () => {
  const section72 = realUnit("labour_act_2074_ready", "72");
  assert.equal(citedText(section72, ["1", "e"])?.startsWith("(e) To prepare a manual"), true);
});

test("Article 51: the policy groups (a) to (n) each own their numbered list", () => {
  const article51 = realUnit("constitution_2072_ready", "51");
  assert.equal(citedText(article51, ["h", "3"])?.startsWith("(3)"), true);
  assert.equal(citedText(article51, ["i"])?.startsWith("(i) Policies relating to Labour and Employment"), true);
});

test("an unclear citation highlights nothing: Article 51(8) could be the (8) of several groups", () => {
  const article51 = realUnit("constitution_2072_ready", "51");
  assert.equal(findCited(article51, ["8"]), null);
  // the same number under one named group is clear
  assert.equal(citedText(article51, ["h", "8"])?.startsWith("(8)"), true);
});

test("a bare letter that several clauses have is unclear too (Section 163(a)), but 163(2)(a) is clear", () => {
  const section163 = realUnit("labour_act_2074_ready", "163");
  assert.equal(findCited(section163, ["a"]), null);
  assert.notEqual(findCited(section163, ["2", "a"]), null);
});

test("(1) that is both a main clause and a nested item: the main clause wins", () => {
  // No real section has this, so a small made-up one: clause (1), lettered (a) with its own (1), clause (2)
  const text = "9. Example: (1) The main clause one.\n(a) A lettered group:\n(1) a nested item one,\n(2) a nested item two.\n(2) The main clause two.";
  const paragraphs = reflowSection(text, "Example");
  assert.deepEqual(paragraphs.map((p) => p.kind + ":" + p.marker), ["clause:1", "subclause:a", "item:1", "item:2", "clause:2"]);
  assert.equal(citedText(paragraphs, ["1"])?.startsWith("(1) The main clause one."), true);
  assert.equal(citedText(paragraphs, ["1", "a", "1"]), "(1) a nested item one,");
  assert.equal(citedText(paragraphs, ["2"]), "(2) The main clause two.");
});

test("Schedule 1 numbers its steps straight through the lettered groups", () => {
  const schedule1 = realUnit("constitution_2072_ready", "Schedule 1");
  assert.equal(citedText(schedule1, ["6"])?.startsWith("(6) From AB mark off AH"), true);
  assert.equal(citedText(schedule1, ["b"])?.startsWith("(b) Method of making the moon"), true);
});

test("Article 39(5) is found although the source text has '5)' without its bracket", () => {
  const article39 = realUnit("constitution_2072_ready", "39");
  assert.equal(citedText(article39, ["5"])?.startsWith("5) No child shall be subjected to child marriage"), true);
  assert.equal(citedText(article39, ["10"])?.startsWith("(10) Any act contrary"), true);
});

test("a lettered item inside a proviso is found under its clause (Article 114(2)(b))", () => {
  const article114 = realUnit("constitution_2072_ready", "114");
  assert.equal(citedText(article114, ["2", "b"])?.startsWith("(b) May be repealed"), true);
  // "(a) or (b), ipso facto ..." is the end of (c)'s sentence, not a new item
  assert.equal(citedText(article114, ["2", "c"])?.includes("(a) or (b), ipso facto"), true);
});
