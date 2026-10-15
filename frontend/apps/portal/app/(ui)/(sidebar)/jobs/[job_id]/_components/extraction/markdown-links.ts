/** MD 상대 링크를 run 폴더 기준으로 해석한다. 문법 파싱은 react-markdown이 담당한다. */
export function resolveMarkdownFile(href: string): { filename: string; fragment: string } | null {
  if (!href || href.startsWith("#") || /^(?:[a-z][a-z\d+.-]*:|\/\/)/i.test(href)) return null;
  const hashIndex = href.indexOf("#");
  const fragment = hashIndex < 0 ? "" : href.slice(hashIndex);
  const pathAndQuery = hashIndex < 0 ? href : href.slice(0, hashIndex);
  const path = pathAndQuery.split("?", 1)[0];
  const parts: string[] = [];
  for (const encodedPart of path.split("/")) {
    let part: string;
    try {
      part = decodeURIComponent(encodedPart);
    } catch {
      throw new Error("MD 링크의 경로 인코딩이 올바르지 않습니다.");
    }
    if (part === "" || part === ".") continue;
    if (part === "..") {
      if (!parts.length) throw new Error("MD 파일 링크의 경로가 올바르지 않습니다.");
      parts.pop();
    } else if (part.includes("/") || part.includes("\\")) {
      throw new Error("MD 파일 링크의 경로가 올바르지 않습니다.");
    } else {
      parts.push(part);
    }
  }
  if (!parts.length) throw new Error("MD 파일 링크의 경로가 올바르지 않습니다.");
  return { filename: parts.join("/"), fragment };
}
