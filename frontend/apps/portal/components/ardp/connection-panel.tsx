"use client";

import { useEffect, useState } from "react";

import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

import { loadConnections, registerConnection, testConnection } from "@/lib/api/connections";
import type { Connection, ConnectionState } from "@/lib/api/connections.schema";

const STATE_LABEL: Record<ConnectionState, string> = {
  ok: "정상",
  error: "연결 오류",
  unchecked: "미확인",
};

const STATE_TONE: Record<ConnectionState, "success" | "error" | "waiting"> = {
  ok: "success",
  error: "error",
  unchecked: "waiting",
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
    <Card>
      <CardHeader>
        <CardTitle>Connection 설정</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {loading ? (
          <p className="text-sm text-muted-foreground">불러오는 중…</p>
        ) : rows.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            등록된 원천이 없다. Connection 을 추가한다.
          </p>
        ) : (
          <div className="overflow-hidden rounded-lg border">
            <Table>
              <TableHeader>
                <TableRow className="bg-muted/70 hover:bg-muted/70">
                  <TableHead />
                  <TableHead>Connection 이름</TableHead>
                  <TableHead>경로</TableHead>
                  <TableHead>상태</TableHead>
                  <TableHead>확인</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((row) => (
                  <TableRow key={row.id} aria-selected={picked === row.id}>
                    <TableCell>
                      <input
                        type="radio"
                        name="connection"
                        checked={picked === row.id}
                        onChange={() => onPick?.(row)}
                        aria-label={`${row.name} 선택`}
                      />
                    </TableCell>
                    <TableCell className="font-medium">{row.name}</TableCell>
                    <TableCell className="font-mono text-xs">{row.root_path}</TableCell>
                    <TableCell>
                      <StatusBadge tone={STATE_TONE[row.state]}>
                        {STATE_LABEL[row.state]}
                      </StatusBadge>
                      {row.state === "error" && row.message ? (
                        <span className="ml-2 text-xs text-status-error">{row.message}</span>
                      ) : null}
                    </TableCell>
                    <TableCell>
                      <Button type="button" variant="outline" onClick={() => void recheck(row.id)}>
                        연결 테스트
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}

        {adding ? (
          <form
            onSubmit={(event) => void submit(event)}
            className="max-w-md space-y-4 rounded-lg border p-4"
          >
            <h3 className="text-sm font-semibold">DB Source 등록 / 파일시스템</h3>
            <p className="text-sm text-muted-foreground">
              지금 등록할 수 있는 원천은 파일시스템 하나다. DBMS 원천은 스캔 결과의 모양이 달라
              별도로 붙인다.
            </p>
            <label className="block space-y-1.5 text-sm font-medium">
              Connection 이름
              <Input value={name} onChange={(e) => setName(e.target.value)} required />
            </label>
            <label className="block space-y-1.5 text-sm font-medium">
              경로 (root_path)
              <Input
                value={rootPath}
                onChange={(e) => setRootPath(e.target.value)}
                placeholder="예: /data/consulting"
                required
              />
            </label>
            {error ? (
              <p role="alert" className="text-sm text-status-error">
                {error}
              </p>
            ) : null}
            <div className="flex gap-2">
              <Button type="button" variant="outline" onClick={() => setAdding(false)}>
                취소
              </Button>
              <Button type="submit" disabled={busy}>
                {busy ? "확인 중…" : "등록"}
              </Button>
            </div>
          </form>
        ) : (
          <Button type="button" variant="outline" onClick={() => setAdding(true)}>
            + Connection 추가
          </Button>
        )}
      </CardContent>
    </Card>
  );
}
