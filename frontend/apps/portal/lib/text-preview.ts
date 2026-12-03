/** 원본 미리보기는 전체 파일을 보존하며, 큰 파일은 잘라서 보여주지 않는다. */
export const TEXT_PREVIEW_MAX_BYTES = 20 * 1024 * 1024;

export interface TextPreview {
  text: string;
  encoding: string;
}

/**
 * 원본 바이트의 텍스트 디코딩. BOM 이 있으면 BOM, 없으면 응답 charset → UTF-8 → EUC-KR 순서.
 *
 * @remarks
 * 응답 charset 은 우선 시도할 뿐 확정이 아님. 업로드 시 Content-Type 을 지정하지 않아 스토리지가
 * 확장자로 `text/csv; charset=utf-8` 을 붙이므로, Excel 이 저장한 CP949 CSV 도 UTF-8 로 선언되기 때문.
 * 브라우저의 `euc-kr` 디코더는 CP949 확장 문자까지 처리.
 */
export function decodeTextPreview(bytes: Uint8Array, contentType: string | null): TextPreview {
  const bom =
    bytes[0] === 0xff && bytes[1] === 0xfe
      ? "utf-16le"
      : bytes[0] === 0xfe && bytes[1] === 0xff
        ? "utf-16be"
        : bytes[0] === 0xef && bytes[1] === 0xbb && bytes[2] === 0xbf
          ? "utf-8"
          : null;
  const charset = contentType?.match(/charset\s*=\s*["']?([^\s;"']+)/i)?.[1];
  const encodings = bom
    ? [bom]
    : [...new Set([charset, "utf-8", "euc-kr"].filter((name): name is string => !!name))];
  for (const encoding of encodings) {
    try {
      const decoder = new TextDecoder(encoding, { fatal: true });
      const text = decoder.decode(bytes);
      // 바이너리 파일을 텍스트 확장자로 잘못 지정한 경우.
      if (text.includes("\0")) break;
      return { text, encoding: decoder.encoding };
    } catch {
      // 다음 지원 인코딩으로 시도한다.
    }
  }
  throw new Error("텍스트 인코딩을 확인할 수 없습니다. UTF-8로 저장한 원본을 사용해 주세요.");
}

/** Content-Length가 없거나 압축된 응답도 읽은 바이트 수로 제한한다. */
export async function readTextPreview(
  response: Response,
  signal?: AbortSignal,
): Promise<TextPreview> {
  signal?.throwIfAborted();
  const tooLarge = () =>
    new Error(
      `원본이 ${TEXT_PREVIEW_MAX_BYTES / 1024 / 1024} MiB를 초과하여 텍스트 미리보기를 표시할 수 없습니다.`,
    );
  if (Number(response.headers.get("content-length")) > TEXT_PREVIEW_MAX_BYTES) {
    await response.body?.cancel();
    throw tooLarge();
  }
  if (!response.body) return { text: "", encoding: "utf-8" };
  const reader = response.body.getReader();
  const chunks: Uint8Array[] = [];
  let size = 0;
  let finished = false;
  const cancel = () => {
    void reader.cancel().catch(() => undefined);
  };
  signal?.addEventListener("abort", cancel, { once: true });
  try {
    while (true) {
      signal?.throwIfAborted();
      const { done, value } = await reader.read();
      signal?.throwIfAborted();
      if (done) {
        finished = true;
        break;
      }
      size += value.byteLength;
      if (size > TEXT_PREVIEW_MAX_BYTES) throw tooLarge();
      chunks.push(value);
    }
    const bytes = new Uint8Array(size);
    let offset = 0;
    for (const chunk of chunks) {
      bytes.set(chunk, offset);
      offset += chunk.byteLength;
    }
    return decodeTextPreview(bytes, response.headers.get("content-type"));
  } finally {
    signal?.removeEventListener("abort", cancel);
    if (!finished) await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}
