/** Colour of a badge or a banner, from the common tokens. */
export type Tone = "neutral" | "primary" | "success" | "warning" | "danger" | "info";

export const toneClasses: Record<Tone, string> = {
  neutral: "bg-ui-surface-muted text-ui-text-label border-ui-border",
  primary: "bg-ui-primary/10 text-ui-primary border-ui-primary/20",
  success: "bg-ui-success/10 text-ui-success border-ui-success/30",
  warning: "bg-ui-warning/15 text-ui-text border-ui-warning/40",
  danger: "bg-ui-danger/10 text-ui-danger border-ui-danger/30",
  info: "bg-ui-accent/10 text-ui-accent border-ui-accent/30",
};
