// Small rules for the search box, kept apart from React so the page tests can check them.

// ---------- Type-to-focus ----------
// A printable key pressed while focus is not in a text field moves focus to the question box,
// and the character is typed there.

export interface KeyInfo {
  key: string;
  metaKey: boolean;
  ctrlKey: boolean;
  altKey: boolean;
  isComposing?: boolean; // typing with an input method (for example Devanagari) is in progress
  defaultPrevented?: boolean; // another handler already used this key
}

export interface FocusInfo {
  tagName: string; // of the focused element, for example "BODY", "BUTTON", "INPUT"
  isContentEditable: boolean;
  insideDialogOrPanel: boolean; // focus is in a dialog or in the law panel
  modalOpen: boolean; // a modal dialog is open (the box is behind it)
}

// Keys that keep their usual job even though some of them are one character long
const IGNORED_KEYS = ["Tab", "Enter", " ", "Spacebar", "Escape", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"];

const TEXT_FIELD_TAGS = ["INPUT", "TEXTAREA", "SELECT"];

export function shouldTypeToFocus(key: KeyInfo, focus: FocusInfo): boolean {
  if (key.defaultPrevented || key.isComposing) {
    return false;
  }
  if (key.metaKey || key.ctrlKey || key.altKey) {
    return false;
  }
  if (IGNORED_KEYS.includes(key.key)) {
    return false;
  }
  // Printable keys have a one-character name ("a", "?", "ऐ"); others have a word ("Shift", "F5", "Dead").
  // Array.from counts characters, not UTF-16 units, so an emoji also counts as one.
  if (Array.from(key.key).length !== 1) {
    return false;
  }
  if (TEXT_FIELD_TAGS.includes(focus.tagName.toUpperCase()) || focus.isContentEditable) {
    return false;
  }
  if (focus.insideDialogOrPanel || focus.modalOpen) {
    return false;
  }
  return true;
}

// Reads the facts above from the page
export function describeFocus(doc: Document): FocusInfo {
  const active = doc.activeElement as HTMLElement | null;
  let insideDialogOrPanel = false;
  if (active && active.closest) {
    insideDialogOrPanel = active.closest('[role="dialog"], [role="alertdialog"], dialog, [data-law-panel]') !== null;
  }
  const modalOpen = doc.querySelector('[aria-modal="true"], dialog[open]') !== null;
  return {
    tagName: active ? active.tagName : "BODY",
    isContentEditable: active ? active.isContentEditable === true : false,
    insideDialogOrPanel: insideDialogOrPanel,
    modalOpen: modalOpen,
  };
}

// ---------- Send button ----------
// The button always looks ready. What a press does depends on the box:
//   "ask"     there is a question that can be sent
//   "focus"   empty or too long: send nothing, put the cursor in the box instead
//   "nothing" an answer is still being written

export type SendAction = "ask" | "focus" | "nothing";

export function sendAction(question: string, maxChars: number, busy: boolean): SendAction {
  if (busy) {
    return "nothing";
  }
  if (question.trim() === "" || question.length > maxChars) {
    return "focus";
  }
  return "ask";
}
