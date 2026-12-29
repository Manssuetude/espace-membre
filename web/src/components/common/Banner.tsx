import type { ReactNode } from "react";
import { cx } from "./cx";
import { toneClasses } from "./tones";

export type BannerTone = "info" | "success" | "warning" | "danger";

export interface BannerProps {
  tone?: BannerTone;
  title?: ReactNode;
  children?: ReactNode;
  icon?: ReactNode;
  /** A button or link, shown under the text on a phone and on the right on a computer. */
  action?: ReactNode;
  /** Shows a close button. */
  onDismiss?: () => void;
  dismissLabel?: string;
  className?: string;
}

/** Message across the page. Warnings and errors are announced at once (role="alert"). */
export function Banner({
  tone = "info",
  title,
  children,
  icon,
  action,
  onDismiss,
  dismissLabel = "Fermer",
  className,
}: BannerProps) {
  const urgent = tone === "warning" || tone === "danger";
  return (
    <div
      role={urgent ? "alert" : "status"}
      className={cx(
        "flex flex-col gap-3 rounded-ui border p-4 font-ui text-sm sm:flex-row sm:items-center",
        toneClasses[tone],
        className,
      )}
    >
      <div className="flex min-w-0 flex-1 gap-3">
        {icon && (
          <span className="mt-0.5 shrink-0" aria-hidden="true">
            {icon}
          </span>
        )}
        <div className="min-w-0 text-ui-text">
          {title && <p className="font-semibold">{title}</p>}
          {children && <div className={title ? "mt-1" : undefined}>{children}</div>}
        </div>
      </div>
      {(action || onDismiss) && (
        <div className="flex shrink-0 items-center gap-2">
          {action}
          {onDismiss && (
            <button
              type="button"
              onClick={onDismiss}
              aria-label={dismissLabel}
              className="inline-flex min-h-target min-w-target items-center justify-center rounded-ui-sm text-lg text-ui-text-muted hover:bg-ui-overlay/5 focus:outline-none focus-visible:ring-2 focus-visible:ring-ui-primary/40"
            >
              <span aria-hidden="true">×</span>
            </button>
          )}
        </div>
      )}
    </div>
  );
}
