import type { AskResult, Section } from "../api.ts";
import { splitAnswer, unitOfSection, unitsInText } from "../citations.ts";

interface Props {
  result: AskResult;
  unitOfAct: Record<string, string>; // "labour" -> "Section", "constitution" -> "Article"
  filterLabel: string;
  openSection: (section: Section) => void;
  openedLabel: string | null;
}

// The citations from the API that a [bracket] in the answer refers to
function citationsInBracket(text: string, result: AskResult, unitOfAct: Record<string, string>): Section[] {
  const matches: Section[] = [];
  for (const unit of unitsInText(text)) {
    for (const citation of result.citations) {
      const own = unitOfSection(citation.number, unitOfAct[citation.act]);
      if (own.unit === unit.unit && own.number === unit.number) {
        matches.push(citation);
      }
    }
  }
  return matches;
}

export default function AnswerView({ result, unitOfAct, filterLabel, openSection, openedLabel }: Props) {
  if (result.refused) {
    return (
      <section className="rounded-xl border border-amber-300 bg-amber-50 p-5">
        <h2 className="text-base font-semibold text-amber-900">Not covered by the {filterLabel === "Both laws" ? "two laws" : filterLabel}</h2>
        <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-amber-900">{result.answer}</p>
        <p className="mt-3 text-sm text-amber-800">
          This app answers only from the law it searched, so it says so instead of guessing.
          {result.act_filter !== "all" ? " If the question might be covered by the other law, try \"Both laws\"." : ""}
        </p>
        <Footer result={result} />
      </section>
    );
  }

  const parts = splitAnswer(result.answer);
  return (
    <section className="rounded-xl border border-stone-200 bg-white p-5 shadow-sm">
      <h2 className="mb-2 text-xs font-medium uppercase tracking-wide text-stone-500">Answer</h2>
      <p className="whitespace-pre-line leading-relaxed text-stone-900">
        {parts.map((part, index) => {
          if (!part.isCitation) {
            return <span key={index}>{part.text}</span>;
          }
          const matches = citationsInBracket(part.text, result, unitOfAct);
          if (matches.length === 0) {
            // A section that does not exist in the law: keep the text, but mark it
            return (
              <span key={index} title="This section number does not exist in the law" className="text-red-700 line-through decoration-1">
                {part.text}
              </span>
            );
          }
          return (
            <span key={index}>
              {matches.map((citation) => (
                <button
                  key={citation.label}
                  type="button"
                  onClick={() => openSection(citation)}
                  className={
                    "mx-0.5 rounded px-1.5 py-0.5 text-sm font-medium transition " +
                    (openedLabel === citation.label ? "bg-red-800 text-white" : "bg-red-50 text-red-800 hover:bg-red-100")
                  }
                >
                  {matches.length === 1 ? part.text.slice(1, -1) : citation.label}
                </button>
              ))}
            </span>
          );
        })}
      </p>

      {result.invalid_citations.length > 0 && (
        <p className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-800">
          The answer mentions {result.invalid_citations.join(", ")}, which does not exist in the law.
          Treat that part of the answer with care.
        </p>
      )}

      <details className="mt-4 text-sm">
        <summary className="cursor-pointer text-stone-600 hover:text-stone-900">
          Sections the answer was based on ({result.sections_given.length} searched, {result.citations.length} cited)
        </summary>
        <ul className="mt-2 space-y-1">
          {result.sections_given.map((section) => (
            <li key={section.label}>
              <button
                type="button"
                onClick={() => openSection(section)}
                className={"text-left hover:underline " + (section.cited ? "font-semibold text-red-800" : "text-stone-700")}
              >
                {section.act_name}, {section.heading}
                {section.cited ? " (cited)" : ""}
              </button>
            </li>
          ))}
        </ul>
      </details>

      <Footer result={result} />
    </section>
  );
}

function Footer({ result }: { result: AskResult }) {
  return (
    <p className="mt-4 border-t border-stone-200 pt-3 text-xs text-stone-500">
      Answered in {result.timing.total_seconds.toFixed(1)} s (search {result.timing.search_seconds.toFixed(1)} s,
      model {result.timing.gemini_seconds.toFixed(1)} s). {result.note}
    </p>
  );
}
