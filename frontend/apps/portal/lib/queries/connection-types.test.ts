import { QueryClient } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";

import { listConnectionTypes } from "@/lib/api/connections";

import { connectionTypesQueryOptions } from "./connection-types";

vi.mock("@/lib/api/connections", () => ({
  listConnectionTypes: vi.fn(async () => [
    { connection_type: "postgres", label: "DB (PostgreSQL)" },
    { connection_type: "ftp", label: "FTP" },
  ]),
}));

describe("connectionTypesQueryOptions", () => {
  it("shares one in-flight request between consumers", async () => {
    const queryClient = new QueryClient();

    const [tableTypes, sheetTypes] = await Promise.all([
      queryClient.fetchQuery(connectionTypesQueryOptions),
      queryClient.fetchQuery(connectionTypesQueryOptions),
    ]);

    expect(listConnectionTypes).toHaveBeenCalledTimes(1);
    expect(tableTypes).toEqual(sheetTypes);
  });
});
