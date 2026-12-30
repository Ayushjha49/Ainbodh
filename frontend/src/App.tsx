import { useCallback, useEffect, useRef, useState } from "react";
import { ask, getActs, getSection } from "./api.ts";
import type { ActFilterId, ActsInfo, Section } from "./api.ts";
import TurnView from "./components/AnswerView.tsx";
import type { Turn } from "./components/AnswerView.tsx";
import { MoonIcon, PlusIcon, SunIcon } from "./components/Icons.tsx";
import { Wordmark } from "./components/Logo.tsx";
import SearchBox from "./components/QuestionForm.tsx";
import LawPanel from "./components/SectionPanel.tsx";
import type { PanelState } from "./components/SectionPanel.tsx";
import StartScreen from "./components/StartScreen.tsx";

// The law the user last chose is remembered in this browser (never "Both laws" by default).
// Questions and answers live only in memory: nothing is stored.
// The key was renamed from "nepal-law-qa-act", so each browser starts once on the Labour Act again.
const SAVED_FILTER_KEY = "ainbodh-act";
const SAVED_THEME_KEY = "ainbodh-theme";

// From this width the law panel sits beside the answer instead of over it
const WIDE_SCREEN_QUERY = "(min-width: 1280px)";
const DOCKED_PANEL_WIDTH = "36rem";

// True while the window is at least 1280px wide (updates when the window is resized)
function useWideScreen(): boolean {
  const [wide, setWide] = useState(window.matchMedia(WIDE_SCREEN_QUERY).matches);
  useEffect(() => {
    const query = window.matchMedia(WIDE_SCREEN_QUERY);
    function onChange() {
      setWide(query.matches);
    }
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }, []);
  return wide;
}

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
  const [turns, setTurns] = useState<Turn[]>([]);
  const [panel, setPanel] = useState<PanelState | null>(null);
  const [dark, setDark] = useState(document.documentElement.classList.contains("dark"));
  const nextId = useRef(1);
  // The button that last opened the law panel: focus goes back to it when the user closes the panel
  const panelOpener = useRef<HTMLElement | null>(null);
  // Counts section loads, so a slow load can't replace a section the user opened after it
  const panelLoads = useRef(0);
  // The input bar at the bottom is fixed and grows with the text, so the thread
  // gets bottom space equal to the bar's real height (plus a little extra)
  const inputBar = useRef<HTMLDivElement>(null);
  const [barHeight, setBarHeight] = useState(0);
  const wide = useWideScreen();
  // Docked: the panel is open on a wide screen, so the page makes room for it
  const docked = wide && panel !== null;

  const hasTurns = turns.length > 0;
  useEffect(() => {
    const bar = inputBar.current;
    if (!bar) {
      return;
    }
    const watcher = new ResizeObserver(() => setBarHeight(bar.offsetHeight));
    watcher.observe(bar);
    return () => watcher.disconnect();
  }, [hasTurns]);

  useEffect(() => {
    getActs()
      .then(setInfo)
      .catch(() => setStartError("Ainbodh can't reach its server right now. Please try again in a moment."));
  }, []);

  function chooseFilter(id: ActFilterId) {
    setActFilter(id);
    localStorage.setItem(SAVED_FILTER_KEY, id);
  }

  function toggleTheme() {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
    localStorage.setItem(SAVED_THEME_KEY, next ? "dark" : "light");
  }

  const busy = turns.some((turn) => turn.status === "loading");

  async function runTurn(id: number, text: string, filter: ActFilterId) {
    try {
      const result = await ask(text, filter);
      setTurns((old) => old.map((t) => (t.id === id ? { ...t, status: "done", result: result } : t)));
    } catch (problem) {
      const message = problem instanceof Error ? problem.message : "Something went wrong. Please try again.";
      setTurns((old) => old.map((t) => (t.id === id ? { ...t, status: "error", error: message } : t)));
    }
  }

  function askQuestion(text: string, filter: ActFilterId = actFilter) {
    const trimmed = text.trim();
    if (trimmed === "" || busy) {
      return;
    }
    const id = nextId.current;
    nextId.current = id + 1;
    setTurns((old) => [...old, { id: id, question: trimmed, actFilter: filter, status: "loading" }]);
    setQuestion("");
    // The panel closes because of the new question, not because the user closed it: focus stays put
    panelOpener.current = null;
    panelLoads.current = panelLoads.current + 1; // a section still loading must not reopen the panel
    setPanel(null);
    // Show the new question at the top of the screen
    setTimeout(() => document.getElementById("turn-" + id)?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
    runTurn(id, trimmed, filter);
  }

  function retry(turn: Turn) {
    setTurns((old) => old.map((t) => (t.id === turn.id ? { ...t, status: "loading", error: undefined } : t)));
    runTurn(turn.id, turn.question, turn.actFilter);
  }

  function newQuestion() {
    setTurns([]);
    setQuestion("");
    panelOpener.current = null;
    panelLoads.current = panelLoads.current + 1; // a section still loading must not reopen the panel
    setPanel(null);
    window.scrollTo({ top: 0 });
  }

  async function openSource(section: Section, partsList: string[][], opener: HTMLElement) {
    panelOpener.current = opener;
    panelLoads.current = panelLoads.current + 1;
    const thisLoad = panelLoads.current;
    if (section.text) {
      setPanel({ section: section, partsList: partsList, loading: false, error: null });
      return;
    }
    // A section that was searched but not cited: fetch its text
    setPanel({ section: section, partsList: partsList, loading: true, error: null });
    try {
      const full = await getSection(section.act, section.number);
      if (thisLoad === panelLoads.current) {
        setPanel({ section: full, partsList: partsList, loading: false, error: null });
      }
    } catch (problem) {
      const message = problem instanceof Error ? problem.message : "Could not load this section.";
      if (thisLoad === panelLoads.current) {
        setPanel({ section: section, partsList: partsList, loading: false, error: message });
      }
    }
  }

  // The user closed the panel (Close button, Escape or the backdrop): focus goes back to the button that opened it
  const closePanel = useCallback(() => {
    const opener = panelOpener.current;
    panelOpener.current = null;
    panelLoads.current = panelLoads.current + 1; // a section still loading must not reopen the panel
    setPanel(null);
    if (opener && opener.isConnected) {
      opener.focus({ preventScroll: true });
    }
  }, []);

  const themeButton = (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
      className="rounded-full p-2 text-stone-600 hover:bg-stone-200/60 hover:text-navy-900 dark:text-stone-300 dark:hover:bg-stone-100/10 dark:hover:text-white"
    >
      {dark ? <SunIcon /> : <MoonIcon />}
    </button>
  );

  if (startError) {
    return <p className="mx-auto max-w-md p-10 text-center text-stone-700 dark:text-stone-200">{startError}</p>;
  }
  if (!info) {
    return <div className="flex min-h-screen items-center justify-center"><Wordmark size="md" /></div>;
  }

  const unitOfAct: Record<string, string> = {};
  for (const act of info.acts) {
    unitOfAct[act.id] = act.unit;
  }
  const labelOf = (id: ActFilterId) => info.filters.find((f) => f.id === id)?.label ?? id;

  return (
    <div
      className="flex min-h-screen flex-col transition-[padding] duration-300 ease-out"
      style={{ paddingRight: docked ? DOCKED_PANEL_WIDTH : 0 }}
    >
      {turns.length === 0 ? (
        <>
          <div className="flex justify-end px-4 pt-3">{themeButton}</div>
          <main className="flex-1">
            <StartScreen
              question={question}
              setQuestion={setQuestion}
              ask={(text) => askQuestion(text)}
              filters={info.filters}
              actFilter={actFilter}
              setActFilter={chooseFilter}
              maxChars={info.max_question_chars}
            />
          </main>
        </>
      ) : (
        <>
          <header className="sticky top-0 z-20 border-b border-stone-200/70 bg-stone-50/85 backdrop-blur dark:border-navy-800 dark:bg-navy-950/85">
            <div className="mx-auto flex max-w-3xl items-center justify-between px-4 py-2.5">
              <button type="button" onClick={newQuestion} aria-label="Ainbodh home">
                <Wordmark size="sm" />
              </button>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={newQuestion}
                  className="inline-flex items-center gap-1.5 rounded-full border border-stone-300 px-3 py-1.5 text-sm font-medium text-navy-800 hover:bg-white dark:border-navy-700 dark:text-navy-100 dark:hover:bg-stone-100/10"
                >
                  <PlusIcon className="h-4 w-4" />
                  New question
                </button>
                {themeButton}
              </div>
            </div>
          </header>

          <main className="mx-auto w-full max-w-3xl flex-1 px-4 pt-8" style={{ paddingBottom: barHeight + 32 }}>
            <div className="space-y-12">
              {turns.map((turn, i) => (
                <div key={turn.id} id={"turn-" + turn.id} className={i > 0 ? "border-t border-stone-200 pt-12 dark:border-navy-800" : ""}>
                  <TurnView
                    turn={turn}
                    filterLabel={labelOf(turn.actFilter)}
                    unitOfAct={unitOfAct}
                    openSource={openSource}
                    retry={() => retry(turn)}
                    askBothLaws={() => askQuestion(turn.question, "all")}
                  />
                </div>
              ))}
            </div>
          </main>

          <div
            ref={inputBar}
            style={{ right: docked ? DOCKED_PANEL_WIDTH : 0 }}
            className="fixed inset-x-0 bottom-0 z-10 transition-[right] duration-300 ease-out bg-gradient-to-t from-stone-50 via-stone-50/95 to-transparent pt-8 pb-[max(0.5rem,env(safe-area-inset-bottom))] dark:from-navy-950 dark:via-navy-950/95"
          >
            <div className="mx-auto max-w-3xl px-4">
              <SearchBox
                question={question}
                onChange={setQuestion}
                onSubmit={() => askQuestion(question)}
                filters={info.filters}
                actFilter={actFilter}
                onSelectFilter={chooseFilter}
                maxChars={info.max_question_chars}
                busy={busy}
                size="compact"
                collapsible={true}
                placeholder="Ask another question…"
              />
              <p className="mt-1.5 text-center text-xs text-stone-600 dark:text-stone-300">
                Ainbodh gives information, not legal advice. Not an official government service.
              </p>
            </div>
          </div>
        </>
      )}

      {turns.length === 0 && <Footer />}
      <LawPanel state={panel} onClose={closePanel} docked={docked} dockedWidth={DOCKED_PANEL_WIDTH} />
    </div>
  );
}

function Footer() {
  return (
    <footer className="mx-auto w-full max-w-3xl px-4 pb-8 text-center text-xs leading-relaxed text-stone-600 dark:text-stone-300">
      <p className="font-medium text-stone-600 dark:text-stone-200">Ainbodh gives information, not legal advice.</p>
      <p className="mt-1">
        Not an official government service. Labour Act 2074: unofficial English translation. Constitution of Nepal 2072:
        official English translation by the Nepal Law Commission, with the First and Second Amendments. Ainbodh does not store your questions. They are sent to Google Gemini to write the answer.
      </p>
    </footer>
  );
}
