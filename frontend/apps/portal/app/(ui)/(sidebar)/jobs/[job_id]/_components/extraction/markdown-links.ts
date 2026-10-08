import { EXTRACTION_PATH_PREFIX } from "@/lib/api/artifact-paths";

/** MD 상대 링크를 run 폴더 기준으로 해석한다. 문법 파싱은 react-markdown이 담당한다. */
export function resolveMarkdownFile(href: string): { filename: string; fragment: string } | null {
  if (!href || href.startsWith("#") || /^(?:[a-z][a-z\d+.-]*:|\/\/)/i.test(href)) return null;
  // URL은 경로 정규화에만 사용한다. 호스트로 요청하지 않는다.

  const resolved = new URL(
    href,
    `https://markdown-path.invalid/${EXTRACTION_PATH_PREFIX}extracted.md`,
  );
  let filename: string;
  try {
    filename = decodeURIComponent(resolved.pathname).replace(/^\//, "");
  } catch {
    throw new Error("MD 링크의 경로 인코딩이 올바르지 않습니다.");
  }
  if (
    !filename ||
    filename.includes("\\") ||
    filename.split("/").some((part) => !part || part === "." || part === "..")
  )
    throw new Error("MD 파일 링크의 경로가 올바르지 않습니다.");
  return { filename, fragment: resolved.hash };
}
