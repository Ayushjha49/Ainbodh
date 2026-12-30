// Run with: npm test   (Node's own test runner, no extra packages)
import { test } from "node:test";
import assert from "node:assert/strict";
import { shouldTypeToFocus, sendAction } from "./searchBox.ts";
import type { FocusInfo, KeyInfo } from "./searchBox.ts";

function key(name: string, extra: Partial<KeyInfo> = {}): KeyInfo {
  return { key: name, metaKey: false, ctrlKey: false, altKey: false, ...extra };
}

// Focus on the page itself, nothing open
const PAGE: FocusInfo = { tagName: "BODY", isContentEditable: false, insideDialogOrPanel: false, modalOpen: false };

// ---------- Type-to-focus ----------

test("a letter, a digit and a question mark on the page go to the box", () => {
  assert.equal(shouldTypeToFocus(key("a"), PAGE), true);
  assert.equal(shouldTypeToFocus(key("7"), PAGE), true);
  assert.equal(shouldTypeToFocus(key("?"), PAGE), true);
});

test("a capital letter (Shift held) goes to the box", () => {
  assert.equal(shouldTypeToFocus(key("W", {}), PAGE), true);
});

test("a Devanagari letter goes to the box", () => {
  assert.equal(shouldTypeToFocus(key("क"), PAGE), true);
});

test("a key pressed while a button has focus still goes to the box", () => {
  assert.equal(shouldTypeToFocus(key("h"), { ...PAGE, tagName: "BUTTON" }), true);
});

test("keys with Cmd, Ctrl or Alt are left alone", () => {
  assert.equal(shouldTypeToFocus(key("c", { metaKey: true }), PAGE), false);
  assert.equal(shouldTypeToFocus(key("f", { ctrlKey: true }), PAGE), false);
  assert.equal(shouldTypeToFocus(key("a", { altKey: true }), PAGE), false);
});

test("Tab, Enter, Space, Escape and the arrows are left alone", () => {
  for (const name of ["Tab", "Enter", " ", "Escape", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"]) {
    assert.equal(shouldTypeToFocus(key(name), PAGE), false, name);
  }
});

test("keys that do not type a character are left alone", () => {
  for (const name of ["Shift", "Backspace", "Delete", "F5", "PageDown", "Home", "Dead", "Unidentified"]) {
    assert.equal(shouldTypeToFocus(key(name), PAGE), false, name);
  }
});

test("typing in a text field, a select or an editable area is left alone", () => {
  for (const tag of ["INPUT", "TEXTAREA", "SELECT", "input"]) {
    assert.equal(shouldTypeToFocus(key("a"), { ...PAGE, tagName: tag }), false, tag);
  }
  assert.equal(shouldTypeToFocus(key("a"), { ...PAGE, tagName: "DIV", isContentEditable: true }), false);
});

test("focus inside a dialog or the law panel is left alone", () => {
  assert.equal(shouldTypeToFocus(key("a"), { ...PAGE, tagName: "BUTTON", insideDialogOrPanel: true }), false);
});

test("nothing happens while a modal dialog is open, even if focus is on the page", () => {
  assert.equal(shouldTypeToFocus(key("a"), { ...PAGE, modalOpen: true }), false);
});

test("a key another handler already used, or input-method typing, is left alone", () => {
  assert.equal(shouldTypeToFocus(key("a", { defaultPrevented: true }), PAGE), false);
  assert.equal(shouldTypeToFocus(key("a", { isComposing: true }), PAGE), false);
});

// ---------- Send button ----------

test("a question is sent", () => {
  assert.equal(sendAction("How much overtime pay?", 500, false), "ask");
});

test("an empty or blank box sends nothing and focuses the box", () => {
  assert.equal(sendAction("", 500, false), "focus");
  assert.equal(sendAction("   \n ", 500, false), "focus");
});

test("a question over the limit is not sent", () => {
  assert.equal(sendAction("x".repeat(501), 500, false), "focus");
  assert.equal(sendAction("x".repeat(500), 500, false), "ask");
});

test("nothing happens while an answer is being written", () => {
  assert.equal(sendAction("Another question", 500, true), "nothing");
  assert.equal(sendAction("", 500, true), "nothing");
});
