import type { ActFilter, ActFilterId } from "../api.ts";

interface Props {
  filters: ActFilter[];
  selected: ActFilterId;
  onSelect: (id: ActFilterId) => void;
  disabled: boolean;
}

// Labour Act / Constitution / Both laws, as one row of buttons
export default function ActPicker({ filters, selected, onSelect, disabled }: Props) {
  return (
    <div role="radiogroup" aria-label="Which law to search" className="inline-flex rounded-lg border border-stone-300 bg-white p-1">
      {filters.map((filter) => {
        const isSelected = filter.id === selected;
        let style = "text-stone-700 hover:bg-stone-100";
        if (isSelected) {
          style = "bg-red-800 text-white";
        }
        return (
          <button
            key={filter.id}
            type="button"
            role="radio"
            aria-checked={isSelected}
            disabled={disabled}
            onClick={() => onSelect(filter.id)}
            className={"rounded-md px-4 py-1.5 text-sm font-medium transition disabled:opacity-60 " + style}
          >
            {filter.label}
          </button>
        );
      })}
    </div>
  );
}
