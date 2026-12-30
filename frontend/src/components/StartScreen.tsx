import type { ActFilter, ActFilterId } from "../api.ts";
import { Wordmark } from "./Logo.tsx";
import SearchBox from "./QuestionForm.tsx";
import { EXAMPLE_CHIPS } from "../examples.ts";

interface Props {
  question: string;
  setQuestion: (text: string) => void;
  ask: (question: string) => void;
  filters: ActFilter[];
  actFilter: ActFilterId;
  setActFilter: (id: ActFilterId) => void;
  maxChars: number;
}

const PLACEHOLDER: Record<ActFilterId, string> = {
  labour: "Ask about wages, leave, contracts, dismissal…",
  constitution: "Ask about rights, citizenship, government…",
  all: "Ask about work or your rights under either law…",
};

// The first screen: name, tagline, one search box, and example chips for the chosen law
export default function StartScreen(props: Props) {
  const chips = EXAMPLE_CHIPS[props.actFilter];
  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col items-center px-4 pt-[12vh] pb-16 sm:pt-[16vh]">
      <Wordmark size="lg" />
      <p className="mt-4 text-center text-lg text-stone-600 sm:text-xl dark:text-stone-200">
        Understand Nepal's laws in plain English.
      </p>

      <div className="mt-9 w-full">
        <SearchBox
          question={props.question}
          onChange={props.setQuestion}
          onSubmit={() => props.ask(props.question)}
          filters={props.filters}
          actFilter={props.actFilter}
          onSelectFilter={props.setActFilter}
          maxChars={props.maxChars}
          busy={false}
          size="hero"
          placeholder={PLACEHOLDER[props.actFilter]}
        />
        <p className="mt-2 text-center text-sm text-stone-600 dark:text-stone-200">
          Answers cite sections of the Labour Act and the Constitution of Nepal.
        </p>
      </div>

      {/* One row of short chips; each asks its full question. The row may be a little wider than
          the search box so that four chips fit on one line on a laptop; it wraps on small screens. */}
      <ul aria-label="Example questions" className="mt-6 flex w-[min(48rem,calc(100vw-2rem))] flex-wrap justify-center gap-2">
        {chips.map((chip) => (
          <li key={chip.question}>
            <button
              type="button"
              onClick={() => props.ask(chip.question)}
              title={chip.question}
              className="rounded-full border border-stone-200 bg-white px-3 py-1.5 text-sm whitespace-nowrap text-navy-800 transition-colors motion-reduce:transition-none hover:border-stone-300 hover:bg-stone-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-crimson-600 dark:border-navy-700 dark:bg-navy-900 dark:text-navy-100 dark:hover:border-stone-100/25 dark:hover:bg-stone-100/10 dark:focus-visible:outline-crimson-300"
            >
              {chip.label}
              <span className="sr-only">. Asks: {chip.question}</span>
            </button>
          </li>
        ))}
      </ul>

    </div>
  );
}
