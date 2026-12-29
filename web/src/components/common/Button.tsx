import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import { cx } from "./cx";
import { Spinner } from "./Spinner";

export type ButtonVariant = "primary" | "secondary" | "danger" | "ghost";
export type ButtonSize = "md" | "sm";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  /** Both sizes keep a 44 px touch target; "sm" only has less padding. */
  size?: ButtonSize;
  /** Shows a spinner, disables the button and sets aria-busy. */
  loading?: boolean;
  leftIcon?: ReactNode;
  rightIcon?: ReactNode;
  fullWidth?: boolean;
}

const variantClasses: Record<ButtonVariant, string> = {
  primary: "bg-ui-primary text-ui-on-primary hover:bg-ui-primary-hover",
  secondary: "border border-ui-border-strong bg-ui-surface text-ui-text hover:bg-ui-surface-muted",
  danger: "bg-ui-danger text-ui-on-primary hover:bg-ui-danger/90",
  ghost: "bg-transparent text-ui-text hover:bg-ui-surface-muted",
};

const sizeClasses: Record<ButtonSize, string> = {
  md: "px-5 text-sm",
  sm: "px-3 text-sm",
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  {
    variant = "primary",
    size = "md",
    loading = false,
    leftIcon,
    rightIcon,
    fullWidth = false,
    disabled,
    type = "button",
    className,
    children,
    ...rest
  },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={cx(
        "inline-flex min-h-target min-w-target items-center justify-center gap-2 rounded-ui font-ui font-semibold",
        "transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-ui-primary/40 focus-visible:ring-offset-2",
        "disabled:cursor-not-allowed disabled:opacity-60",
        variantClasses[variant],
        sizeClasses[size],
        fullWidth && "w-full",
        className,
      )}
      {...rest}
    >
      {loading ? <Spinner className="h-4 w-4" /> : leftIcon}
      {children}
      {!loading && rightIcon}
    </button>
  );
});
