import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  createConnection,
  deleteConnection,
  listConnections,
  testConnection,
  testSavedConnection,
  updateConnection,
} from "./connections";

const fetchMock = vi.fn();
beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  vi.stubEnv("NEXT_PUBLIC_API_HOST", "localhost");
  vi.stubEnv("NEXT_PUBLIC_API_PORT", "8000");
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

function respond(body: unknown, status = 200) {
  fetchMock.mockResolvedValueOnce(
    new Response(JSON.stringify(body), {
      status,
      headers: { "content-type": "application/json" },
    }),
  );
}

describe("Connection update and deletion", () => {
  it("sends a name-only patch without credentials or config", async () => {
    respond({ connection_id: 7, name: "새 이름" });
    await updateConnection(7, { name: "새 이름" });
    expect(fetchMock.mock.calls[0][1].method).toBe("PATCH");
    expect(await new Response(fetchMock.mock.calls[0][1].body as BodyInit).json()).toEqual({
      name: "새 이름",
    });
  });

  it("accepts deletion with an empty 204 response", async () => {
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(deleteConnection(7)).resolves.toBeUndefined();
    expect(fetchMock.mock.calls[0][1].method).toBe("DELETE");
    expect(new URL(fetchMock.mock.calls[0][0] as string).pathname).toBe(
      "/api/v1/data-connector/connections/7",
    );
  });

  it("surfaces deletion failures to the caller", async () => {
    respond({ detail: "connection in use" }, 409);
    await expect(deleteConnection(7)).rejects.toThrow("connection in use");
  });
});

describe("Connection direction contract", () => {
  it.each(["source", "destination"])("filters the list by %s", async (direction) => {
    respond({ items: [], page: 2, size: 25, total: 0, total_pages: 1 });
    await listConnections({ direction_type: direction, connection_type: "ftp", page: 2, size: 25 });
    const url = new URL(fetchMock.mock.calls[0][0] as string);
    expect(url.pathname).toBe("/api/v1/data-connector/connections");
    expect(url.searchParams.get("direction_type")).toBe(direction);
    expect(url.searchParams.get("connection_type")).toBe("ftp");
    expect(url.searchParams.get("page")).toBe("2");
  });

  it("omits the direction for an unfiltered list", async () => {
    respond({ items: [], page: 1, size: 10, total: 0, total_pages: 1 });
    await listConnections({ direction_type: "" });
    expect(new URL(fetchMock.mock.calls[0][0] as string).searchParams.has("direction_type")).toBe(
      false,
    );
  });

  it("sends the direction when creating and probing a Connection", async () => {
    const input = {
      name: "산출물 서버",
      connection_type: "ftp",
      direction_type: "destination",
      config: { host: "ftp.internal" },
      secret: "test-secret",
      description: "",
    };
    respond({ ...input, connection_id: 7 });
    await createConnection(input);
    expect(await new Response(fetchMock.mock.calls[0][1].body as BodyInit).json()).toEqual(input);
    respond({ connected: true, code: "ok" });
    const probe = {
      connection_type: input.connection_type,
      direction_type: input.direction_type,
      config: input.config,
      secret: input.secret,
    };
    await testConnection(probe);
    expect(await new Response(fetchMock.mock.calls[1][1].body as BodyInit).json()).toEqual(probe);
  });

  it("uses the saved Connection for a probe without resending credentials or direction", async () => {
    respond({ connected: true, code: "ok" });
    await testSavedConnection(7);
    expect(new URL(fetchMock.mock.calls[0][0] as string).pathname).toBe(
      "/api/v1/data-connector/connections/7/test",
    );
    expect(await new Response(fetchMock.mock.calls[0][1].body as BodyInit).json()).toEqual({
      path: null,
    });
  });

  it("surfaces a permission check failure during creation", async () => {
    respond({ detail: "write permission denied" }, 422);
    await expect(
      createConnection({
        name: "산출물",
        connection_type: "ftp",
        direction_type: "destination",
        description: "",
      }),
    ).rejects.toThrow("write permission denied");
  });
});
