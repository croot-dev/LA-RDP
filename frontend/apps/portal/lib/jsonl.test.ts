import { describe, expect, it } from "vitest";

import { parseJsonLines, readJsonLines } from "./jsonl";

function chunkedResponse(text: string, chunkSize = 1) {
  const bytes = new TextEncoder().encode(text);
  let position = 0;
  return new Response(
    new ReadableStream<Uint8Array>({
      pull(controller) {
        if (position >= bytes.length) {
          controller.close();
          return;
        }
        controller.enqueue(bytes.slice(position, position + chunkSize));
        position += chunkSize;
      },
    }),
  );
}

describe("streaming JSONL", () => {
  it("enforces preview byte limits even when Content-Length is absent and cancels the stream", async () => {
    let cancelled = false;
    const response = new Response(
      new ReadableStream<Uint8Array>({
        start(stream) {
          stream.enqueue(new TextEncoder().encode('{"text":"한글"}'));
        },
        cancel() {
          cancelled = true;
        },
      }),
    );
    await expect(readJsonLines(response, undefined, 8)).rejects.toThrow("크기 제한");
    expect(cancelled).toBe(true);
  });

  it("rejects an oversized Content-Length before reading the file", async () => {
    const response = new Response("{}", { headers: { "content-length": "100" } });
    await expect(readJsonLines(response, undefined, 8)).rejects.toThrow("크기 제한");
    expect(response.bodyUsed).toBe(true);
  });

  it("handles UTF-8 split across chunks, BOM, CRLF, blank lines and the final unterminated line", async () => {
    const text = '\uFEFF{"text":"한글 😀"}\r\n\r\ninvalid\r\n{"text":"last"}';
    const result = await readJsonLines(chunkedResponse(text));
    expect(result).toEqual(parseJsonLines(text));
    expect(result.entries).toEqual([
      { line: 1, value: { text: "한글 😀" } },
      { line: 4, value: { text: "last" } },
    ]);
    expect(result.errors[0].line).toBe(3);
  });

  it("limits stored errors without hiding the total", async () => {
    const result = await readJsonLines(chunkedResponse("invalid\n".repeat(150), 4096));
    expect(result.entries).toHaveLength(0);
    expect(result.errors).toHaveLength(100);
    expect(result.errorCount).toBe(150);
  });

  it("rejects invalid UTF-8 rather than silently changing content", async () => {
    await expect(readJsonLines(new Response(new Uint8Array([0xff])))).rejects.toThrow();
  });

  it("cancels the reader when aborted during a read", async () => {
    const controller = new AbortController();
    let cancelled = false;
    const text = new TextEncoder().encode('{"id":1}\n'.repeat(300));
    const response = new Response(
      new ReadableStream<Uint8Array>({
        start(stream) {
          stream.enqueue(text);
        },
        cancel() {
          cancelled = true;
        },
      }),
    );
    const result = readJsonLines(response, controller.signal);
    controller.abort();
    await expect(result).rejects.toMatchObject({ name: "AbortError" });
    expect(cancelled).toBe(true);
  });

  it("can abort while waiting for a stream that has not produced any bytes", async () => {
    const controller = new AbortController();
    let cancelled = false;
    const response = new Response(
      new ReadableStream<Uint8Array>({
        cancel() {
          cancelled = true;
        },
      }),
    );
    const result = readJsonLines(response, controller.signal);
    controller.abort();
    await expect(result).rejects.toMatchObject({ name: "AbortError" });
    expect(cancelled).toBe(true);
  });
});
