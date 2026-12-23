interface Props {
  question: string;
  onChange: (text: string) => void;
  onSubmit: () => void;
  examples: string[];
  maxChars: number;
  loading: boolean;
}

export default function QuestionForm({ question, onChange, onSubmit, examples, maxChars, loading }: Props) {
  const tooLong = question.length > maxChars;
  const canAsk = question.trim() !== "" && !tooLong && !loading;

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (canAsk) {
          onSubmit();
        }
      }}
      className="space-y-3"
    >
      <label htmlFor="question" className="block text-sm font-medium text-stone-700">
        Your question, in plain English
      </label>
      <textarea
        id="question"
        rows={3}
        value={question}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          // Enter asks; Shift+Enter makes a new line
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            if (canAsk) {
              onSubmit();
            }
          }
        }}
        placeholder="e.g. How many days of maternity leave do I get?"
        className="w-full rounded-lg border border-stone-300 bg-white p-3 text-stone-900 shadow-sm focus:border-red-800 focus:outline-none focus:ring-1 focus:ring-red-800"
      />
      <div className="flex items-center justify-between gap-4">
        <span className={"text-xs " + (tooLong ? "font-medium text-red-700" : "text-stone-500")}>
          {question.length} / {maxChars} characters
        </span>
        <button
          type="submit"
          disabled={!canAsk}
          className="rounded-lg bg-red-800 px-5 py-2 text-sm font-semibold text-white shadow-sm hover:bg-red-900 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {loading ? "Asking..." : "Ask"}
        </button>
      </div>
      <div>
        <p className="mb-2 text-xs font-medium uppercase tracking-wide text-stone-500">Try an example</p>
        <div className="flex flex-wrap gap-2">
          {examples.map((example) => (
            <button
              key={example}
              type="button"
              disabled={loading}
              onClick={() => onChange(example)}
              className="rounded-full border border-stone-300 bg-white px-3 py-1 text-left text-xs text-stone-700 hover:border-red-800 hover:text-red-800 disabled:opacity-60"
            >
              {example}
            </button>
          ))}
        </div>
      </div>
    </form>
  );
}
