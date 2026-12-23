import type { Section } from "../api.ts";

interface Props {
  section: Section | null;
  loading: boolean;
  error: string | null;
  onClose: () => void;
}

// The exact law text of the section the user clicked, shown beside the answer
export default function SectionPanel({ section, loading, error, onClose }: Props) {
  if (!section && !loading && !error) {
    return (
      <aside className="rounded-xl border border-dashed border-stone-300 p-5 text-sm text-stone-500">
        Click a citation in the answer to read the exact text of the law here.
      </aside>
    );
  }
  return (
    <aside className="rounded-xl border border-stone-200 bg-white p-5 shadow-sm lg:max-h-[calc(100vh-4rem)] lg:overflow-y-auto">
      <div className="mb-3 flex items-start justify-between gap-3">
        <div>
          {section && <p className="text-xs font-medium uppercase tracking-wide text-stone-500">{section.act_name} · {section.chapter}</p>}
          {section && <h2 className="mt-1 text-lg font-semibold text-stone-900">{section.heading}</h2>}
        </div>
        <button type="button" onClick={onClose} aria-label="Close" className="rounded px-2 text-stone-500 hover:bg-stone-100 hover:text-stone-900">
          ×
        </button>
      </div>
      {loading && <p className="animate-pulse text-sm text-stone-500">Loading the text...</p>}
      {error && <p className="text-sm text-red-700">{error}</p>}
      {section && section.text && !loading && (
        <p className="whitespace-pre-line font-serif text-[15px] leading-relaxed text-stone-800">{section.text}</p>
      )}
    </aside>
  );
}
