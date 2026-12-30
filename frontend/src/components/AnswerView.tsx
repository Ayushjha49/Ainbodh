import { useState } from "react";
import type { ActFilterId, AskResult, Section } from "../api.ts";
import {
  cardLabels,
  chipsForCitation,
  citesBothLaws,
  fullLabel,
  shortLabel,
  numberSources,
  openToRead,
  previewText,
  pointersNotGiven,
  refusalChips,
  refusalExplanation,
  toBlocks,
  toTokens,
  withoutDisclaimer,
} from "../answerText.ts";
import type { Chip as ChipData, Source } from "../answerText.ts";
import { AlertIcon, BookIcon, ChevronRightIcon, CompassIcon } from "./Icons.tsx";

export interface Turn {
  id: number;
  question: string;
  actFilter: ActFilterId;
  status: "loading" | "done" | "error";
  result?: AskResult;
  error?: string;
}

interface Props {
  turn: Turn;
  filterLabel: string;
  unitOfAct: Record<string, string>;
  // opener = the button that was pressed, so focus can go back to it when the panel closes
  openSource: (section: Section, partsList: string[][], opener: HTMLElement) => void;
  retry: () => void;
  askBothLaws: () => void;
}

const SEARCHING: Record<ActFilterId, string> = {
  labour: "Searching the Labour Act…",
  constitution: "Searching the Constitution…",
  all: "Searching the Labour Act and the Constitution…",
};

// A refusal means the search did not find an answer, not that the law is silent
const NOT_FOUND: Record<ActFilterId, string> = {
  labour: "We couldn't find this in the Labour Act",
  constitution: "We couldn't find this in the Constitution",
  all: "We couldn't find this in either law",
};

// One question and its answer in the thread
export default function TurnView({ turn, filterLabel, unitOfAct, openSource, retry, askBothLaws }: Props) {
  return (
    <article className="scroll-mt-24">
      <div className="mb-4 flex items-center gap-2 text-xs font-medium text-stone-600 dark:text-stone-300">
        <BookIcon className="h-3.5 w-3.5" />
        {filterLabel}
      </div>
      <h2 className="text-lg font-semibold leading-snug tracking-tight text-navy-950 sm:text-xl dark:text-white">
        {turn.question}
      </h2>
      <div className="mt-5">
        {turn.status === "loading" && <Loading actFilter={turn.actFilter} />}
        {turn.status === "error" && (
          <div className="flex items-start gap-3 rounded-xl border border-stone-200 bg-white p-4 text-sm dark:border-navy-700 dark:bg-navy-900">
            <AlertIcon className="mt-0.5 h-5 w-5 shrink-0 text-crimson-600 dark:text-crimson-300" />
            <div>
              <p className="text-navy-900 dark:text-stone-100">{turn.error}</p>
              <button type="button" onClick={retry} className="mt-2 font-medium text-crimson-700 hover:underline dark:text-crimson-300">
                Try again
              </button>
            </div>
          </div>
        )}
        {turn.status === "done" && turn.result && turn.result.refused && (
          <Refusal result={turn.result} openSource={openSource} askBothLaws={askBothLaws} />
        )}
        {turn.status === "done" && turn.result && !turn.result.refused && (
          <Answer result={turn.result} unitOfAct={unitOfAct} openSource={openSource} />
        )}
      </div>
    </article>
  );
}

function Loading({ actFilter }: { actFilter: ActFilterId }) {
  return (
    <div aria-live="polite">
      <p className="mb-4 flex items-center gap-2 text-sm text-stone-600 dark:text-stone-200">
        <span className="h-2 w-2 animate-pulse rounded-full bg-crimson-600" />
        {SEARCHING[actFilter]}
      </p>
      <div className="space-y-3">
        {[100, 94, 97, 60].map((width, i) => (
          <div key={i} className="h-4 animate-pulse rounded bg-stone-200/80 dark:bg-navy-800" style={{ width: width + "%" }} />
        ))}
      </div>
      <div className="mt-6 grid gap-3 sm:grid-cols-2">
        {[0, 1].map((i) => (
          <div key={i} className="h-24 animate-pulse rounded-xl bg-stone-200/60 dark:bg-navy-800/70" />
        ))}
      </div>
    </div>
  );
}

// What one line of the answer becomes: plain or bold text, citation buttons, and citations
// that name a section that does not exist (struck out)
type Piece =
  | { kind: "text"; text: string; bold: boolean }
  | { kind: "chip"; chip: ChipData }
  | { kind: "invalid"; text: string }
  | { kind: "run"; chips: ChipData[]; before: { text: string; bold: boolean } | null; after: string };

function Answer({ result, unitOfAct, openSource }: { result: AskResult; unitOfAct: Record<string, string>; openSource: Props["openSource"] }) {
  const [showDetails, setShowDetails] = useState(false);
  // The source whose button is hovered or focused: its card gets an outline (an extra hint only;
  // the card's labels match the buttons' text, which is enough on a phone with no hover)
  const [activeSource, setActiveSource] = useState<number | null>(null);
  const text = withoutDisclaimer(result.answer);
  const sources = numberSources(text, result.citations, unitOfAct);
  const bothLaws = citesBothLaws(sources);

  function toPieces(line: string): Piece[] {
    const pieces: Piece[] = [];
    for (const token of toTokens(line)) {
      if (token.kind === "text" || token.kind === "bold") {
        pieces.push({ kind: "text", text: token.text, bold: token.kind === "bold" });
        continue;
      }
      const chips = chipsForCitation(token.text, sources, unitOfAct);
      if (token.kind === "mention") {
        // A citation outside brackets, like "(Section 45)": keep the words, add the buttons after them
        pieces.push({ kind: "text", text: token.text, bold: token.bold === true });
      } else if (chips.length === 0) {
        // Not a citation, or a section that does not exist: keep the words, quietly
        const isInvalid = result.invalid_citations.some((label) => token.text.includes(label.split(", ").pop() ?? "~"));
        pieces.push(isInvalid ? { kind: "invalid", text: token.text } : { kind: "text", text: token.text, bold: false });
        continue;
      }
      for (const chip of chips) {
        pieces.push({ kind: "chip", chip: chip });
      }
    }
    return pieces;
  }

  // Buttons next to each other form a run. The first button stays on the line of the word before
  // it, and the last one with the punctuation after it ("health 81(1)."); a line may break between
  // buttons. Spaces between the buttons of a run are dropped.
  function withRuns(pieces: Piece[]): Piece[] {
    const result: Piece[] = [];
    let i = 0;
    while (i < pieces.length) {
      const piece = pieces[i];
      if (piece.kind !== "chip") {
        result.push(piece);
        i++;
        continue;
      }
      const chips: ChipData[] = [];
      let j = i;
      while (j < pieces.length) {
        const next = pieces[j];
        if (next.kind === "chip") {
          chips.push(next.chip);
          j++;
        } else if (next.kind === "text" && next.text.trim() === "" && pieces[j + 1]?.kind === "chip") {
          j++;
        } else {
          break;
        }
      }
      let before: { text: string; bold: boolean } | null = null;
      const last = result[result.length - 1];
      if (last && last.kind === "text") {
        const word = /(\S+)\s*$/.exec(last.text);
        if (word) {
          last.text = last.text.slice(0, word.index);
          before = { text: word[1], bold: last.bold };
        }
      }
      let after = "";
      const following = pieces[j];
      if (following && following.kind === "text") {
        const punctuation = /^[.,;:!?)\]]+/.exec(following.text);
        if (punctuation) {
          after = punctuation[0];
          following.text = following.text.slice(after.length);
        }
      }
      result.push({ kind: "run", chips: chips, before: before, after: after });
      i = j;
    }
    return result;
  }

  function chipButton(chip: ChipData) {
    return (
      <Chip
        key={chip.source.index + ":" + chip.parts.join(".")}
        label={shortLabel(chip.source.section, chip.parts, unitOfAct, bothLaws)}
        name={fullLabel(chip.source.section, chip.parts)}
        onOpen={(opener) => openSource(chip.source.section, [chip.parts], opener)}
        onActive={(active) => setActiveSource(active ? chip.source.index : null)}
      />
    );
  }

  function renderText(line: string) {
    return withRuns(toPieces(line)).map((piece, i) => {
      if (piece.kind === "text") {
        return piece.bold ? <strong key={i} className="font-semibold">{piece.text}</strong> : <span key={i}>{piece.text}</span>;
      }
      if (piece.kind === "invalid") {
        return (
          <span key={i} className="text-sm text-stone-500 line-through dark:text-stone-300" title="This section does not exist in the law">
            {piece.text}
          </span>
        );
      }
      if (piece.kind === "chip") {
        return chipButton(piece.chip); // not reached: chips are always inside a run
      }
      const word = piece.before === null ? null : piece.before.bold ? <strong className="font-semibold">{piece.before.text}</strong> : piece.before.text;
      const chips = piece.chips;
      if (chips.length === 1) {
        return (
          <span key={i} className="whitespace-nowrap">
            {word}
            {chipButton(chips[0])}
            {piece.after}
          </span>
        );
      }
      const middle = chips.slice(1, chips.length - 1);
      return (
        <span key={i}>
          <span className="whitespace-nowrap">
            {word}
            {chipButton(chips[0])}
          </span>
          {middle.map((chip) => (
            <span key={chip.source.index + ":" + chip.parts.join(".")}>
              <wbr />
              {chipButton(chip)}
            </span>
          ))}
          <wbr />
          <span className="whitespace-nowrap">
            {chipButton(chips[chips.length - 1])}
            {piece.after}
          </span>
        </span>
      );
    });
  }

  return (
    <div>
      <div className="space-y-4 text-[17px] leading-[1.75] text-navy-900 dark:text-stone-100">
        {toBlocks(text).map((block, i) =>
          block.kind === "paragraph" ? (
            <p key={i}>{renderText(block.text)}</p>
          ) : (
            <ul key={i} className="ml-5 list-disc space-y-2 marker:text-stone-400 dark:marker:text-stone-300">
              {block.items.map((item, j) => <li key={j} className="pl-1">{renderText(item)}</li>)}
            </ul>
          ),
        )}
      </div>

      {result.invalid_citations.length > 0 && (
        <p className="mt-4 flex items-start gap-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
          <AlertIcon className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            The answer mentions {result.invalid_citations.join(" and ")}, which {result.invalid_citations.length === 1 ? "does" : "do"} not
            exist in the law. Treat that part with care.
          </span>
        </p>
      )}

      {sources.length > 0 && (
        <section className="mt-7">
          <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-stone-600 dark:text-stone-300">Sources</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            {sources.map((source) => (
              <SourceCard
                key={source.index}
                source={source}
                labels={cardLabels(source, unitOfAct, bothLaws)}
                active={activeSource === source.index}
                unitOfAct={unitOfAct}
                onOpen={(opener) => openSource(source.section, source.partsList, opener)}
              />
            ))}
          </div>
        </section>
      )}

      <div className="mt-5">
        <button
          type="button"
          onClick={() => setShowDetails(!showDetails)}
          aria-expanded={showDetails}
          className="text-xs text-stone-600 hover:text-navy-800 dark:text-stone-300 dark:hover:text-navy-100"
        >
          {showDetails ? "Hide details" : "Details"}
        </button>
        {showDetails && (
          <div className="mt-2 rounded-lg bg-stone-100 p-3 text-xs text-stone-600 dark:bg-navy-900 dark:text-stone-200">
            <p>
              Answered in {result.timing.total_seconds.toFixed(1)} s (search {result.timing.search_seconds.toFixed(1)} s, model{" "}
              {result.timing.gemini_seconds.toFixed(1)} s).
            </p>
            <p className="mt-2">The model read these {result.sections_given.length} sections:</p>
            <ul className="mt-1 space-y-0.5">
              {result.sections_given.map((section) => (
                <li key={section.label}>
                  <button type="button" onClick={(event) => openSource(section, [], event.currentTarget)} className="text-left hover:underline">
                    {section.act_name}, {section.heading}
                    {section.cited && <span className="text-crimson-700 dark:text-crimson-300"> · cited</span>}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}

// A citation button: the place in the law ("77(5)"); the full name is for screen readers.
// At least 24px high, so it is easy to tap.
function Chip({ label, name, onOpen, onActive }: { label: string; name: string; onOpen: (opener: HTMLElement) => void; onActive: (active: boolean) => void }) {
  return (
    <button
      type="button"
      onClick={(event) => onOpen(event.currentTarget)}
      onMouseEnter={() => onActive(true)}
      onMouseLeave={() => onActive(false)}
      onFocus={() => onActive(true)}
      onBlur={() => onActive(false)}
      title={name}
      aria-label={name}
      className="ml-1 inline-flex h-6 min-w-6 -translate-y-px items-center justify-center rounded-md bg-stone-200/80 px-1.5 align-middle text-[12.5px] font-semibold leading-none tabular-nums text-navy-800 transition-colors hover:bg-crimson-700 hover:text-white dark:bg-stone-100/10 dark:text-navy-100 dark:hover:bg-crimson-600"
    >
      {label}
    </button>
  );
}

// The look of a citation button, for the matching labels on a source card (not clickable itself)
const CARD_LABEL = "inline-flex h-6 items-center rounded-md bg-stone-200/80 px-1.5 text-[12.5px] font-semibold leading-none tabular-nums text-navy-800 dark:bg-stone-100/10 dark:text-navy-100";

function SourceCard({ source, labels, active, unitOfAct, onOpen }: { source: Source; labels: string[]; active: boolean; unitOfAct: Record<string, string>; onOpen: (opener: HTMLElement) => void }) {
  const section = source.section;
  const name = section.label.split(", ").slice(1).join(", ");
  // The cited sub-section, or nothing: the start of a section may not be what the answer used
  const preview = previewText(source);
  return (
    <button
      type="button"
      onClick={(event) => onOpen(event.currentTarget)}
      className={
        "group flex flex-col rounded-xl border bg-white p-4 text-left transition hover:border-stone-300 hover:shadow-sm dark:bg-navy-900 dark:hover:border-stone-100/25 " +
        (active ? "border-crimson-600 ring-1 ring-crimson-600 dark:border-crimson-300 dark:ring-crimson-300" : "border-stone-200 dark:border-navy-700")
      }
    >
      <span className="flex flex-wrap items-center gap-1.5">
        {labels.map((label) => (
          <span key={label} className={CARD_LABEL}>{label}</span>
        ))}
        <span className="ml-1 text-xs text-stone-600 dark:text-stone-300">{section.act_name}</span>
      </span>
      <span className="mt-2 text-[15px] font-semibold text-navy-950 group-hover:text-crimson-800 dark:text-white dark:group-hover:text-crimson-200">
        {name} · {section.title}
      </span>
      {preview !== null ? (
        <span className="mt-1 line-clamp-2 text-sm leading-relaxed text-stone-600 dark:text-stone-200">{preview}</span>
      ) : (
        <span className="mt-1 inline-flex items-center gap-1 text-sm font-medium text-stone-600 group-hover:text-crimson-800 dark:text-stone-200 dark:group-hover:text-crimson-200">
          {openToRead(section, unitOfAct)}
          <ChevronRightIcon className="h-3.5 w-3.5" />
        </span>
      )}
    </button>
  );
}

function Refusal({ result, openSource, askBothLaws }: { result: AskResult; openSource: Props["openSource"]; askBothLaws: () => void }) {
  const explanation = refusalExplanation(result.answer).replace(/\[([^\]]*)\]/g, "$1");
  const related = refusalChips(result.refusal_pointers, result.sections_given);
  const notGiven = pointersNotGiven(result.refusal_pointers);
  return (
    <div className="rounded-2xl border border-stone-200 bg-stone-100/70 p-5 sm:p-6 dark:border-navy-800 dark:bg-navy-900">
      <div className="flex items-start gap-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-white text-stone-600 shadow-sm dark:bg-navy-800 dark:text-stone-200">
          <CompassIcon />
        </span>
        <div>
          <h3 className="text-lg font-semibold text-navy-950 dark:text-white">{NOT_FOUND[result.act_filter]}</h3>
          <p className="mt-1 text-[15px] leading-relaxed text-stone-700 dark:text-navy-100">
            Ainbodh answers only from the sections its search finds. It didn't find an answer there, but the law may still
            cover this in another section.
            {explanation !== "" && " " + explanation}
          </p>
        </div>
      </div>
      {related.length > 0 && (
        <div className="mt-5">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-stone-600 dark:text-stone-300">
            Closest sections we found
          </p>
          <div className="flex flex-wrap gap-2">
            {related.map((section) => (
              <button
                key={section.label}
                type="button"
                onClick={(event) => openSource(section, [], event.currentTarget)}
                className="rounded-full border border-stone-200 bg-white px-3 py-1.5 text-left text-sm text-navy-800 hover:border-stone-400 dark:border-stone-100/10 dark:bg-navy-950 dark:text-navy-100 dark:hover:border-stone-100/30"
              >
                {section.label.split(", ").slice(1).join(", ")} · {section.title}
              </button>
            ))}
          </div>
        </div>
      )}
      {(notGiven.length > 0 || result.invalid_citations.length > 0) && (
        <p className="mt-4 flex items-start gap-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
          <AlertIcon className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            {notGiven.length > 0 &&
              "The explanation names " + notGiven.map((section) => section.label).join(" and ") + ", which the model was not given. "}
            {result.invalid_citations.length > 0 &&
              "It also mentions " + result.invalid_citations.join(" and ") + ", which " + (result.invalid_citations.length === 1 ? "does" : "do") + " not exist in the law."}
          </span>
        </p>
      )}
      {result.act_filter !== "all" && (
        <button
          type="button"
          onClick={askBothLaws}
          className="mt-5 text-sm font-medium text-crimson-700 hover:underline dark:text-crimson-300"
        >
          Search both laws instead →
        </button>
      )}
    </div>
  );
}
