// Tailwind names of the common component tokens (EM-010), read from tokens.css.
// Spread into theme.extend of tailwind.config.js. Copied as is into the EB (EB-013).
const channel = (name) => `rgb(var(--ui-${name}) / <alpha-value>)`;

export const uiTokens = {
  colors: {
    ui: {
      primary: channel("primary"),
      "primary-hover": channel("primary-hover"),
      "on-primary": channel("on-primary"),
      secondary: channel("secondary"),
      accent: channel("accent"),
      success: channel("success"),
      warning: channel("warning"),
      danger: channel("danger"),
      surface: channel("surface"),
      "surface-muted": channel("surface-muted"),
      border: channel("border"),
      "border-strong": channel("border-strong"),
      text: channel("text"),
      "text-label": channel("text-label"),
      "text-muted": channel("text-muted"),
      overlay: channel("overlay"),
    },
  },
  borderRadius: {
    ui: "var(--ui-radius)",
    "ui-sm": "var(--ui-radius-sm)",
  },
  fontFamily: {
    ui: "var(--ui-font)",
  },
  minHeight: {
    target: "var(--ui-target)",
  },
  minWidth: {
    target: "var(--ui-target)",
  },
  spacing: {
    "safe-top": "env(safe-area-inset-top)",
    "safe-bottom": "env(safe-area-inset-bottom)",
    "safe-left": "env(safe-area-inset-left)",
    "safe-right": "env(safe-area-inset-right)",
  },
};
