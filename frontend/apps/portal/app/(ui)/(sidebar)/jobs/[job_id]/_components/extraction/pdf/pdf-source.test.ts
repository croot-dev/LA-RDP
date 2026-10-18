import { describe, expect, it } from "vitest";
import { pdfSourceOf } from "./pdf-source";

describe("bbox PDF source", () => {
  it("shows the original PDF for PDF input", () => {
    expect(pdfSourceOf("pdf")).toBe("original");
    expect(pdfSourceOf("PDF")).toBe("original");
  });

  it.each(["doc", "docx", "ppt", "pptx", "hwp", "hwpx"])(
    "shows converted.pdf for %s input",
    (format) => expect(pdfSourceOf(format)).toBe("converted"),
  );

  it("does not assume other formats have a matching PDF", () => {
    expect(pdfSourceOf("xlsx")).toBeNull();
    expect(pdfSourceOf(null)).toBeNull();
  });
});
