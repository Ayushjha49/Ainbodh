import { useEffect, useRef } from "react";
import type { ActFilter, ActFilterId } from "../api.ts";
import ActPicker from "./ActPicker.tsx";
import { ArrowUpIcon } from "./Icons.tsx";

interface Props {
  question: string;
  onChange: (text: string) => void;
  onSubmit: () => void;
  filters: ActFilter[];
  actFilter: ActFilterId;
  onSelectFilter: (id: ActFilterId) => void;
  maxChars: number;
  busy: boolean;
  size: "hero" | "compact";
  placeholder: string;
}

// The search box: a growing text area, the Act picker inside it, and a send button
export default function SearchBox(props: Props) {
  const { question, onChange, onSubmit, maxChars, busy, size } = props;
  const box = useRef<HTMLTextAreaElement>(null);
  const tooLong = question.length > maxChars;
  const canAsk = question.trim() !== "" && !tooLong && !busy;

  // Grow with the text, up to a limit
  useEffect(() => {
    const area = box.current;
    if (area) {
      area.style.height = "auto";
      area.style.height = Math.min(area.scrollHeight, 220) + "px";
    }
  }, [question]);

  function submit() {
    if (canAsk) {
      onSubmit();
    }
  }

  const textSize = size === "hero" ? "text-lg min-h-[3.5rem]" : "text-base min-h-[2.75rem]";

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
      className={
        "rounded-2xl border bg-white shadow-sm transition-colors focus-within:border-navy-400 focus-within:shadow-md dark:bg-navy-900 " +
        (tooLong ? "border-crimson-400" : "border-stone-200 dark:border-navy-700")
      }
    >
      <label htmlFor={"question-" + size} className="sr-only">Your question</label>
      <textarea
        id={"question-" + size}
        ref={box}
        rows={1}
        value={question}
        autoFocus={size === "hero"}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          // Enter asks; Shift+Enter makes a new line
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            submit();
          }
        }}
        placeholder={props.placeholder}
        className={
          "block w-full resize-none bg-transparent px-4 pt-4 pb-2 text-navy-950 placeholder:text-stone-500 focus:outline-none dark:text-white dark:placeholder:text-navy-400 " +
          textSize
        }
      />
      <div className="flex items-center justify-between gap-3 px-3 pb-3">
        <ActPicker filters={props.filters} selected={props.actFilter} onSelect={props.onSelectFilter} disabled={busy} />
        <div className="flex items-center gap-3">
          {question.length > maxChars * 0.8 && (
            <span className={"text-xs tabular-nums " + (tooLong ? "font-medium text-crimson-600 dark:text-crimson-300" : "text-stone-500 dark:text-navy-300")}>
              {question.length}/{maxChars}
            </span>
          )}
          <button
            type="submit"
            disabled={!canAsk}
            aria-label="Ask"
            className={
              "flex h-9 w-9 shrink-0 items-center justify-center rounded-full transition-colors " +
              (canAsk
                ? "bg-crimson-700 text-white hover:bg-crimson-800"
                : "bg-stone-100 text-stone-400 dark:bg-navy-800 dark:text-navy-500")
            }
          >
            <ArrowUpIcon className="h-[18px] w-[18px]" />
          </button>
        </div>
      </div>
    </form>
  );
}
