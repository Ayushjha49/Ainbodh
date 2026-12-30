import { useEffect, useRef } from "react";
import type { Section } from "../api.ts";
import { findCited, reflowSection } from "../reflow.ts";
import type { ParagraphKind } from "../reflow.ts";
import { ChevronRightIcon, CloseIcon } from "./Icons.tsx";

export interface PanelState {
  section: Section | null; // with its text once loaded
  partsList: string[][]; // the cited sub-sections, e.g. [["7"]] for Section 45(7); [] = none
  loading: boolean;
  error: string | null;
}

interface Props {
  state: PanelState | null; // null = closed
  onClose: () => void;
  docked: boolean; // true = beside the answer on a wide screen, false = over the page
  dockedWidth: string;
}

const SOURCE_NOTE: Record<string, string> = {
  labour: "Labour Act 2074 (2017), unofficial English translation; it may not include later amendments.",
  constitution: "Constitution of Nepal 2072 (2015), official English translation by the Nepal Law Commission, with the First and Second Amendments.",
};

const INDENT: Record<ParagraphKind, string> = {
  clause: "",
  subclause: "ml-6",
  item: "ml-11",
  proviso: "ml-6 italic text-stone-700 dark:text-stone-200",
  provisoItem: "ml-11",
  list: "",
  text: "",
};

// "Chapter-9: Provisions Relating to Leave" -> "Chapter 9 · Provisions Relating to Leave"
function chapterName(chapter: string): string {
  return chapter.replace(/^(Chapter|Part)\s*-\s*(\d+)\s*:\s*/, "$1 $2 · ");
}

// "Section 144" + [["1","a"], ["1","b"]] -> "Section 144(1)(a) and (1)(b)"
function citedName(section: Section, partsList: string[][]): string {
  const name = section.label.split(", ").slice(1).join(", ");
  const parts = partsList.map((parts) => parts.map((part) => "(" + part + ")").join(""));
  if (parts.length <= 1) {
    return name + parts.join("");
  }
  return name + parts.slice(0, -1).join(", ") + " and " + parts[parts.length - 1];
}

// Paragraphs in groups: a run of cited paragraphs shares one highlight box
function groupParagraphs(count: number, isCited: (i: number) => boolean): { cited: boolean; indexes: number[] }[] {
  const groups: { cited: boolean; indexes: number[] }[] = [];
  for (let i = 0; i < count; i++) {
    const cited = isCited(i);
    const last = groups[groups.length - 1];
    if (last && last.cited && cited) {
      last.indexes.push(i);
    } else {
      groups.push({ cited: cited, indexes: [i] });
    }
  }
  return groups;
}

// The exact law text, in a panel that slides in from the right (full screen on a phone).
// On a wide screen it is docked beside the answer, with no backdrop.
export default function LawPanel({ state, onClose, docked, dockedWidth }: Props) {
  const firstCited = useRef<HTMLParagraphElement>(null);
  const textArea = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(false);
  const isOpen = state !== null;
  const section = state?.section ?? null;

  // When the panel opens, focus goes to its Close button. Opening another section while
  // it is already open does not move focus. preventScroll keeps the page from jumping.
  useEffect(() => {
    if (isOpen && !wasOpen.current) {
      closeButton.current?.focus({ preventScroll: true });
    }
    wasOpen.current = isOpen;
  }, [isOpen]);

  // If the window gets narrower while the panel is open, it becomes an overlay:
  // focus must then be inside it, because Tab is kept inside it from now on
  useEffect(() => {
    if (isOpen && !docked && !panel.current?.contains(document.activeElement)) {
      closeButton.current?.focus({ preventScroll: true });
    }
  }, [docked]);

  // Escape closes the panel in both modes. In overlay mode, Tab and Shift+Tab stay inside the panel.
  useEffect(() => {
    if (!isOpen) {
      return;
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key !== "Tab" || docked || !panel.current) {
        return;
      }
      const focusable: HTMLElement[] = [];
      for (const element of panel.current.querySelectorAll<HTMLElement>("button, a[href], [tabindex]:not([tabindex='-1'])")) {
        if (!element.hasAttribute("disabled")) {
          focusable.push(element);
        }
      }
      if (focusable.length === 0) {
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      const active = document.activeElement;
      const inside = panel.current.contains(active);
      if (event.shiftKey && (active === first || !inside)) {
        event.preventDefault();
        last.focus({ preventScroll: true });
      } else if (!event.shiftKey && (active === last || !inside)) {
        event.preventDefault();
        first.focus({ preventScroll: true });
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, docked, onClose]);

  const paragraphs = section?.text ? reflowSection(section.text, section.title) : [];
  const ranges: [number, number][] = [];
  const foundParts: string[][] = [];
  for (const parts of state?.partsList ?? []) {
    const range = findCited(paragraphs, parts);
    if (range) {
      ranges.push(range);
      foundParts.push(parts);
    }
  }
  const isCited = (i: number) => ranges.some((range) => i >= range[0] && i <= range[1]);
  const firstCitedIndex = ranges.length > 0 ? Math.min(...ranges.map((range) => range[0])) : -1;

  // Bring the cited sub-section into view once the text is there.
  // Only the panel's own text area scrolls (scrollIntoView could also move the page behind it).
  useEffect(() => {
    const area = textArea.current;
    const cited = firstCited.current;
    if (!area) {
      return;
    }
    if (!cited) {
      area.scrollTo({ top: 0 });
      return;
    }
    const middle = cited.offsetTop + cited.offsetHeight / 2;
    area.scrollTo({ top: Math.max(0, middle - area.clientHeight / 2), behavior: "smooth" });
  }, [section?.label, section?.text, JSON.stringify(state?.partsList)]);

  return (
    <>
      <div
        onClick={onClose}
        className={
          "fixed inset-0 z-30 bg-navy-950/25 backdrop-blur-[1px] transition-opacity duration-200 " +
          (isOpen && !docked ? "opacity-100" : "pointer-events-none opacity-0")
        }
      />
      {/* Overlay: a modal dialog. Docked: a side panel next to the answer, not modal. */}
      <aside
        ref={panel}
        data-law-panel=""
        role={docked ? undefined : "dialog"}
        aria-modal={docked || !isOpen ? undefined : true}
        aria-label={section ? section.label : "Law text"}
        style={docked ? { width: dockedWidth } : undefined}
        className={
          "fixed inset-y-0 right-0 z-40 flex w-full flex-col bg-white transition-transform duration-300 ease-out sm:w-[36rem] dark:bg-navy-900 " +
          (docked ? "border-l border-stone-200 dark:border-navy-700 " : "shadow-2xl ") +
          (isOpen ? "visible translate-x-0" : "invisible translate-x-full")
        }
      >
        <header className="border-b border-stone-200 px-5 pt-4 pb-4 sm:px-7 dark:border-navy-700">
          <div className="flex items-start justify-between gap-4">
            <nav aria-label="Where this is in the law" className="flex min-w-0 flex-wrap items-center gap-1 text-xs text-stone-600 dark:text-stone-300">
              {section && (
                <>
                  <span className="font-medium text-stone-700 dark:text-navy-100">{section.act_name}</span>
                  {section.chapter && (
                    <>
                      <ChevronRightIcon className="h-3 w-3 shrink-0" />
                      <span className="truncate">{chapterName(section.chapter)}</span>
                    </>
                  )}
                </>
              )}
            </nav>
            <button
              ref={closeButton}
              type="button"
              onClick={onClose}
              aria-label="Close"
              className="-mt-1 -mr-2 rounded-full p-2 text-stone-600 hover:bg-stone-100 hover:text-navy-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-crimson-600 dark:text-stone-300 dark:hover:bg-stone-100/10 dark:hover:text-white dark:focus-visible:outline-crimson-300"
            >
              <CloseIcon />
            </button>
          </div>
          {section && (
            <h2 className="mt-2 text-xl font-semibold tracking-tight text-navy-950 dark:text-white">{section.heading}</h2>
          )}
          {section && foundParts.length > 0 && (
            <p className="mt-2 inline-flex items-center gap-1.5 rounded-full bg-crimson-50 px-2.5 py-0.5 text-xs font-medium text-crimson-800 dark:bg-crimson-950 dark:text-crimson-200">
              <span className="h-1.5 w-1.5 rounded-full bg-crimson-600 dark:bg-crimson-300" />
              The answer cites {citedName(section, foundParts)}
            </p>
          )}
        </header>

        <div ref={textArea} className="relative flex-1 overflow-y-auto overscroll-contain px-5 py-6 sm:px-7">
          {state?.loading && (
            <div className="space-y-3" aria-label="Loading the law text">
              {[92, 100, 85, 96, 70].map((width, i) => (
                <div key={i} className="h-4 animate-pulse rounded bg-stone-200 dark:bg-navy-800" style={{ width: width + "%" }} />
              ))}
            </div>
          )}
          {state?.error && <p className="text-sm text-crimson-700 dark:text-crimson-300">{state.error}</p>}
          {paragraphs.length > 0 && (
            <div className="space-y-3 font-serif text-[16.5px] leading-[1.7] text-navy-900 dark:text-stone-200">
              {groupParagraphs(paragraphs.length, isCited).map((group) => {
                const items = group.indexes.map((i) => (
                  <p key={i} ref={i === firstCitedIndex ? firstCited : undefined} className={INDENT[paragraphs[i].kind]}>
                    {paragraphs[i].text}
                  </p>
                ));
                if (!group.cited) {
                  return items;
                }
                return (
                  <div
                    key={"cited-" + group.indexes[0]}
                    className="cited-paragraph -mx-3 space-y-3 rounded-md border-l-[3px] border-crimson-600 bg-crimson-50 px-3 py-2 dark:border-crimson-400 dark:bg-crimson-950/60"
                  >
                    {items}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {section && (
          <footer className="border-t border-stone-200 px-5 py-3 text-xs text-stone-600 sm:px-7 dark:border-navy-700 dark:text-stone-300">
            {SOURCE_NOTE[section.act]}
          </footer>
        )}
      </aside>
    </>
  );
}
