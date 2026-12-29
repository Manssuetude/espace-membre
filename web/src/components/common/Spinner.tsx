import { cx } from "./cx";

export interface SpinnerProps {
  /** Hidden from screen readers when the parent already says what is loading. */
  label?: string;
  className?: string;
}

/** Turning circle, in the current text colour. */
export function Spinner({ label, className }: SpinnerProps) {
  return (
    <span
      className={cx(
        "inline-block h-5 w-5 shrink-0 animate-spin rounded-full border-2 border-current border-t-transparent",
        className,
      )}
      role={label ? "status" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
    />
  );
}
