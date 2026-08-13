import type { Config } from "tailwindcss";
export default {
  content: ["./**/*.{ts,tsx}", "../packages/*/src/**/*.{ts,tsx}"],
} satisfies Config;
