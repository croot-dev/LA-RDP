"use client";

import { useEffect, useState } from "react";

import { Badge, Empty, Panel } from "@ardp/ui";

import { loadConnections, registerConnection, testConnection } from "./load";
import type { Connection, ConnectionState } from "./schema";

const STATE_LABEL: Record<ConnectionState, string> = {
  ok: "정상",
  error: "연결 오류",
  unchecked: "미확인",
};

/**
 * 원천 등록과 목록.
 *
 * ── 등록이 «검사를 통과해야만» 저장되는 이유 ─────────────────────
 * door 는 허용 루트 밖이거나 없는 경로를 400 으로 거절한다. 화면이 그것을 삼키고
 * 「등록됨」으로 보여주면, 실패는 스캔에서야 나타나고 「연결은 됐는데 스캔이
 * 안 된다」로 읽힌다. 그래서 사유를 그대로 띄운다.
 */
export function ConnectionPanel({
  onPick,
  picked,
}: {
  onPick?: (connection: Connection) => void;
  picked?: string;
}) {
  const [rows, setRows] = useState<Connection[]>([]);
  const [loading, setLoading] = useState(true);
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const [rootPath, setRootPath] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void loadConnections().then((found) => {
      setRows(found);
      setLoading(false);
    });
  }, []);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const created = await registerConnection({ name, root_path: rootPath });
      setRows((current) => [...current, created]);
      setAdding(false);
      setName("");
      setRootPath("");
      onPick?.(created);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      setBusy(false);
    }
  }

  async function recheck(id: string) {
    const result = await testConnection(id);
    setRows((current) =>
      current.map((row) =>
        row.id === id
          ? { ...row, state: result.ok ? "ok" : "error", message: result.message }
          : row,
      ),
    );
  }

  return (
    <Panel title="Connection 설정">
      {loading ? (
        <p className="empty">불러오는 중…</p>
      ) : rows.length === 0 ? (
        <Empty message="등록된 원천이 없다. Connection 을 추가한다." />
      ) : (
        <table>
          <thead>
            <tr>
              <th />
              <th>Connection 이름</th>
              <th>경로</th>
              <th>상태</th>
              <th>확인</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} aria-selected={picked === row.id}>
                <td>
                  <input
                    type="radio"
                    name="connection"
                    checked={picked === row.id}
                    onChange={() => onPick?.(row)}
                    aria-label={`${row.name} 선택`}
                  />
                </td>
                <td>{row.name}</td>
                <td>
                  <code>{row.root_path}</code>
                </td>
                <td>
                  <Badge tone={row.state === "ok" ? "public" : "restricted"}>
                    {STATE_LABEL[row.state]}
                  </Badge>
                  {row.state === "error" && row.message ? (
                    <small> {row.message}</small>
                  ) : null}
                </td>
                <td>
                  <button type="button" onClick={() => void recheck(row.id)}>
                    연결 테스트
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {adding ? (
        <form onSubmit={submit}>
          <h3>DB Source 등록 / 파일시스템</h3>
          <p className="empty">
            지금 등록할 수 있는 원천은 파일시스템 하나다. DBMS 원천은 스캔 결과의 모양이
            달라 별도로 붙인다.
          </p>
          <label>
            Connection 이름
            <input value={name} onChange={(e) => setName(e.target.value)} required />
          </label>
          <label>
            경로 (root_path)
            <input
              value={rootPath}
              onChange={(e) => setRootPath(e.target.value)}
              placeholder="예: /data/consulting"
              required
            />
          </label>
          {error ? <p role="alert">{error}</p> : null}
          <button type="button" onClick={() => setAdding(false)}>
            취소
          </button>
          <button type="submit" disabled={busy}>
            {busy ? "확인 중…" : "등록"}
          </button>
        </form>
      ) : (
        <button type="button" onClick={() => setAdding(true)}>
          + Connection 추가
        </button>
      )}
    </Panel>
  );
}
