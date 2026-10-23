"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

/** 처음 펼쳐 보이는 행 수. XLSX 는 표가 수백 개라 전부 그리면 패널이 멈추기 때문. */
const PREVIEW_ROWS = 5;

/** {@link ContentTable} 의 props. */
export interface ContentTableProps {
  header: string[] | null;
  rows: string[][];
  /** 펼치기 전 표시 행 수. 미지정 시 {@link PREVIEW_ROWS} */
  previewRows?: number;
}

/**
 * 추출된 표. 값은 문자열 그대로 표시.
 *
 * @remarks
 * 서식 정보가 없어 숫자를 퍼센트나 통화로 변환하지 않음.
 */
export function ContentTable({ header, rows, previewRows = PREVIEW_ROWS }: ContentTableProps) {
  const [expanded, setExpanded] = useState(false);
  const visible = expanded ? rows : rows.slice(0, previewRows);
  return (
    <div className="space-y-1">
      <Table className="text-xs [&_td]:whitespace-pre-line [&_td]:border [&_th]:border">
        {header ? (
          <TableHeader>
            <TableRow className="bg-muted/60 hover:bg-muted/60">
              {header.map((cell, index) => (
                <TableHead key={index} className="h-7 whitespace-pre-line px-2">
                  {cell}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
        ) : null}
        <TableBody>
          {visible.map((row, rowIndex) => (
            <TableRow key={rowIndex} className="hover:bg-transparent">
              {row.map((cell, cellIndex) => (
                <TableCell key={cellIndex} className="px-2 py-1 align-top">
                  {cell}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {rows.length > previewRows ? (
        <Button
          type="button"
          variant="link"
          size="xs"
          className="h-auto p-0"
          onClick={(event) => {
            event.stopPropagation();
            setExpanded((value) => !value);
          }}
        >
          {expanded ? "접기" : `전체 ${rows.length}행 보기`}
        </Button>
      ) : null}
    </div>
  );
}
