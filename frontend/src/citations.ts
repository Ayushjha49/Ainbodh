// Finding citations inside the answer text, so they can be made clickable.
// Same rules as metrics.numbers_after in Python:
//   "[Section 163(2)(d)]"             -> Section 163
//   "[Sections 40, 41, and 45]"       -> Section 40, 41, 45
//   "[Labour Act, Section 7]"         -> Section 7
//   "[Constitution, Article 18(4)]"   -> Article 18
//   "[Schedule 5]", "[Preamble]"
// The unit word tells the law apart: only the Labour Act has Sections,
// only the Constitution has Articles, Schedules and a Preamble.

export interface CitedUnit {
  unit: "Section" | "Article" | "Schedule" | "Preamble";
  number: string; // "163", "5", or "Preamble"
  parts: string[]; // the sub-section path: "163(2)(d)" -> ["2", "d"]; [] when none is given
}

const UNIT_WORDS: CitedUnit["unit"][] = ["Section", "Article", "Schedule"];

export function unitsInText(text: string): CitedUnit[] {
  const found: CitedUnit[] = [];
  for (const unit of UNIT_WORDS) {
    // The word, then a number with optional sub-parts, then more numbers joined by "," / "and" / "&"
    const wordPattern = new RegExp("\\b" + unit + "s?[\\s-]+", "g");
    const numberPattern = /^(\d+)(\s*\([0-9a-zA-Z]+\))*/;
    const joinerPattern = new RegExp("^\\s*(,\\s*and|,|and|&)\\s+(" + unit + "[\\s-]+)?");
    let word: RegExpExecArray | null;
    while ((word = wordPattern.exec(text)) !== null) {
      let rest = text.slice(word.index + word[0].length);
      while (true) {
        const number = numberPattern.exec(rest);
        if (number === null) {
          break;
        }
        const parts: string[] = [];
        for (const part of number[0].matchAll(/\(([0-9a-zA-Z]+)\)/g)) {
          parts.push(part[1]);
        }
        addOnce(found, { unit: unit, number: number[1], parts: parts });
        rest = rest.slice(number[0].length);
        const joiner = joinerPattern.exec(rest);
        if (joiner === null) {
          break;
        }
        rest = rest.slice(joiner[0].length);
      }
    }
  }
  if (/\bPreamble\b/.test(text)) {
    addOnce(found, { unit: "Preamble", number: "Preamble", parts: [] });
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
