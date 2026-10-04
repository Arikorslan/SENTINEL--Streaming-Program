// Lints the browser modules. Cross-file globals are declared at the top of each module.
import globals from "globals";

export default [
  {
    files: ["server/web/js/**/*.js"],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: "script",
      globals: globals.browser,
    },
    rules: {
      "no-undef": "error",
      "no-unused-vars": ["error", { vars: "local", args: "after-used" }],
      "no-implicit-globals": "off",
      eqeqeq: "error",
      "prefer-const": "error",
      "no-var": "error",
    },
  },
];
