import { useEffect, useRef, type KeyboardEvent, type ReactNode } from "react";
import { cx } from "./cx";

export interface TabItem {
  value: string;
  label: ReactNode;
  /** For example a count, shown after the label. */
  badge?: ReactNode;
  disabled?: boolean;
}

export interface TabsProps {
  /** Prefix of the tab and panel ids: TabPanel takes the same id. */
  id: string;
  tabs: TabItem[];
  value: string;
  onChange: (value: string) => void;
  /** Name of the tab list for screen readers. */
  label: string;
  className?: string;
}

const tabId = (id: string, value: string) => `${id}-tab-${value}`;
const panelId = (id: string, value: string) => `${id}-panel-${value}`;

/**
 * Tab bar that scrolls sideways on a phone instead of overflowing the screen; the selected
 * tab is kept in view. Arrow keys, Home and End move between tabs.
 */
export function Tabs({ id, tabs, value, onChange, label, className }: TabsProps) {
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const selected = listRef.current?.querySelector<HTMLElement>('[aria-selected="true"]');
    selected?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  }, [value]);

  const enabled = tabs.filter((tab) => !tab.disabled);

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const index = enabled.findIndex((tab) => tab.value === value);
    let next: TabItem | undefined;
    if (event.key === "ArrowRight") next = enabled[(index + 1) % enabled.length];
    else if (event.key === "ArrowLeft") next = enabled[(index - 1 + enabled.length) % enabled.length];
    else if (event.key === "Home") next = enabled[0];
    else if (event.key === "End") next = enabled[enabled.length - 1];
    if (!next) return;
    event.preventDefault();
    onChange(next.value);
    document.getElementById(tabId(id, next.value))?.focus();
  };

  return (
    <div
      ref={listRef}
      role="tablist"
      aria-label={label}
      onKeyDown={onKeyDown}
      className={cx(
        "flex max-w-full snap-x gap-1 overflow-x-auto overscroll-x-contain border-b border-ui-border font-ui",
        className,
      )}
    >
      {tabs.map((tab) => {
        const selected = tab.value === value;
        return (
          <button
            key={tab.value}
            id={tabId(id, tab.value)}
            type="button"
            role="tab"
            aria-selected={selected}
            aria-controls={panelId(id, tab.value)}
            tabIndex={selected ? 0 : -1}
            disabled={tab.disabled}
            onClick={() => onChange(tab.value)}
            className={cx(
              "inline-flex min-h-target shrink-0 snap-start items-center gap-2 whitespace-nowrap border-b-2 px-4 text-sm font-semibold",
              "focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ui-primary/40",
              "disabled:cursor-not-allowed disabled:opacity-50",
              selected
                ? "border-ui-primary text-ui-primary"
                : "border-transparent text-ui-text-muted hover:text-ui-text",
            )}
          >
            {tab.label}
            {tab.badge}
          </button>
        );
      })}
    </div>
  );
}

export interface TabPanelProps {
  id: string;
  value: string;
  children: ReactNode;
  className?: string;
}

export function TabPanel({ id, value, children, className }: TabPanelProps) {
  return (
    <div
      role="tabpanel"
      id={panelId(id, value)}
      aria-labelledby={tabId(id, value)}
      tabIndex={0}
      className={cx("focus:outline-none", className)}
    >
      {children}
    </div>
  );
}
