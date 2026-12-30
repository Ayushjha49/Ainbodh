// Turning Gemini's answer text into what the page shows. No React here, so it can be tested.

import type { Section } from "./api.ts";
import { citationRuns, sameUnit, unitOfSection, unitsInText } from "./citations.ts";
import type { CitedUnit } from "./citations.ts";
import { findCited, reflowSection } from "./reflow.ts";

const DISCLAIMER = /\s*This is information, not legal advice\.?\s*$/;

// The disclaimer is shown once in the page footer, not under every answer
export function withoutDisclaimer(answer: string): string {
  return answer.replace(DISCLAIMER, "").trim();
}

// A refusal: the model's first paragraph is the refusal sentence; what follows explains it
export function refusalExplanation(answer: string): string {
  const paragraphs = withoutDisclaimer(answer).split(/\n\s*\n/);
  return paragraphs.slice(1).join("\n\n").trim();
}

// The chips under a refusal (v2): up to 5. First the sections the refusal's "nearest" line names,
// when those were sent to the model; then the sections in search order. No section twice.
export const REFUSAL_CHIPS = 5;

export function refusalChips(pointers: Section[] | undefined, sectionsGiven: Section[]): Section[] {
  const chips: Section[] = [];
  const labels: string[] = [];
  const candidates: Section[] = [];
  for (const section of pointers ?? []) {
    if (section.was_given) {
      candidates.push(section);
    }
  }
  for (const section of sectionsGiven) {
    candidates.push(section);
  }
  for (const section of candidates) {
    if (chips.length === REFUSAL_CHIPS) {
      break;
    }
    if (!labels.includes(section.label)) {
      labels.push(section.label);
      chips.push(section);
    }
  }
  return chips;
}

// Sections the refusal's "nearest" line names that were NOT sent to the model
export function pointersNotGiven(pointers: Section[] | undefined): Section[] {
  const notGiven: Section[] = [];
  for (const section of pointers ?? []) {
    if (!section.was_given) {
      notGiven.push(section);
    }
  }
  return notGiven;
}

// ---------- Sources and citation buttons ----------

export interface Source {
  index: number; // 1, 2, 3 ... in order of first mention (used as a key, not shown)
  section: Section; // from the API, with its full text
  partsList: string[][]; // every sub-section the answer cites: [["1","a"], ["1","b"]]; [] = the whole section
  wholeCited: boolean; // the answer also names the section with no sub-section ("Section 77")
}

// One chip in the text: which source, and the sub-section that citation names
export interface Chip {
  source: Source;
  parts: string[];
}

function addParts(source: Source, parts: string[]) {
  if (parts.length === 0) {
    return;
  }
  for (const old of source.partsList) {
    if (old.join(".") === parts.join(".")) {
      return;
    }
  }
  source.partsList.push(parts);
}

// Every unit a citation names, with every sub-section: "[Section 77(5), 77(6)]" -> 77(5) and 77(6).
// (unitsInText keeps one unit per section, which is what the scoring counts; the buttons need
// each sub-section.) Repeats are dropped.
export function unitsWithParts(citation: string): CitedUnit[] {
  const runs = citationRuns(citation).sort((a, b) => a.start - b.start);
  const found: CitedUnit[] = [];
  for (const run of runs) {
    for (const unit of run.units) {
      let seen = false;
      for (const old of found) {
        if (sameUnit(old, unit) && old.parts.join(".") === unit.parts.join(".")) {
          seen = true;
        }
      }
      if (!seen) {
        found.push(unit);
      }
    }
  }
  return found;
}

// unitOfAct: "labour" -> "Section", "constitution" -> "Article"
export function numberSources(answer: string, citations: Section[], unitOfAct: Record<string, string>): Source[] {
  const sources: Source[] = [];
  for (const citation of citationTexts(answer)) {
    for (const unit of unitsWithParts(citation)) {
      const section = findSection(citations, unit, unitOfAct);
      if (section === null) {
        continue;
      }
      let source = sources.find((s) => s.section.label === section.label);
      if (!source) {
        source = { index: sources.length + 1, section: section, partsList: [], wholeCited: false };
        sources.push(source);
      }
      if (unit.parts.length === 0) {
        source.wholeCited = true;
      }
      addParts(source, unit.parts);
    }
  }
  // A cited section the text did not name in a way we could read still gets a number
  for (const section of citations) {
    if (!sources.some((s) => s.section.label === section.label)) {
      sources.push({ index: sources.length + 1, section: section, partsList: [], wholeCited: true });
    }
  }
  return sources;
}

function findSection(citations: Section[], unit: ReturnType<typeof unitsInText>[number], unitOfAct: Record<string, string>) {
  for (const citation of citations) {
    if (sameUnit(unitOfSection(citation.number, unitOfAct[citation.act]), unit)) {
      return citation;
    }
  }
  return null;
}

// The chips that one citation becomes ("[Section 144(1)(a)]" or "Section 45"); [] when it names no real section.
// "[Section 144(1)(a)]" -> one chip for source 144 that highlights (1)(a) only.
// "[Section 77(5), 77(6)]" -> two chips, one for each sub-section; the same place twice -> one chip.
export function chipsForCitation(citation: string, sources: Source[], unitOfAct: Record<string, string>): Chip[] {
  const result: Chip[] = [];
  for (const unit of unitsWithParts(citation)) {
    for (const source of sources) {
      const own = unitOfSection(source.section.number, unitOfAct[source.section.act]);
      const repeat = result.some((chip) => chip.source === source && chip.parts.join(".") === unit.parts.join("."));
      if (sameUnit(own, unit) && !repeat) {
        result.push({ source: source, parts: unit.parts });
      }
    }
  }
  return result;
}

// True when the sources come from both laws: then the short labels say "Sec." or "Art."
export function citesBothLaws(sources: Source[]): boolean {
  const acts: string[] = [];
  for (const source of sources) {
    if (!acts.includes(source.section.act)) {
      acts.push(source.section.act);
    }
  }
  return acts.length > 1;
}

function partsText(parts: string[]): string {
  let text = "";
  for (const part of parts) {
    text = text + "(" + part + ")";
  }
  return text;
}

// The short text on a citation button: "77(5)", or "Sec. 77(5)" / "Art. 17(2)" when the answer
// cites both laws. A whole section always says "Sec. 31" / "Art. 34" (a bare "31" looks like
// a footnote number). Schedules always say "Sch." (so "Sch. 5" is never mistaken for Article 5),
// and the Preamble is "Preamble".
export function shortLabel(section: Section, parts: string[], unitOfAct: Record<string, string>, bothLaws: boolean): string {
  const unit = unitOfSection(section.number, unitOfAct[section.act]);
  if (unit.unit === "Preamble") {
    return "Preamble";
  }
  if (unit.unit === "Schedule") {
    return "Sch. " + unit.number + partsText(parts);
  }
  let prefix = "";
  if (bothLaws || parts.length === 0) {
    prefix = unit.unit === "Section" ? "Sec. " : "Art. ";
  }
  return prefix + unit.number + partsText(parts);
}

// The full name, for screen readers and the tooltip: "Labour Act, Section 77(5)"
export function fullLabel(section: Section, parts: string[]): string {
  return section.label + partsText(parts);
}

// The short labels a source card shows: the same text as its buttons, so the card can be
// matched by reading alone ("77(5)", "77(6)"); a section cited as a whole shows "Sec. 77".
export function cardLabels(source: Source, unitOfAct: Record<string, string>, bothLaws: boolean): string[] {
  const labels: string[] = [];
  if (source.wholeCited || source.partsList.length === 0) {
    labels.push(shortLabel(source.section, [], unitOfAct, bothLaws));
  }
  for (const parts of source.partsList) {
    labels.push(shortLabel(source.section, parts, unitOfAct, bothLaws));
  }
  return labels;
}

// ---------- The little markdown Gemini uses: paragraphs, "* " bullets, **bold** ----------

export type Block = { kind: "paragraph"; text: string } | { kind: "list"; items: string[] };

export function toBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  for (const chunk of text.split(/\n\s*\n/)) {
    const lines: string[] = [];
    for (const raw of chunk.split("\n")) {
      const line = raw.trim();
      if (line === "") {
        continue;
      }
      // A citation alone on its own line belongs to the end of the line before it
      if (lines.length > 0 && isCitationOnly(line)) {
        lines[lines.length - 1] = lines[lines.length - 1] + " " + line;
      } else {
        lines.push(line);
      }
    }
    if (lines.length === 0) {
      continue;
    }
    // A paragraph that is only a citation belongs to the end of the block before it
    const previous = blocks[blocks.length - 1];
    if (previous && lines.length === 1 && isCitationOnly(lines[0])) {
      if (previous.kind === "paragraph") {
        previous.text = previous.text + " " + lines[0];
      } else {
        previous.items[previous.items.length - 1] = previous.items[previous.items.length - 1] + " " + lines[0];
      }
      continue;
    }
    const isList = lines.every((line) => /^[*-]\s+/.test(line));
    if (isList) {
      blocks.push({ kind: "list", items: lines.map((line) => line.replace(/^[*-]\s+/, "")) });
    } else {
      blocks.push({ kind: "paragraph", text: lines.join(" ") });
    }
  }
  return blocks;
}

// True for a line like "[Labour Act, Section 45]" or "[Section 31] [Section 19]." :
// only citations, spaces and end punctuation. "[note]" or a sentence is not.
export function isCitationOnly(line: string): boolean {
  let citations = 0;
  for (const token of toTokens(line)) {
    if (token.kind === "bracket" && unitsInText(token.text).length > 0) {
      citations++;
    } else if (!(token.kind === "text" && /^[\s.,;:]*$/.test(token.text))) {
      return false;
    }
  }
  return citations > 0;
}

export type Token = { kind: "text" | "bold" | "bracket" | "mention"; text: string; bold?: boolean };

export function toTokens(text: string): Token[] {
  const tokens: Token[] = [];
  const pattern = /\*\*([^*]+)\*\*|\[[^\]]*\]/g;
  let position = 0;
  let match: RegExpExecArray | null;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > position) {
      addWithMentions(tokens, text.slice(position, match.index), false);
    }
    if (match[1] !== undefined) {
      addWithMentions(tokens, match[1], true);
    } else {
      tokens.push({ kind: "bracket", text: match[0] });
    }
    position = match.index + match[0].length;
  }
  if (position < text.length) {
    addWithMentions(tokens, text.slice(position), false);
  }
  return tokens;
}

// Plain or bold text, cut into text tokens and the citation mentions inside it
function addWithMentions(tokens: Token[], text: string, bold: boolean) {
  // Runs in reading order; a run that starts inside an earlier one ("Section 52(6), Section 53(6)") is part of it
  const runs = citationRuns(text).sort((a, b) => a.start - b.start);
  const plainKind = bold ? "bold" : "text";
  let position = 0;
  for (const run of runs) {
    if (run.start < position) {
      continue;
    }
    if (run.start > position) {
      tokens.push({ kind: plainKind, text: text.slice(position, run.start) });
    }
    tokens.push({ kind: "mention", text: text.slice(run.start, run.end), bold: bold });
    position = run.end;
  }
  if (position < text.length) {
    tokens.push({ kind: plainKind, text: text.slice(position) });
  }
}

// The text of every citation in the answer, in reading order: [brackets] and mentions,
// read through the same blocks and tokens the page shows
export function citationTexts(answer: string): string[] {
  const found: string[] = [];
  for (const block of toBlocks(answer)) {
    const lines = block.kind === "paragraph" ? [block.text] : block.items;
    for (const line of lines) {
      for (const token of toTokens(line)) {
        if (token.kind === "bracket" || token.kind === "mention") {
          found.push(token.text);
        }
      }
    }
  }
  return found;
}

// What the page counts as cited, in the same keys as metrics.cited_units in Python:
//   labour -> {"42"};  constitution -> {"17", "Schedule 5", "Preamble"};  all -> {"labour:42", "constitution:17"}
// tests/citation_cases.json holds the examples both sides must agree on.
export function citedKeys(answer: string, actFilter: string): Set<string> {
  const keys = new Set<string>();
  for (const citation of citationTexts(answer)) {
    for (const unit of unitsInText(citation)) {
      let key = unit.number;
      if (unit.unit === "Schedule") {
        key = "Schedule " + unit.number;
      }
      const isLabour = unit.unit === "Section";
      if (actFilter === "labour" && isLabour) {
        keys.add(key);
      }
      if (actFilter === "constitution" && !isLabour) {
        keys.add(key);
      }
      if (actFilter === "all") {
        keys.add((isLabour ? "labour:" : "constitution:") + key);
      }
    }
  }
  return keys;
}

// What a source card says instead of a preview when the answer names no sub-section we can
// show (we do not guess which part of the text the answer used)
export function openToRead(section: Section, unitOfAct: Record<string, string>): string {
  const unit = unitOfSection(section.number, unitOfAct[section.act]).unit;
  if (unit === "Preamble") {
    return "Open to read the Preamble";
  }
  return "Open to read the " + unit.toLowerCase();
}

// The preview on a source card: the first cited sub-section, or null when the answer cites the
// whole section or the sub-section cannot be found
export function previewText(source: Source): string | null {
  if (!source.section.text || source.partsList.length === 0) {
    return null;
  }
  const paragraphs = reflowSection(source.section.text, source.section.title);
  const cited = findCited(paragraphs, source.partsList[0]);
  if (cited === null) {
    return null;
  }
  return snippet(paragraphs[cited[0]].text);
}

// A short snippet for a source card: the cited sub-section if we can find it, else the start
export function snippet(text: string, limit: number = 170): string {
  const clean = text.replace(/\s+/g, " ").trim();
  if (clean.length <= limit) {
    return clean;
  }
  const cut = clean.slice(0, limit);
  return cut.slice(0, cut.lastIndexOf(" ")) + "…";
}
