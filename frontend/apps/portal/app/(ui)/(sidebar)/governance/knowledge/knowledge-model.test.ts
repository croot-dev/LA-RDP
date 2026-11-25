import { describe, expect, it } from "vitest";
import { MAX_KNOWLEDGE_FILE_BYTES, validateKnowledgeFiles } from "./knowledge-model";

describe("knowledge file policy", () => {
  it("accepts small markdown and the maximum supported size", () => {
    expect(
      validateKnowledgeFiles([
        { name: "small.MD", size: 1 },
        { name: "large.docx", size: MAX_KNOWLEDGE_FILE_BYTES },
      ]),
    ).toBeNull();
  });
  it("rejects an entire mixed batch, empty files, oversized files and duplicate names", () => {
    for (const files of [
      [],
      [
        { name: "a.md", size: 1 },
        { name: "a.zip", size: 1 },
      ],
      [{ name: "a.txt", size: 0 }],
      [{ name: "a.pptx", size: MAX_KNOWLEDGE_FILE_BYTES + 1 }],
      [
        { name: "a.md", size: 1 },
        { name: "a.md", size: 2 },
      ],
    ]) {
      expect(validateKnowledgeFiles(files)).not.toBeNull();
    }
  });
});
