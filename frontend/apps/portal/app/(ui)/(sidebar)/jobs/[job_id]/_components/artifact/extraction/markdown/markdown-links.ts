export interface MarkdownFile {
  filename: string;
  fragment: string;
  storageUri?: string;
}

/** MD 상대 링크를 run 폴더 기준으로 해석한다. 문법 파싱은 react-markdown이 담당한다. */
export function resolveMarkdownFile(href: string): MarkdownFile | null {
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

/** 원본 MD의 상대 참조는 입력 파일의 디렉터리 기준. 추출 run 폴더와 혼동하지 않는다. */
export function resolveSourceMarkdownFile(href: string, sourceUri: string) {
  if (!href || href.startsWith("#")) return null;
  const absolute = href.match(/^s3:\/\/([^/]+)\/(.+)$/);
  if (absolute) {
    const file = resolveMarkdownFile(`/${absolute[2]}`);
    return file ? { ...file, storageUri: `s3://${absolute[1]}/${file.filename}` } : null;
  }
  if (/^(?:[a-z][a-z\d+.-]*:|\/\/)/i.test(href)) return null;
  const source = sourceUri.match(/^s3:\/\/([^/]+)\/(.+)$/);
  if (!source) throw new Error("원본 파일의 경로를 확인할 수 없습니다.");
  const directory = source[2].split("/").slice(0, -1).map(encodeURIComponent).join("/");
  const path = href.startsWith("/") || !directory ? href : `${directory}/${href}`;
  const file = resolveMarkdownFile(path);
  return file ? { ...file, storageUri: `s3://${source[1]}/${file.filename}` } : null;
}
