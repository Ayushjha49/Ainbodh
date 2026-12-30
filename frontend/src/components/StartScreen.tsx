import type { ActFilter, ActFilterId } from "../api.ts";
import { Wordmark } from "./Logo.tsx";
import { ArrowUpIcon } from "./Icons.tsx";
import SearchBox from "./QuestionForm.tsx";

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

// The first screen: name, tagline, one search box, and example questions for the chosen law
export default function StartScreen(props: Props) {
  const selected = props.filters.find((f) => f.id === props.actFilter) ?? props.filters[0];
  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col items-center px-4 pt-[12vh] pb-16 sm:pt-[16vh]">
      <Wordmark size="lg" />
      <p className="mt-4 text-center text-lg text-navy-600 sm:text-xl dark:text-navy-200">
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
        <p className="mt-2 text-center text-sm text-navy-600 dark:text-navy-200">
          Answers cite sections of the Labour Act and the Constitution of Nepal.
        </p>
      </div>

      <div className="mt-6 grid w-full gap-3 sm:grid-cols-3">
        {selected.examples.map((example) => (
          <button
            key={example}
            type="button"
            onClick={() => props.ask(example)}
            className="group flex items-start justify-between gap-3 rounded-xl sm:flex-col border border-stone-200 bg-white/70 p-4 text-left text-sm leading-snug text-navy-800 transition motion-reduce:transition-none hover:border-stone-300 hover:bg-white hover:shadow-sm dark:border-navy-800 dark:bg-navy-900/60 dark:text-navy-100 dark:hover:border-stone-100/25 dark:hover:bg-stone-100/10"
          >
            <span>{example}</span>
            <ArrowUpIcon className="mt-0.5 h-4 w-4 shrink-0 rotate-45 text-navy-300 sm:self-end transition motion-reduce:transition-none group-hover:text-crimson-700 dark:text-navy-500 dark:group-hover:text-crimson-300" />
          </button>
        ))}
      </div>

    </div>
  );
}
