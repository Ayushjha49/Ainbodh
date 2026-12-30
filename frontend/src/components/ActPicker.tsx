import type { ActFilter, ActFilterId } from "../api.ts";

interface Props {
  filters: ActFilter[];
  selected: ActFilterId;
  onSelect: (id: ActFilterId) => void;
  disabled?: boolean;
}

// Labour Act / Constitution / Both laws, as a row of small pills
export default function ActPicker({ filters, selected, onSelect, disabled }: Props) {
  return (
    <div role="radiogroup" aria-label="Which law to search" className="inline-flex flex-wrap gap-1">
      {filters.map((filter) => {
        const isSelected = filter.id === selected;
        return (
          <button
            key={filter.id}
            type="button"
            role="radio"
            aria-checked={isSelected}
            disabled={disabled}
            onClick={() => onSelect(filter.id)}
            className={
              "rounded-full px-3 py-1 text-[13px] font-medium transition-colors disabled:cursor-not-allowed " +
              (isSelected
                ? "bg-navy-900 text-white dark:bg-white dark:text-navy-950"
                : "text-stone-700 hover:bg-stone-200/70 dark:text-stone-200 dark:hover:bg-stone-100/10")
            }
          >
            {filter.label}
          </button>
        );
      })}
    </div>
  );
}
