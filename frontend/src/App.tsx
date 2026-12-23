import { useEffect, useState } from "react";
import { ask, getActs, getSection } from "./api.ts";
import type { ActFilterId, ActsInfo, AskResult, Section } from "./api.ts";
import ActPicker from "./components/ActPicker.tsx";
import AnswerView from "./components/AnswerView.tsx";
import QuestionForm from "./components/QuestionForm.tsx";
import SectionPanel from "./components/SectionPanel.tsx";

// The user's last chosen law is remembered in this browser (never "All" by default)
const SAVED_FILTER_KEY = "nepal-law-qa-act";

function savedFilter(): ActFilterId {
  const saved = localStorage.getItem(SAVED_FILTER_KEY);
  if (saved === "labour" || saved === "constitution" || saved === "all") {
    return saved;
  }
  return "labour";
}

export default function App() {
  const [info, setInfo] = useState<ActsInfo | null>(null);
  const [startError, setStartError] = useState<string | null>(null);
  const [actFilter, setActFilter] = useState<ActFilterId>(savedFilter());
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AskResult | null>(null);

  const [openSection, setOpenSection] = useState<Section | null>(null);
  const [sectionLoading, setSectionLoading] = useState(false);
  const [sectionError, setSectionError] = useState<string | null>(null);

  useEffect(() => {
    getActs()
      .then(setInfo)
      .catch(() => setStartError("Could not reach the server. Is the API running?"));
  }, []);

  function chooseFilter(id: ActFilterId) {
    setActFilter(id);
    localStorage.setItem(SAVED_FILTER_KEY, id);
  }

  async function onAsk() {
    setLoading(true);
    setError(null);
    setResult(null);
    setOpenSection(null);
    setSectionError(null);
    try {
      const answer = await ask(question, actFilter);
      setResult(answer);
      // Open the first cited section right away, so the law text is beside the answer
      if (answer.citations.length > 0) {
        setOpenSection(answer.citations[0]);
      }
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Something went wrong. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  async function showSection(section: Section) {
    setSectionError(null);
    if (section.text) {
      setOpenSection(section);
      return;
    }
    // A section that was searched but not cited: fetch its text
    setSectionLoading(true);
    setOpenSection(null);
    try {
      setOpenSection(await getSection(section.act, section.number));
    } catch (problem) {
      setSectionError(problem instanceof Error ? problem.message : "Could not load the section.");
    } finally {
      setSectionLoading(false);
    }
  }

  if (startError) {
    return <p className="p-8 text-red-700">{startError}</p>;
  }
  if (!info) {
    return <p className="animate-pulse p-8 text-stone-500">Loading...</p>;
  }

  const unitOfAct: Record<string, string> = {};
  for (const act of info.acts) {
    unitOfAct[act.id] = act.unit;
  }
  const selected = info.filters.find((f) => f.id === actFilter) ?? info.filters[0];
  const resultFilter = result ? info.filters.find((f) => f.id === result.act_filter) : undefined;

  return (
    <div className="mx-auto max-w-7xl px-4 py-8">
      <header className="mb-6">
        <h1 className="text-2xl font-bold text-stone-900">Ask Nepal's laws</h1>
        <p className="mt-1 max-w-2xl text-sm text-stone-600">
          Ask a question in plain English. The app finds the relevant parts of the Labour Act 2074 or the
          Constitution of Nepal, answers only from them, and shows the exact text it relied on.
        </p>
      </header>

      <div className="grid gap-6 lg:grid-cols-2">
        <main className="space-y-5">
          <ActPicker filters={info.filters} selected={actFilter} onSelect={chooseFilter} disabled={loading} />
          <QuestionForm
            question={question}
            onChange={setQuestion}
            onSubmit={onAsk}
            examples={selected.examples}
            maxChars={info.max_question_chars}
            loading={loading}
          />

          {loading && (
            <div className="animate-pulse rounded-xl border border-stone-200 bg-white p-5 text-sm text-stone-600">
              Searching the law and writing the answer. This usually takes 5 to 10 seconds...
            </div>
          )}
          {error && <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</div>}
          {result && (
            <AnswerView
              result={result}
              unitOfAct={unitOfAct}
              filterLabel={resultFilter ? resultFilter.label : ""}
              openSection={showSection}
              openedLabel={openSection ? openSection.label : null}
            />
          )}
        </main>

        <div className="lg:sticky lg:top-8 lg:self-start">
          <SectionPanel
            section={openSection}
            loading={sectionLoading}
            error={sectionError}
            onClose={() => {
              setOpenSection(null);
              setSectionError(null);
            }}
          />
        </div>
      </div>

      <footer className="mt-10 border-t border-stone-200 pt-4 text-xs text-stone-500">
        <p className="font-medium text-stone-700">This is information, not legal advice.</p>
        <p className="mt-1">
          Labour Act 2074: unofficial English translation, which may not include later amendments. Constitution of
          Nepal 2072: official English translation by the Nepal Law Commission, with the First and Second Amendments.
          Questions are not stored.
        </p>
      </footer>
    </div>
  );
}
