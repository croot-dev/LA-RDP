import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { getRunFileResponse } from "./api/artifacts";
import { downloadRunFile } from "./download";

vi.mock("./api/artifacts", () => ({ getRunFileResponse: vi.fn() }));

const anchor = { href: "", download: "", rel: "", click: vi.fn(), remove: vi.fn() };

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("document", {
    createElement: vi.fn(() => anchor),
    body: { append: vi.fn() },
  });
  vi.stubGlobal("URL", { createObjectURL: vi.fn(() => "blob:1"), revokeObjectURL: vi.fn() });
  vi.mocked(getRunFileResponse).mockResolvedValue(new Response("pdf"));
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

describe("downloadRunFile", () => {
  it("saves the run file under its last path segment", async () => {
    await downloadRunFile(7, "run-1", "docs/한글 매뉴얼.pdf");
    expect(getRunFileResponse).toHaveBeenCalledWith(7, "run-1", "docs/한글 매뉴얼.pdf", undefined);
    expect(anchor.download).toBe("한글 매뉴얼.pdf");
    expect(anchor.href).toBe("blob:1");
    expect(anchor.click).toHaveBeenCalledTimes(1);
    vi.runAllTimers();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:1");
  });

  it("uses the requested save name", async () => {
    await downloadRunFile(7, "run-1", "issue.md", { saveAs: "PROJ-1.md" });
    expect(anchor.download).toBe("PROJ-1.md");
  });

  it("does not save when the request fails", async () => {
    vi.mocked(getRunFileResponse).mockRejectedValue(new Error("a.pdf 파일이 없습니다."));
    await expect(downloadRunFile(7, "run-1", "a.pdf")).rejects.toThrow("a.pdf 파일이 없습니다.");
    expect(anchor.click).not.toHaveBeenCalled();
  });
});
