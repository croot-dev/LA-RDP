import tsPlugin from "@typescript-eslint/eslint-plugin";
import eslintConfigPrettier from "eslint-config-prettier";

export default [
  eslintConfigPrettier,
  {
    rules: {
      "no-restricted-syntax": [
        "error",
        {
          selector: "Literal[value=/^https?:\\/\\//]",
          message:
            "백엔드 주소를 여기 적지 않는다. door 주소는 lib/api.ts 한 곳에서만 읽는다 (ADR 0004, test_05).",
        },
      ],
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: ["drizzle-orm*", "postgres", "graphql-request", "**/server/*", "@/server/*"],
              message: "BFF 는 제거됐다. 데이터는 lib/api.ts 를 통해 API door 에서 온다 (ADR 0004).",
            },
          ],
        },
      ],
      "import/order": [
        "error",
        {
          groups: ["builtin", "external", "internal", "parent", "sibling", "index"],
          pathGroups: [{ pattern: "@/**", group: "internal" }],
          alphabetize: { order: "asc", caseInsensitive: true },
        },
      ],
    },
  },
  {
    files: ["**/*.ts", "**/*.tsx"],
    plugins: { "@typescript-eslint": tsPlugin },
    rules: {
      "@typescript-eslint/consistent-type-imports": "error",
    },
  },
  {
    files: ["lib/**/*.ts"],
    rules: { "no-restricted-syntax": "off" },
  },
];
