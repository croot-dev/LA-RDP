import tsPlugin from "@typescript-eslint/eslint-plugin";
import tsParser from "@typescript-eslint/parser";
import eslintConfigPrettier from "eslint-config-prettier";
import checkFile from "eslint-plugin-check-file";

export default [
  eslintConfigPrettier,
  {
    rules: {
      "no-restricted-syntax": [
        "error",
        {
          selector: "Literal[value=/^https?:\\/\\//]",
          message:
            "URL 을 화면에 하드코딩하지 않는다 — 주소는 lib/api/client.ts 한 곳에서 정해진다.",
        },
        {
          selector: "CallExpression[callee.name='fetch']",
          message:
            "네트워크 호출은 lib/api/client.ts 의 client 를 거친다 — 에러 형식과 캐시 정책이 화면마다 갈리지 않게.",
        },
        {
          selector:
            "MemberExpression[object.name='process'][property.name='env']",
          message:
            "환경변수는 lib/api/client.ts 에서만 읽는다 — 설정이 화면으로 새면 어디서 무엇을 읽는지 추적할 수 없다.",
        },
      ],
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: [
                "drizzle-orm*",
                "postgres",
                "graphql-request",
                "**/server/*",
                "@/server/*",
              ],
              message:
                "데이터는 lib/api/client.ts 의 client 로만 들어온다 — 화면은 DB 를 모른다.",
            },
          ],
        },
      ],
      "import/order": [
        "error",
        {
          groups: [
            "builtin",
            "external",
            "internal",
            "parent",
            "sibling",
            "index",
          ],
          pathGroups: [{ pattern: "@/**", group: "internal" }],
          alphabetize: { order: "asc", caseInsensitive: true },
        },
      ],
    },
  },
  {
    files: ["**/*.ts", "**/*.tsx"],
    plugins: { "@typescript-eslint": tsPlugin },
    languageOptions: {
      parser: tsParser,
      parserOptions: { projectService: true },
    },
    rules: {
      "@typescript-eslint/consistent-type-imports": "error",
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/no-floating-promises": "error",
      "@typescript-eslint/no-misused-promises": "error",
    },
  },
  {
    files: ["**/*.{ts,tsx}"],
    plugins: { "check-file": checkFile },
    rules: {
      "check-file/filename-naming-convention": [
        "error",
        { "**/*.{ts,tsx}": "KEBAB_CASE" },
        { ignoreMiddleExtensions: true },
      ],
    },
  },
  {
    files: ["lib/api/client.ts", "next.config.mjs"],
    rules: { "no-restricted-syntax": "off" },
  },
];
