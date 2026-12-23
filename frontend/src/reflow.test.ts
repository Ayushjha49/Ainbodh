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
