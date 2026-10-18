const CONVERTED_FORMATS = new Set(["doc", "docx", "ppt", "pptx", "hwp", "hwpx"]);

/** 입력 형식에 따라 bbox와 같은 좌표계의 PDF를 선택한다. */
export function pdfSourceOf(fileType: string | null): "original" | "converted" | null {
  const format = fileType?.toLowerCase();
  if (format === "pdf") return "original";
  return format && CONVERTED_FORMATS.has(format) ? "converted" : null;
}
