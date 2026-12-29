module.exports = {
  root: true,
  env: { browser: true, es2020: true },
  extends: ["eslint:recommended", "plugin:@typescript-eslint/recommended", "plugin:react-hooks/recommended"],
  ignorePatterns: ["dist", ".eslintrc.cjs"],
  parser: "@typescript-eslint/parser",
  plugins: ["react-refresh"],
  rules: {
    "react-refresh/only-export-components": ["warn", { allowConstantExport: true }],
  },
  overrides: [
    {
      // Common components (EM-010) are copied as is into the EB (EB-013): nothing from the app.
      files: ["src/components/common/**/*.{ts,tsx}"],
      rules: {
        "no-restricted-imports": [
          "error",
          {
            patterns: [
              {
                group: ["../*", "axios", "@tanstack/*", "react-router-dom", "react-router", "sonner"],
                message: "Les composants communs ne dépendent que de React (EM-010) : rien de l'app ni de l'API.",
              },
            ],
          },
        ],
      },
    },
  ],
};
