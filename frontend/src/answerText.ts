// Turning Gemini's answer text into what the page shows. No React here, so it can be tested.

import type { Section } from "./api.ts";
import { sameUnit, unitOfSection, unitsInText } from "./citations.ts";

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

// ---------- Numbered citations: [1] [2] in order of first mention ----------

export interface Source {
  index: number; // 1, 2, 3 ...
  section: Section; // from the API, with its full text
  partsList: string[][]; // every sub-section the answer cites: [["1","a"], ["1","b"]]; [] = the whole section
}

// One chip in the text: which source, and the sub-section that bracket names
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

// unitOfAct: "labour" -> "Section", "constitution" -> "Article"
export function numberSources(answer: string, citations: Section[], unitOfAct: Record<string, string>): Source[] {
  const sources: Source[] = [];
  for (const bracket of answer.match(/\[[^\]]*\]/g) ?? []) {
    for (const unit of unitsInText(bracket)) {
      const section = findSection(citations, unit, unitOfAct);
      if (section === null) {
        continue;
      }
      let source = sources.find((s) => s.section.label === section.label);
      if (!source) {
        source = { index: sources.length + 1, section: section, partsList: [] };
        sources.push(source);
      }
      addParts(source, unit.parts);
    }
  }
  // A cited section the brackets did not name in a way we could read still gets a number
  for (const section of citations) {
    if (!sources.some((s) => s.section.label === section.label)) {
      sources.push({ index: sources.length + 1, section: section, partsList: [] });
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

// The chips that one [bracket] becomes; [] when it names no real section.
// "[Section 144(1)(a)]" -> one chip for source 144 that highlights (1)(a) only.
export function chipsForBracket(bracket: string, sources: Source[], unitOfAct: Record<string, string>): Chip[] {
  const result: Chip[] = [];
  for (const unit of unitsInText(bracket)) {
    for (const source of sources) {
      const own = unitOfSection(source.section.number, unitOfAct[source.section.act]);
      if (sameUnit(own, unit) && !result.some((chip) => chip.source === source)) {
        result.push({ source: source, parts: unit.parts });
      }
    }
  }
  return result;
}

// ---------- The little markdown Gemini uses: paragraphs, "* " bullets, **bold** ----------

export type Block = { kind: "paragraph"; text: string } | { kind: "list"; items: string[] };

export function toBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  for (const chunk of text.split(/\n\s*\n/)) {
    const lines = chunk.split("\n").map((line) => line.trim()).filter((line) => line !== "");
    if (lines.length === 0) {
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

export type Token = { kind: "text" | "bold" | "bracket"; text: string };

export function toTokens(text: string): Token[] {
  const tokens: Token[] = [];
  const pattern = /\*\*([^*]+)\*\*|\[[^\]]*\]/g;
  let position = 0;
  let match: RegExpExecArray | null;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > position) {
      tokens.push({ kind: "text", text: text.slice(position, match.index) });
    }
    if (match[1] !== undefined) {
      tokens.push({ kind: "bold", text: match[1] });
    } else {
      tokens.push({ kind: "bracket", text: match[0] });
    }
    position = match.index + match[0].length;
  }
  if (position < text.length) {
    tokens.push({ kind: "text", text: text.slice(position) });
  }
  return tokens;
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
