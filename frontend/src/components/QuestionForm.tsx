import { useEffect, useRef, useState } from "react";
import type { ActFilter, ActFilterId } from "../api.ts";
import ActPicker from "./ActPicker.tsx";
import { ArrowUpIcon, SpinnerIcon } from "./Icons.tsx";
import { describeFocus, sendAction, shouldTypeToFocus } from "../searchBox.ts";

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
  collapsible?: boolean; // on a phone, shrink to one line while empty and not in use
}

// Below 640px (phones) the bottom question box can shrink to one line
const NARROW_SCREEN_QUERY = "(max-width: 639px)";

function useNarrowScreen(): boolean {
  const [narrow, setNarrow] = useState(window.matchMedia(NARROW_SCREEN_QUERY).matches);
  useEffect(() => {
    const query = window.matchMedia(NARROW_SCREEN_QUERY);
    function onChange() {
      setNarrow(query.matches);
    }
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }, []);
  return narrow;
}

// Shown in the send button while an answer is being written. With reduced motion it stays still.
function BusyIcon() {
  return <SpinnerIcon className="h-[18px] w-[18px] animate-spin motion-reduce:animate-none" />;
}

// The search box: a growing text area, the Act picker inside it, and a send button
export default function SearchBox(props: Props) {
  const { question, onChange, onSubmit, maxChars, busy, size } = props;
  const box = useRef<HTMLTextAreaElement>(null);
  const tooLong = question.length > maxChars;

  // The one-line phone version. "open" is our own state, not "focus is inside the form":
  // Safari on iPhone often does not focus a button when it is tapped, so a law could not be
  // chosen if the box closed whenever the text area lost focus.
  // Open: a tap on the line, or focus. Close: a tap outside, or keyboard focus moving outside,
  // and only while the box is empty.
  const wrapper = useRef<HTMLDivElement>(null);
  const narrow = useNarrowScreen();
  const [open, setOpen] = useState(false);
  const focusTextAfterOpening = useRef(false);
  const collapsed = props.collapsible === true && narrow && !open && question === "";

  function openBox() {
    focusTextAfterOpening.current = true;
    setOpen(true);
  }

  useEffect(() => {
    if (open && focusTextAfterOpening.current) {
      focusTextAfterOpening.current = false;
      box.current?.focus({ preventScroll: true });
    }
  }, [open]);

  useEffect(() => {
    if (!props.collapsible || !open) {
      return;
    }
    // A tap outside, or focus arriving on something outside (keyboard). Focus that simply
    // leaves, as when Safari taps a button without focusing it, does not close the box.
    function closeIfOutside(event: Event) {
      const target = event.target as Node;
      // The event that opened the box can still be on its way up, with the one-line button
      // (now removed from the page) as its target: that is not "outside"
      if (!target.isConnected) {
        return;
      }
      const inside = wrapper.current !== null && wrapper.current.contains(target);
      if (!inside && question === "") {
        setOpen(false);
      }
    }
    document.addEventListener("pointerdown", closeIfOutside);
    document.addEventListener("focusin", closeIfOutside);
    return () => {
      document.removeEventListener("pointerdown", closeIfOutside);
      document.removeEventListener("focusin", closeIfOutside);
    };
  }, [open, question, props.collapsible]);

  // Type-to-focus: a printable key pressed outside any text field goes into this box
  // (rules in searchBox.ts). The character is added here, not left to the browser, so it also
  // works when the phone box is still folded to one line and has no text area yet.
  const focusAtEndAfterTyping = useRef(false);
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (!shouldTypeToFocus(event, describeFocus(document))) {
        return;
      }
      event.preventDefault();
      focusAtEndAfterTyping.current = true;
      setOpen(true);
      onChange(question + event.key);
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [question, onChange]);

  // After such a key: cursor into the box, at the end of the text
  useEffect(() => {
    const area = box.current;
    if (focusAtEndAfterTyping.current && area) {
      focusAtEndAfterTyping.current = false;
      area.focus({ preventScroll: true });
      area.setSelectionRange(area.value.length, area.value.length);
    }
  }, [question]);

  // Grow with the text, up to a limit
  useEffect(() => {
    const area = box.current;
    if (area) {
      area.style.height = "auto";
      area.style.height = Math.min(area.scrollHeight, 220) + "px";
    }
  }, [question]);

  // Enter or the send button. An empty (or too long) box sends nothing; the cursor goes into it.
  function submit() {
    const action = sendAction(question, maxChars, busy);
    if (action === "ask") {
      onSubmit();
    } else if (action === "focus") {
      box.current?.focus({ preventScroll: true });
    }
  }

  const textSize = size === "hero" ? "text-lg min-h-[3.5rem]" : "text-base min-h-[2.75rem]";
  const chosenLabel = props.filters.find((f) => f.id === props.actFilter)?.label ?? "";

  if (collapsed) {
    return (
      <div ref={wrapper}>
        <button
          type="button"
          onClick={openBox}
          onFocus={openBox}
          aria-label={props.placeholder + " Searching: " + chosenLabel}
          className="flex h-12 w-full items-center gap-2 rounded-2xl border border-stone-200 bg-white pr-1.5 pl-4 text-left shadow-sm dark:border-navy-700 dark:bg-navy-900"
        >
          <span className="min-w-0 flex-1 truncate text-base text-stone-500 dark:text-stone-400">{props.placeholder}</span>
          <span className="shrink-0 rounded-full bg-navy-900 px-3 py-1 text-[13px] font-medium text-white dark:bg-white dark:text-navy-950">
            {chosenLabel}
          </span>
          <span
            aria-hidden="true"
            className={
              "flex h-9 w-9 shrink-0 items-center justify-center rounded-full " +
              (busy
                ? "bg-crimson-100 text-crimson-800 dark:bg-navy-800 dark:text-crimson-200"
                : "bg-crimson-700 text-white")
            }
          >
            {busy ? <BusyIcon /> : <ArrowUpIcon className="h-[18px] w-[18px]" />}
          </span>
        </button>
      </div>
    );
  }

  return (
    <div ref={wrapper} onFocus={() => setOpen(true)}>
    <form
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
      className={
        // One 1.5px border that turns darker on focus (no separate ring). A question over the
        // limit keeps its crimson border while focused, so the warning stays visible as you type.
        "rounded-2xl border-[1.5px] bg-white shadow-sm transition-colors focus-within:shadow-md dark:bg-navy-900 " +
        (tooLong
          ? "border-crimson-400 focus-within:border-crimson-600 dark:focus-within:border-crimson-300"
          : "border-stone-200 focus-within:border-stone-600 dark:border-navy-700 dark:focus-within:border-stone-300")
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
          "block w-full resize-none bg-transparent px-4 pt-4 pb-2 text-navy-950 placeholder:text-stone-500 focus:outline-none dark:text-white dark:placeholder:text-stone-400 " +
          textSize
        }
      />
      <div className="flex items-center justify-between gap-3 px-3 pb-3">
        <ActPicker filters={props.filters} selected={props.actFilter} onSelect={props.onSelectFilter} disabled={busy} />
        <div className="flex items-center gap-3">
          {question.length > maxChars * 0.8 && (
            <span className={"text-xs tabular-nums " + (tooLong ? "font-medium text-crimson-600 dark:text-crimson-300" : "text-stone-500 dark:text-stone-300")}>
              {question.length}/{maxChars}
            </span>
          )}
          <button
            type="submit"
            disabled={busy}
            aria-label={busy ? "Answering…" : "Ask"}
            aria-busy={busy}
            className={
              "flex h-9 w-9 shrink-0 items-center justify-center rounded-full transition-colors motion-reduce:transition-none " +
              (busy
                ? "bg-crimson-100 text-crimson-800 dark:bg-navy-800 dark:text-crimson-200"
                : "bg-crimson-700 text-white hover:bg-crimson-800")
            }
          >
            {busy ? <BusyIcon /> : <ArrowUpIcon className="h-[18px] w-[18px]" />}
          </button>
        </div>
      </div>
    </form>
    </div>
  );
}
