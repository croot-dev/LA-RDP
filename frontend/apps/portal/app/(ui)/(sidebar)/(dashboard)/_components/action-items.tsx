"use client";

import Link from "next/link";
import { useState } from "react";

import { DataTable } from "@/components/ardp/data-table";
import { Pagination } from "@/components/ardp/pagination";
import { StatusBadge, type StatusBadgeProps } from "@/components/ardp/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { TableCell, TableHead } from "@/components/ui/table";
import { formatWhen } from "@/lib/format";
import { pageCount } from "@/lib/pagination";

/** 운영자가 확인하거나 후속 조치할 항목 한 건. */
export interface ActionItem {
  id: string;
  /** 출처 구분. 예: `Job`, `Governance` */
  category: string;
  target: string;
  content: string;
  tone: NonNullable<StatusBadgeProps["tone"]>;
  statusLabel: string;
  /** ISO 8601. 시점이 없는 집계 항목은 `null` */
  occurredAt: string | null;
  /** 확인 버튼의 이동 경로. 미지정 시 버튼 비활성 */
  href?: string;
}

/** {@link ActionItems} 의 props. */
export interface ActionItemsProps {
  items: readonly ActionItem[];
  className?: string;
}

/** 한 쪽에 보여줄 항목 수. */
const PAGE_SIZE = 10;

/**
 * 사용자 검토 항목 표.
 *
 * @remarks
 * 항목 전체를 props 로 받아 화면에서 쪽을 나눔. 갱신으로 항목이 줄어 보던 쪽이 사라지면
 * 마지막 쪽 표시.
 */
export function ActionItems({ items, className }: ActionItemsProps) {
  const [requested, setRequested] = useState(1);
  const page = Math.min(requested, pageCount(items.length, PAGE_SIZE));
  const rows = items.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  return (
    <Card className={className}>
      <CardHeader>
        <CardTitle className="text-lg">사용자 검토</CardTitle>
        <CardAction>
          <Badge variant="secondary">{items.length}건</Badge>
        </CardAction>
      </CardHeader>
      <CardContent>
        <DataTable
          rows={rows}
          rowKey={(item) => item.id}
          columnCount={6}
          empty="검토할 항목이 없습니다."
          head={
            <>
              <TableHead>구분</TableHead>
              <TableHead>대상</TableHead>
              <TableHead>내용</TableHead>
              <TableHead>상태</TableHead>
              <TableHead>발생</TableHead>
              <TableHead className="text-right">작업</TableHead>
            </>
          }
          renderRow={(item) => (
            <>
              <TableCell>{item.category}</TableCell>
              <TableCell>{item.target}</TableCell>
              <TableCell className="whitespace-normal">{item.content}</TableCell>
              <TableCell>
                <StatusBadge tone={item.tone}>{item.statusLabel}</StatusBadge>
              </TableCell>
              <TableCell className="text-muted-foreground text-xs">
                {formatWhen(item.occurredAt, { precision: "minute" })}
              </TableCell>
              <TableCell className="text-right">
                {item.href ? (
                  <Button variant="outline" size="sm" asChild>
                    <Link href={item.href}>확인</Link>
                  </Button>
                ) : (
                  <Button variant="outline" size="sm" disabled>
                    확인
                  </Button>
                )}
              </TableCell>
            </>
          )}
        />
        <Pagination
          page={page}
          pageSize={PAGE_SIZE}
          total={items.length}
          onPage={setRequested}
          unit="건"
          jumpable={false}
        />
      </CardContent>
    </Card>
  );
}
