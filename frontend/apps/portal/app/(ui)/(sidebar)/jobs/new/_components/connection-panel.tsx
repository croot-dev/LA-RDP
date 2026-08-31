"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { listConnections, type ConnectionRow } from "@/lib/api/connections";

const STATUS_LABEL: Record<ConnectionRow["status"], string> = {
  ok: "정상",
  error: "연결 오류",
  unchecked: "미확인",
};

const STATUS_TONE: Record<ConnectionRow["status"], "success" | "error" | "waiting"> = {
  ok: "success",
  error: "error",
  unchecked: "waiting",
};

/**
 * 접속 정보를 한 줄 문자열로 조합.
 *
 * @param row - 대상 Connection
 * @returns `host:port/path` 형식 문자열. 포트·경로 없으면 해당 부분 생략
 */
function serverInfo(row: ConnectionRow): string {
  const authority = row.port === null ? row.host : `${row.host}:${row.port}`;
  if (!row.default_path) return authority;
  return row.default_path.startsWith("/")
    ? `${authority}${row.default_path}`
    : `${authority}/${row.default_path}`;
}

/**
 * Job 생성 단계의 원천 Connection 선택용 임시 패널.
 *
 * @remarks
 * 조회·선택만 담당. 등록·수정·연결 테스트는 Connection 관리 화면(`/connections`) 책임.
 */
export function ConnectionPanel({
  onPick,
  picked,
}: {
  /** 행 선택 시 호출. */
  onPick?: (connection: ConnectionRow) => void;
  /** 현재 선택된 Connection 의 id. */
  picked?: string;
}) {
  const [rows, setRows] = useState<ConnectionRow[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    void listConnections({}).then((found) => {
      setRows(found);
      setLoading(false);
    });
  }, []);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Connection 선택</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {loading ? (
          <p className="text-muted-foreground text-sm">불러오는 중…</p>
        ) : rows.length === 0 ? (
          <p className="text-muted-foreground text-sm">
            등록된 원천이 없다. Connection 을 먼저 등록한다.
          </p>
        ) : (
          <div className="overflow-hidden rounded-lg border">
            <Table>
              <TableHeader>
                <TableRow className="bg-muted/70 hover:bg-muted/70">
                  <TableHead className="w-12" />
                  <TableHead>Connection 이름</TableHead>
                  <TableHead>서버 정보</TableHead>
                  <TableHead className="w-56">상태</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((row) => (
                  <TableRow key={row.connection_id} aria-selected={picked === row.connection_id}>
                    <TableCell>
                      <input
                        type="radio"
                        name="connection"
                        checked={picked === row.connection_id}
                        onChange={() => onPick?.(row)}
                        aria-label={`${row.connection_name} 선택`}
                      />
                    </TableCell>
                    <TableCell className="font-medium">{row.connection_name}</TableCell>
                    <TableCell className="font-mono text-xs">{serverInfo(row)}</TableCell>
                    <TableCell>
                      <StatusBadge tone={STATUS_TONE[row.status]}>
                        {STATUS_LABEL[row.status]}
                      </StatusBadge>
                      {row.status === "error" && row.status_message ? (
                        <span className="text-status-error ml-2 text-xs">{row.status_message}</span>
                      ) : null}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}

        <Button asChild variant="outline">
          <Link href="/connections">Connection 관리로 이동</Link>
        </Button>
      </CardContent>
    </Card>
  );
}
