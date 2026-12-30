// Types and calls for the FastAPI backend (src/api.py).

export type ActFilterId = "labour" | "constitution" | "all";

export interface ActFilter {
  id: ActFilterId;
  label: string;
  acts: string[];
  examples: string[];
}

export interface ActsInfo {
  acts: { id: string; name: string; full_name: string; year_bs: number; unit: string; heading: string }[];
  filters: ActFilter[];
  max_question_chars: number;
}

export interface Section {
  act: string;
  act_name: string;
  number: string;
  label: string; // "Labour Act, Section 31"
  title: string;
  heading: string; // "Section 31: Additional remuneration to be paid"
  chapter: string;
  text?: string;
  cited?: boolean;
  was_given?: boolean;
}

export interface AskResult {
  answer: string;
  refused: boolean;
  act_filter: ActFilterId;
  citations: Section[];
  invalid_citations: string[];
  sections_given: Section[];
  // On a clean refusal: the sections its "nearest" line names that exist, each with was_given (v2)
  refusal_pointers?: Section[];
  timing: { search_seconds: number; gemini_seconds: number; total_seconds: number };
  note: string;
}

// FastAPI puts its error message in "detail"
async function readError(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body.detail === "string") {
      return body.detail;
    }
  } catch {
    // not JSON: fall through
  }
  return "The server answered with an error (" + response.status + "). Please try again.";
}

export async function getActs(): Promise<ActsInfo> {
  const response = await fetch("/acts");
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  return response.json();
}

export async function getSection(act: string, number: string): Promise<Section> {
  const response = await fetch("/section/" + act + "/" + encodeURIComponent(number));
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  return response.json();
}

export async function ask(question: string, actFilter: ActFilterId): Promise<AskResult> {
  const response = await fetch("/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question: question, act_filter: actFilter }),
  });
  if (!response.ok) {
    throw new Error(await readError(response));
  }
  return response.json();
}
