import type { ReactNode } from "react";
import { Button } from "./Button";
import { cx } from "./cx";
import { Spinner } from "./Spinner";

export interface EmptyStateProps {
  title: ReactNode;
  description?: ReactNode;
  icon?: ReactNode;
  action?: ReactNode;
  className?: string;
}

/** Nothing to show yet: says why and, if useful, what to do. */
export function EmptyState({ title, description, icon, action, className }: EmptyStateProps) {
  return (
    <div className={cx("flex flex-col items-center px-4 py-10 text-center font-ui", className)}>
      {icon && (
        <div className="mb-3 text-3xl text-ui-text-muted" aria-hidden="true">
          {icon}
        </div>
      )}
      <p className="text-base font-semibold text-ui-text">{title}</p>
      {description && <p className="mt-1 max-w-sm text-sm text-ui-text-muted">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export interface LoadingStateProps {
  label?: string;
  /** "skeleton" draws grey lines in place of the content. */
  variant?: "spinner" | "skeleton";
  lines?: number;
  className?: string;
}

export function LoadingState({ label = "Chargement…", variant = "spinner", lines = 3, className }: LoadingStateProps) {
  if (variant === "skeleton") {
    return (
      <div role="status" aria-label={label} className={cx("space-y-3 py-4", className)}>
        {Array.from({ length: lines }, (_, index) => (
          <div
            key={index}
            className="h-4 animate-pulse rounded-ui-sm bg-ui-border"
            style={{ width: `${100 - ((index * 17) % 40)}%` }}
          />
        ))}
      </div>
    );
  }
  return (
    <div
      role="status"
      className={cx("flex items-center justify-center gap-3 py-10 font-ui text-sm text-ui-text-muted", className)}
    >
      <Spinner className="text-ui-primary" />
      <span>{label}</span>
    </div>
  );
}

export interface ErrorStateProps {
  title?: ReactNode;
  description?: ReactNode;
  /** Shows a « Réessayer » button. */
  onRetry?: () => void;
  retryLabel?: string;
  className?: string;
}

export function ErrorState({
  title = "Une erreur est survenue",
  description = "Les données n'ont pas pu être chargées.",
  onRetry,
  retryLabel = "Réessayer",
  className,
}: ErrorStateProps) {
  return (
    <div role="alert" className={cx("flex flex-col items-center px-4 py-10 text-center font-ui", className)}>
      <p className="text-base font-semibold text-ui-danger">{title}</p>
      {description && <p className="mt-1 max-w-sm text-sm text-ui-text-muted">{description}</p>}
      {onRetry && (
        <Button variant="secondary" className="mt-4" onClick={onRetry}>
          {retryLabel}
        </Button>
      )}
    </div>
  );
}
