// The Ainbodh mark: "ऐन" (law, Act) in a crimson tile. Deliberately plain: no flag,
// emblem or seal, so the app never looks like an official government site.
export function LogoMark({ size = "md" }: { size?: "sm" | "md" | "lg" }) {
  const sizes = {
    sm: "h-7 w-7 text-[13px] rounded-md",
    md: "h-9 w-9 text-base rounded-lg",
    lg: "h-14 w-14 text-2xl rounded-2xl",
  };
  return (
    <span
      aria-hidden="true"
      className={"inline-flex shrink-0 items-center justify-center bg-crimson-700 font-deva font-bold leading-none text-white shadow-sm " + sizes[size]}
    >
      <span className="translate-y-[1px]">ऐन</span>
    </span>
  );
}

export function Wordmark({ size = "md" }: { size?: "sm" | "md" | "lg" }) {
  const text = { sm: "text-base", md: "text-lg", lg: "text-4xl sm:text-5xl" };
  return (
    <span className="inline-flex items-center gap-2.5">
      <LogoMark size={size} />
      <span className={"font-semibold tracking-tight text-navy-900 dark:text-white " + text[size]}>Ainbodh</span>
    </span>
  );
}
