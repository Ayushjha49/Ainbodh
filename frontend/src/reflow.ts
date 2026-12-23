// Turning a section's PDF lines into real paragraphs, and finding the cited sub-section.
//
// The law text keeps the PDF's line breaks: "under this sub-" / "section (2) ...".
// A line starts a NEW paragraph only when it opens the next clause in order:
//   (1), (2), (3) ...      clauses             (the expected-next-number rule again)
//   (a), (b), (c) ...      sub-clauses
//   (i), (ii), (iii) ...   items inside a sub-clause
//   "Provided that", "Explanation", "1. Taplejung" (Schedule lists), "Province No. 2"
// Every other line continues the paragraph above. A line ending in "-" is joined without a
// space and keeps the hyphen: in these texts it is always a real hyphen ("sub-section").
// A line that only looks like a clause ("(2) of Section 30 ...", the end of a reference)
// is not the next one in order, so it is joined, not split.

export type ParagraphKind = "clause" | "subclause" | "item" | "proviso" | "provisoItem" | "list" | "text";

export interface Paragraph {
  kind: ParagraphKind;
  marker: string | null; // "7", "d", "ii" for clauses; null otherwise
  text: string;
}

const ROMANS = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii", "xiv", "xv"];

function letterAt(index: number): string {
  // 0 -> "a", 25 -> "z", 26 -> "aa" (Section 2 of the Labour Act goes past z)
  if (index < 26) {
    return String.fromCharCode(97 + index);
  }
  return String.fromCharCode(97 + index - 26).repeat(2);
}

function escapeForPattern(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

// Removes "45. Maternity leave:" (or "Preamble:", or the "Schedule-4" and title lines)
// from the start, because the panel already shows the heading.
// A long title can run over two lines ("... change in" / "ownership: (1) ..."), so the
// title is matched with any spaces or line breaks between its words.
function withoutHeading(lines: string[], title: string): string[] {
  let text = lines.join("\n");
  const numbered = /^\d+\.\s+/.exec(text);
  if (numbered) {
    text = text.slice(numbered[0].length);
    if (title !== "") {
      const words = title.split(/\s+/).map(escapeForPattern);
      const titlePattern = new RegExp("^" + words.join("\\s+") + "\\s*:?\\s*");
      const match = titlePattern.exec(text);
      if (match) {
        text = text.slice(match[0].length);
      }
    }
  } else if (text.startsWith("Preamble:")) {
    text = text.slice("Preamble:".length);
  }
  const kept: string[] = [];
  for (const line of text.split("\n")) {
    const trimmed = line.trim();
    if (trimmed !== "" && trimmed !== title && !/^Schedule\s*-\s*\d+$/.test(trimmed)) {
      kept.push(trimmed);
    }
  }
  return kept;
}

export function reflowSection(text: string, title: string = ""): Paragraph[] {
  const lines: string[] = [];
  for (const line of text.split("\n")) {
    if (line.trim() !== "") {
      lines.push(line.trim());
    }
  }

  const paragraphs: Paragraph[] = [];
  let nextNumber = 1;
  let nextLetter = 0;
  let nextRoman = 0;
  let lastMarkerKind: ParagraphKind | null = null;
  // Inside a proviso or an Explanation, a numbered list has its own count:
  // Section 10's Explanation lists (1) "Regular employment" means ... (5) ...
  // In an Explanation the items are definitions that start with a quoted term
  // ("“Construction work” means ..."); a numbered line without one is the Act's next
  // clause again (Section 85 goes on with (3) after a two-item Explanation).
  let inProviso = false;
  let inExplanation = false;
  let nextProvisoNumber = 1;

  for (const line of withoutHeading(lines, title)) {
    let start: Paragraph | null = null;
    const marker = /^\(([0-9]+|[a-z]{1,4})\)/.exec(line);

    if (marker) {
      const label = marker[1];
      if (/^\d+$/.test(label)) {
        const value = Number(label);
        const isDefinition = /^\([0-9]+\)\s*["“]/.test(line);
        if (inProviso && value === nextProvisoNumber && (!inExplanation || isDefinition)) {
          start = { kind: "provisoItem", marker: label, text: line };
          nextProvisoNumber = value + 1;
        } else if (
          value === nextNumber ||
          (value === 1 && lastMarkerKind === "subclause") ||
          (inExplanation && value > nextNumber)
        ) {
          // (1) may start again under a lettered group (Article 51).
          // After an Explanation the next clause may skip a number: in Section 85 the
          // two definitions stand where clause (2) would be, and the clauses go on at (3).
          inProviso = false;
          inExplanation = false;
          start = { kind: "clause", marker: label, text: line };
          nextNumber = value + 1;
          nextLetter = 0;
          nextRoman = 0;
        }
      } else if (inProviso) {
        // a lettered list inside a proviso: keep it as part of the proviso
        start = { kind: "provisoItem", marker: label, text: line };
      } else if (label === letterAt(nextLetter)) {
        start = { kind: "subclause", marker: label, text: line };
        nextLetter = nextLetter + 1;
        nextRoman = 0;
      } else if (label === ROMANS[nextRoman]) {
        start = { kind: "item", marker: label, text: line };
        nextRoman = nextRoman + 1;
      }
      if (start) {
        lastMarkerKind = start.kind;
      }
    } else if (/^(Provided (that|further)|Explanation\s*[:-])/.test(line)) {
      start = { kind: "proviso", marker: null, text: line };
      inProviso = true;
      inExplanation = line.startsWith("Explanation");
      nextProvisoNumber = 1;
    } else if (/^\d+\.\s*\S/.test(line) || /^Province No\. \d+$/.test(line)) {
      start = { kind: "list", marker: null, text: line };
    }

    if (start !== null || paragraphs.length === 0) {
      paragraphs.push(start ?? { kind: "text", marker: null, text: line });
      continue;
    }
    const last = paragraphs[paragraphs.length - 1];
    if (last.text.endsWith("-")) {
      last.text = last.text + line;
    } else {
      last.text = last.text + " " + line;
    }
  }
  return paragraphs;
}

const DEPTH: Record<ParagraphKind, number> = { clause: 1, subclause: 2, item: 3, proviso: 0, provisoItem: 0, list: 0, text: 0 };

// The paragraphs that a citation like 45(7) or 163(2)(d) points to: [first, last] (inclusive),
// or null when it cannot be found (then nothing is highlighted).
// A clause includes its provisos and its own sub-clauses, up to the next clause of the same depth.
export function findCited(paragraphs: Paragraph[], parts: string[]): [number, number] | null {
  if (parts.length === 0) {
    return null;
  }
  let from = 0;
  let to = paragraphs.length - 1;
  let found = -1;
  for (const part of parts) {
    found = -1;
    for (let i = from; i <= to; i++) {
      const p = paragraphs[i];
      if (p.marker === part && (p.kind === "clause" || p.kind === "subclause" || p.kind === "item")) {
        found = i;
        break;
      }
    }
    if (found === -1) {
      return null;
    }
    from = found + 1;
    to = endOf(paragraphs, found);
  }
  return [found, endOf(paragraphs, found)];
}

// A clause owns its provisos and Explanations; a sub-clause or item does not, because a
// proviso after the last sub-clause qualifies the whole clause.
function endOf(paragraphs: Paragraph[], index: number): number {
  const startKind = paragraphs[index].kind;
  const depth = DEPTH[startKind];
  let end = index;
  for (let i = index + 1; i < paragraphs.length; i++) {
    const kind = paragraphs[i].kind;
    const isProviso = kind === "proviso" || kind === "provisoItem" || kind === "text";
    let belongs = false;
    if (isProviso) {
      belongs = startKind === "clause";
    } else {
      belongs = DEPTH[kind] > depth;
    }
    if (!belongs) {
      break;
    }
    end = i;
  }
  return end;
}
