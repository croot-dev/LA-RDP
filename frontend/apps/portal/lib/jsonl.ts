/** JSONL 원문을 도메인과 무관하게 줄 단위로 해석한다. */
export interface JsonLine {
  line: number;
  value: unknown;
}

export interface JsonLines {
  entries: JsonLine[];
  errors: { line: number; message: string }[];
  errorCount: number;
}

const MAX_ERRORS = 100;
const BATCH_SIZE = 256;

/** 타이머의 최소 지연에 의존하지 않고 다음 작업으로 실행을 넘긴다. */
function yieldToMainThread(): Promise<void> {
  return new Promise((resolve) => {
    if (typeof MessageChannel === "undefined") {
      setTimeout(resolve, 0);
      return;
    }
    const channel = new MessageChannel();
    channel.port1.onmessage = () => {
      channel.port1.close();
      channel.port2.close();
      resolve();
    };
    channel.port2.postMessage(null);
  });
}

function appendLine(result: JsonLines, text: string, line: number) {
  if (!text.trim()) return;
  try {
    result.entries.push({ line, value: JSON.parse(text) as unknown });
  } catch {
    result.errorCount += 1;
    if (result.errors.length < MAX_ERRORS) {
      result.errors.push({ line, message: "올바른 JSON이 아닙니다." });
    }
  }
}

/** 샘플·작은 문자열 입력용. 다운로드는 readJsonLines로 처리한다. */
export function parseJsonLines(text: string): JsonLines {
  const result: JsonLines = { entries: [], errors: [], errorCount: 0 };
  text
    .replace(/^\uFEFF/, "")
    .split(/\r?\n/)
    .forEach((line, index) => appendLine(result, line, index + 1));
  return result;
}

/** UTF-8 문자와 줄이 청크 경계에서 잘려도 완성된 줄만 전달한다. */
async function* readLines(response: Response, signal: AbortSignal | undefined, maxBytes: number) {
  signal?.throwIfAborted();
  const tooLarge = () => new Error("JSONL 파일이 미리보기 크기 제한을 초과했습니다.");
  if (Number(response.headers.get("content-length")) > maxBytes) {
    await response.body?.cancel();
    throw tooLarge();
  }
  if (!response.body) {
    const text = await response.text();
    if (new TextEncoder().encode(text).byteLength > maxBytes) throw tooLarge();
    yield* text.replace(/^\uFEFF/, "").split(/\r?\n/);
    return;
  }
  const reader = response.body.getReader();
  const cancel = () => {
    void reader.cancel(signal?.reason).catch(() => undefined);
  };
  signal?.addEventListener("abort", cancel, { once: true });
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let pending = "";
  let finished = false;
  let size = 0;
  try {
    while (true) {
      signal?.throwIfAborted();
      const { value, done } = await reader.read();
      signal?.throwIfAborted();
      size += value?.byteLength ?? 0;
      if (size > maxBytes) throw tooLarge();
      pending += done ? decoder.decode() : decoder.decode(value, { stream: true });
      let start = 0;
      let newline = pending.indexOf("\n", start);
      while (newline !== -1) {
        yield pending.slice(start, newline).replace(/\r$/, "");
        start = newline + 1;
        newline = pending.indexOf("\n", start);
      }
      pending = pending.slice(start);
      if (done) {
        finished = true;
        if (pending) yield pending;
        return;
      }
    }
  } finally {
    signal?.removeEventListener("abort", cancel);
    if (!finished) await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}

/** 전체 텍스트와 split 배열을 만들지 않고 파싱하며 배치 사이 UI에 실행 시간을 준다. */
export async function readJsonLines(
  response: Response,
  signal?: AbortSignal,
  maxBytes = Infinity,
): Promise<JsonLines> {
  const result: JsonLines = { entries: [], errors: [], errorCount: 0 };
  let line = 0;
  for await (const text of readLines(response, signal, maxBytes)) {
    signal?.throwIfAborted();
    appendLine(result, text, ++line);
    if (line % BATCH_SIZE === 0) await yieldToMainThread();
  }
  signal?.throwIfAborted();
  return result;
}
