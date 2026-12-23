// Finding citations inside the answer text, so they can be made clickable.
// The same rules as metrics.numbers_after in Python, which decides what the scoring counts.
// The examples both sides are tested on are in tests/citation_cases.json.
//   "[Section 163(2)(d)]"             -> Section 163
//   "[Sections 40, 41, and 45]"       -> Section 40, 41, 45
//   "(Section 45)", "under Section 45" -> Section 45 (brackets are not needed)
//   "[Labour Act, Section 7]"         -> Section 7
//   "[Constitution, Article 18(4)]"   -> Article 18
//   "[Schedule 5]", "Schedule-6", "[Preamble]"
// The unit word tells the law apart: only the Labour Act has Sections,
// only the Constitution has Articles, Schedules and a Preamble.

export interface CitedUnit {
  unit: "Section" | "Article" | "Schedule" | "Preamble";
  number: string; // "163", "5", or "Preamble"
  parts: string[]; // the sub-section path: "163(2)(d)" -> ["2", "d"]; [] when none is given
}

// One citation in the text: where it starts and ends, and what it names.
// "Sections 29 and 31" is one run with two units.
export interface CitationRun {
  start: number;
  end: number;
  units: CitedUnit[];
}

// The patterns copied from metrics.py. Only Schedule allows a hyphen ("Schedule-6").
const UNIT_PATTERNS: { unit: CitedUnit["unit"]; word: string; joiner: string }[] = [
  { unit: "Section", word: "Sections?\\s+", joiner: "^\\s*(,\\s*and|,|and|&)\\s+(Section\\s+)?" },
  { unit: "Article", word: "Articles?\\s+", joiner: "^\\s*(,\\s*and|,|and|&)\\s+(Article\\s+)?" },
  { unit: "Schedule", word: "Schedules?[\\s-]+", joiner: "^\\s*(,\\s*and|,|and|&)\\s+(Schedule[\\s-]+)?" },
];
const NUMBER_PATTERN = /^(\d+)(\s*\([0-9a-zA-Z]+\))*/;

// Every citation run, grouped by unit word (Sections first), as metrics.numbers_after reads them
export function citationRuns(text: string): CitationRun[] {
  const runs: CitationRun[] = [];
  for (const pattern of UNIT_PATTERNS) {
    const wordPattern = new RegExp(pattern.word, "g");
    const joinerPattern = new RegExp(pattern.joiner);
    let word: RegExpExecArray | null;
    while ((word = wordPattern.exec(text)) !== null) {
      const run: CitationRun = { start: word.index, end: word.index, units: [] };
      let position = word.index + word[0].length;
      while (true) {
        const number = NUMBER_PATTERN.exec(text.slice(position));
        if (number === null) {
          break;
        }
        const parts: string[] = [];
        for (const part of number[0].matchAll(/\(([0-9a-zA-Z]+)\)/g)) {
          parts.push(part[1]);
        }
        run.units.push({ unit: pattern.unit, number: number[1], parts: parts });
        position = position + number[0].length;
        run.end = position;
        // Continue only if a joiner (", " / " and ") is followed by another number
        const joiner = joinerPattern.exec(text.slice(position));
        if (joiner === null) {
          break;
        }
        position = position + joiner[0].length;
      }
      if (run.units.length > 0) {
        runs.push(run);
      }
    }
  }
  const preamble = /\bPreamble\b/g;
  let match: RegExpExecArray | null;
  while ((match = preamble.exec(text)) !== null) {
    runs.push({ start: match.index, end: match.index + match[0].length, units: [{ unit: "Preamble", number: "Preamble", parts: [] }] });
  }
  return runs;
}

// Every unit the text cites, each once
export function unitsInText(text: string): CitedUnit[] {
  const found: CitedUnit[] = [];
  for (const run of citationRuns(text)) {
    for (const unit of run.units) {
      addOnce(found, unit);
    }
  }
  return found;
}

function addOnce(list: CitedUnit[], item: CitedUnit) {
  for (const old of list) {
    if (old.unit === item.unit && old.number === item.number) {
      return;
    }
  }
  list.push(item);
}

// The answer split into plain text and [bracketed] citation groups, in order
export interface AnswerPart {
  text: string;
  isCitation: boolean;
}

export function splitAnswer(answer: string): AnswerPart[] {
  const parts: AnswerPart[] = [];
  const bracket = /\[[^\]]*\]/g;
  let position = 0;
  let match: RegExpExecArray | null;
  while ((match = bracket.exec(answer)) !== null) {
    if (match.index > position) {
      parts.push({ text: answer.slice(position, match.index), isCitation: false });
    }
    parts.push({ text: match[0], isCitation: unitsInText(match[0]).length > 0 });
    position = match.index + match[0].length;
  }
  if (position < answer.length) {
    parts.push({ text: answer.slice(position), isCitation: false });
  }
  return parts;
}

// The unit word and number of a section from the API: "Schedule 5" -> Schedule / 5
export function unitOfSection(sectionNumber: string, actUnit: string): CitedUnit {
  if (sectionNumber === "Preamble") {
    return { unit: "Preamble", number: "Preamble", parts: [] };
  }
  if (sectionNumber.startsWith("Schedule ")) {
    return { unit: "Schedule", number: sectionNumber.slice("Schedule ".length), parts: [] };
  }
  return { unit: actUnit as CitedUnit["unit"], number: sectionNumber, parts: [] };
}

export function sameUnit(a: CitedUnit, b: CitedUnit): boolean {
  return a.unit === b.unit && a.number === b.number;
}
