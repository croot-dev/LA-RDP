import { describe, expect, it } from "vitest";

import { toJobListQuery } from "./job-list";

describe("toJobListQuery", () => {
  it("sends every filter as a string", () => {
    expect(toJobListQuery({ q: "invoice", state: "running", page: 2, size: 25 })).toEqual({
      q: "invoice",
      state: "running",
      page: "2",
      size: "25",
    });
  });

  it("fills in the defaults of an empty filter", () => {
    expect(toJobListQuery({})).toEqual({ q: "", state: "", page: "1", size: "0" });
  });
});
