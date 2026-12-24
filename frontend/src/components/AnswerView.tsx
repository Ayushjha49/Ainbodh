import { useState } from "react";
import type { ActFilterId, AskResult, Section } from "../api.ts";
import {
  chipsForCitation,
  numberSources,
  refusalExplanation,
  snippet,
  toBlocks,
  toTokens,
  withoutDisclaimer,
} from "../answerText.ts";
import type { Chip as ChipData, Source } from "../answerText.ts";
import { findCited, reflowSection } from "../reflow.ts";
import { AlertIcon, BookIcon, CompassIcon } from "./Icons.tsx";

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
      <div className="mb-4 flex items-center gap-2 text-xs font-medium text-navy-500 dark:text-navy-300">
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
      <p className="mb-4 flex items-center gap-2 text-sm text-navy-600 dark:text-navy-200">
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

function Answer({ result, unitOfAct, openSource }: { result: AskResult; unitOfAct: Record<string, string>; openSource: Props["openSource"] }) {
  const [showDetails, setShowDetails] = useState(false);
  const text = withoutDisclaimer(result.answer);
  const sources = numberSources(text, result.citations, unitOfAct);

  function renderText(line: string) {
    const tokens = toTokens(line);
    // A chip sits right after its word: "health¹", not "health ¹"
    for (let i = 0; i + 1 < tokens.length; i++) {
      if (tokens[i].kind === "text" && tokens[i + 1].kind === "bracket" && chipsForCitation(tokens[i + 1].text, sources, unitOfAct).length > 0) {
        tokens[i] = { kind: "text", text: tokens[i].text.replace(/\s+$/, "") };
      }
    }
    return tokens.map((token, i) => {
      if (token.kind === "bold") {
        return <strong key={i} className="font-semibold">{token.text}</strong>;
      }
      if (token.kind === "text") {
        return <span key={i}>{token.text}</span>;
      }
      if (token.kind === "mention") {
        // A citation outside brackets, like "(Section 45)": keep the words, add the chip after them
        const words = token.bold ? <strong className="font-semibold">{token.text}</strong> : token.text;
        return (
          <span key={i} className="whitespace-nowrap">
            {words}
            {chipsForCitation(token.text, sources, unitOfAct).map((chip) => (
              <Chip key={chip.source.index} chip={chip} onOpen={(opener) => openSource(chip.source.section, [chip.parts], opener)} />
            ))}
          </span>
        );
      }
      const chips = chipsForCitation(token.text, sources, unitOfAct);
      if (chips.length === 0) {
        // Not a citation, or a section that does not exist: keep the words, quietly
        const isInvalid = result.invalid_citations.some((label) => token.text.includes(label.split(", ").pop() ?? "~"));
        return (
          <span key={i} className={isInvalid ? "text-sm text-stone-500 line-through dark:text-navy-300" : ""}
            title={isInvalid ? "This section does not exist in the law" : undefined}>
            {token.text}
          </span>
        );
      }
      return (
        <span key={i} className="whitespace-nowrap">
          {chips.map((chip) => (
            <Chip key={chip.source.index} chip={chip} onOpen={(opener) => openSource(chip.source.section, [chip.parts], opener)} />
          ))}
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
            <ul key={i} className="ml-5 list-disc space-y-2 marker:text-navy-300">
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
          <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-navy-500 dark:text-navy-300">Sources</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            {sources.map((source) => (
              <SourceCard key={source.index} source={source} onOpen={(opener) => openSource(source.section, source.partsList, opener)} />
            ))}
          </div>
        </section>
      )}

      <div className="mt-5">
        <button
          type="button"
          onClick={() => setShowDetails(!showDetails)}
          aria-expanded={showDetails}
          className="text-xs text-navy-500 hover:text-navy-800 dark:text-navy-300 dark:hover:text-navy-100"
        >
          {showDetails ? "Hide details" : "Details"}
        </button>
        {showDetails && (
          <div className="mt-2 rounded-lg bg-stone-100 p-3 text-xs text-navy-600 dark:bg-navy-900 dark:text-navy-200">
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

function Chip({ chip, onOpen }: { chip: ChipData; onOpen: (opener: HTMLElement) => void }) {
  const source = chip.source;
  const name = source.section.label + chip.parts.map((part) => "(" + part + ")").join("");
  return (
    <button
      type="button"
      onClick={(event) => onOpen(event.currentTarget)}
      title={name}
      aria-label={"Source " + source.index + ": " + name}
      className="mx-0.5 inline-flex h-[1.35rem] min-w-[1.35rem] -translate-y-px items-center justify-center rounded-md bg-navy-100 px-1 align-middle text-[11.5px] font-semibold text-navy-800 transition-colors hover:bg-crimson-700 hover:text-white dark:bg-navy-800 dark:text-navy-100 dark:hover:bg-crimson-600"
    >
      {source.index}
    </button>
  );
}

function SourceCard({ source, onOpen }: { source: Source; onOpen: (opener: HTMLElement) => void }) {
  const section = source.section;
  // One cited sub-section goes in the title ("Section 45(7)"); several are listed in the panel
  let name = section.label.split(", ").slice(1).join(", ");
  if (source.partsList.length === 1) {
    name = name + source.partsList[0].map((part) => "(" + part + ")").join("");
  }
  // The snippet: the first cited sub-section when we can find it, else the start of the section
  let text = "";
  if (section.text) {
    const paragraphs = reflowSection(section.text, section.title);
    const cited = findCited(paragraphs, source.partsList[0] ?? []);
    text = cited ? paragraphs[cited[0]].text : (paragraphs[0]?.text ?? "");
  }
  return (
    <button
      type="button"
      onClick={(event) => onOpen(event.currentTarget)}
      className="group flex flex-col rounded-xl border border-stone-200 bg-white p-4 text-left transition hover:border-navy-300 hover:shadow-sm dark:border-navy-700 dark:bg-navy-900 dark:hover:border-navy-500"
    >
      <span className="flex items-center gap-2 text-xs text-navy-500 dark:text-navy-300">
        <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-md bg-navy-100 px-1 text-[11px] font-semibold text-navy-800 dark:bg-navy-800 dark:text-navy-100">
          {source.index}
        </span>
        {section.act_name}
      </span>
      <span className="mt-2 text-[15px] font-semibold text-navy-950 group-hover:text-crimson-800 dark:text-white dark:group-hover:text-crimson-200">
        {name} · {section.title}
      </span>
      <span className="mt-1 line-clamp-2 text-sm leading-relaxed text-navy-600 dark:text-navy-200">{snippet(text)}</span>
    </button>
  );
}

function Refusal({ result, openSource, askBothLaws }: { result: AskResult; openSource: Props["openSource"]; askBothLaws: () => void }) {
  const explanation = refusalExplanation(result.answer).replace(/\[([^\]]*)\]/g, "$1");
  const related = result.sections_given.slice(0, 3);
  return (
    <div className="rounded-2xl border border-navy-100 bg-navy-50/70 p-5 sm:p-6 dark:border-navy-800 dark:bg-navy-900">
      <div className="flex items-start gap-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-white text-navy-600 shadow-sm dark:bg-navy-800 dark:text-navy-200">
          <CompassIcon />
        </span>
        <div>
          <h3 className="text-lg font-semibold text-navy-950 dark:text-white">{NOT_FOUND[result.act_filter]}</h3>
          <p className="mt-1 text-[15px] leading-relaxed text-navy-700 dark:text-navy-100">
            Ainbodh answers only from the sections its search finds. It didn't find an answer there, but the law may still
            cover this in another section.
            {explanation !== "" && " " + explanation}
          </p>
        </div>
      </div>
      {related.length > 0 && (
        <div className="mt-5">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-navy-500 dark:text-navy-300">Closest sections we found</p>
          <div className="flex flex-wrap gap-2">
            {related.map((section) => (
              <button
                key={section.label}
                type="button"
                onClick={(event) => openSource(section, [], event.currentTarget)}
                className="rounded-full border border-navy-200 bg-white px-3 py-1.5 text-left text-sm text-navy-800 hover:border-navy-400 dark:border-navy-700 dark:bg-navy-950 dark:text-navy-100"
              >
                {section.label.split(", ").slice(1).join(", ")} · {section.title}
              </button>
            ))}
          </div>
        </div>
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
