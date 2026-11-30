import { describe, expect, it } from "vitest";
import { decodeTextPreview, readTextPreview, TEXT_PREVIEW_MAX_BYTES } from "./text-preview";

describe("original text decoding", () => {
  it("preserves Korean, whitespace and CRLF across download chunks", async () => {
    const text = "# 제목\r\n\t원문  내용\r\n";
    const bytes = new TextEncoder().encode(text);
    const response = new Response(
      new ReadableStream({
        start(controller) {
          for (const byte of bytes) controller.enqueue(new Uint8Array([byte]));
          controller.close();
        },
      }),
    );
    expect(await readTextPreview(response)).toEqual({ text, encoding: "utf-8" });
  });

  it("honors a UTF-16 BOM ahead of an incorrect HTTP charset", () => {
    const bytes = new Uint8Array([0xff, 0xfe, 0x00, 0xac, 0x0a, 0x00]);
    expect(decodeTextPreview(bytes, "text/plain; charset=utf-8")).toEqual({
      text: "가\n",
      encoding: "utf-16le",
    });
  });

  it("reads legacy Korean CSV without replacing characters", () => {
    const bytes = new Uint8Array([0xb0, 0xa1, 0x2c, 0xb3, 0xaa]);
    expect(decodeTextPreview(bytes, null)).toEqual({ text: "가,나", encoding: "euc-kr" });
    expect(decodeTextPreview(bytes, 'text/csv; charset="euc-kr"').text).toBe("가,나");
  });

  it("falls back to detection when the declared charset does not match", () => {
    const bytes = new Uint8Array([0xb0, 0xa1, 0x2c, 0xb3, 0xaa]);
    expect(decodeTextPreview(bytes, "text/csv; charset=utf-8")).toEqual({
      text: "가,나",
      encoding: "euc-kr",
    });
    expect(decodeTextPreview(new Uint8Array([65]), "text/plain; charset=unknown")).toEqual({
      text: "A",
      encoding: "utf-8",
    });
  });

  it("rejects binary data", () => {
    expect(() => decodeTextPreview(new Uint8Array([0, 1, 2]), null)).toThrow("인코딩");
    expect(() => decodeTextPreview(new Uint8Array([0, 1, 2]), "text/csv; charset=utf-8")).toThrow(
      "인코딩",
    );
  });

  it("rejects oversized responses even without Content-Length", async () => {
    let cancelled = false;
    const response = new Response(
      new ReadableStream({
        start(controller) {
          controller.enqueue(new Uint8Array(TEXT_PREVIEW_MAX_BYTES + 1));
        },
        cancel() {
          cancelled = true;
        },
      }),
    );
    await expect(readTextPreview(response)).rejects.toThrow("20 MiB");
    expect(cancelled).toBe(true);
  });

  it("cancels oversized declared downloads before reading them", async () => {
    let cancelled = false;
    const response = new Response(
      new ReadableStream({
        cancel() {
          cancelled = true;
        },
      }),
      {
        headers: { "content-length": String(TEXT_PREVIEW_MAX_BYTES + 1) },
      },
    );
    await expect(readTextPreview(response)).rejects.toThrow("20 MiB");
    expect(cancelled).toBe(true);
  });

  it("aborts pending reads and never returns a partial original", async () => {
    const controller = new AbortController();
    const result = readTextPreview(new Response(new ReadableStream()), controller.signal);
    controller.abort();
    await expect(result).rejects.toMatchObject({ name: "AbortError" });
  });
});
