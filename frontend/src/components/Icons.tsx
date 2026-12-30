// A few line icons drawn inline, so no icon library is needed
interface IconProps {
  className?: string;
}

function Svg({ className, children }: IconProps & { children: React.ReactNode }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round"
      strokeLinejoin="round" aria-hidden="true" className={className ?? "h-5 w-5"}>
      {children}
    </svg>
  );
}

export function ArrowUpIcon(props: IconProps) {
  return <Svg {...props}><path d="M12 19V5M5 12l7-7 7 7" /></Svg>;
}
export function CloseIcon(props: IconProps) {
  return <Svg {...props}><path d="M6 6l12 12M18 6L6 18" /></Svg>;
}
export function PlusIcon(props: IconProps) {
  return <Svg {...props}><path d="M12 5v14M5 12h14" /></Svg>;
}
export function SunIcon(props: IconProps) {
  return <Svg {...props}><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></Svg>;
}
export function MoonIcon(props: IconProps) {
  return <Svg {...props}><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" /></Svg>;
}
export function BookIcon(props: IconProps) {
  return <Svg {...props}><path d="M4 19.5V5a2 2 0 0 1 2-2h14v16H6.5A2.5 2.5 0 0 0 4 21.5zM20 19v3H6.5" /></Svg>;
}
export function ChevronRightIcon(props: IconProps) {
  return <Svg {...props}><path d="M9 6l6 6-6 6" /></Svg>;
}
export function CompassIcon(props: IconProps) {
  return <Svg {...props}><circle cx="12" cy="12" r="9" /><path d="M15.5 8.5l-2 5-5 2 2-5z" /></Svg>;
}
export function AlertIcon(props: IconProps) {
  return <Svg {...props}><path d="M12 9v4M12 17h.01M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z" /></Svg>;
}
// A ring with one solid quarter; the caller makes it spin. Thicker lines than the other
// icons so it stays clear at small size.
export function SpinnerIcon(props: IconProps) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={3} strokeLinecap="round"
      aria-hidden="true" className={props.className ?? "h-5 w-5"}>
      <circle cx="12" cy="12" r="8" opacity="0.25" />
      <path d="M20 12a8 8 0 0 0-8-8" />
    </svg>
  );
}
