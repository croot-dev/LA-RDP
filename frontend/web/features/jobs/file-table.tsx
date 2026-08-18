"use client";

import { Empty } from "@ardp/ui";

import { formatBytes, formatWhen } from "@/lib/format";

import type { SpecFile } from "./schema";

export const PAGE_SIZE = 20;

/**
 * File 선택 표 — 화면의 «237개 · 12페이지 · 파일 검색».
 *
 * ── 페이지네이션을 서버가 하는 이유 ───────────────────────────────
 * 전부 받아 와서 브라우저에서 자르면 원천이 커질수록 첫 화면이 느려진다.
 * 237개일 때는 안 보이고 20만 개일 때 보인다. 그래서 `total` 을 같이 받아
 * 페이지 수를 그린다.
 *
 * ── «전체 선택»이 현재 페이지만 고르는 이유 ───────────────────────
 * 보이지 않는 것을 고르게 하면 고객은 자기가 무엇을 골랐는지 모른 채 확정한다.
 * 전체를 고르고 싶으면 그것은 별도의 «명시적인» 동작이어야 한다.
 */
export function FileTable({
  files,
  total,
  page,
  query,
  busy,
  onQuery,
  onPage,
  onToggle,
  onToggleVisible,
}: {
  files: SpecFile[];
  total: number;
  page: number;
  query: string;
  busy: boolean;
  onQuery: (value: string) => void;
  onPage: (value: number) => void;
  onToggle: (file: SpecFile, selected: boolean) => void;
  onToggleVisible: (selected: boolean) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const visibleSelected = files.length > 0 && files.every((file) => file.selected);

  return (
    <div>
      <div>
        <label>
          파일 검색
          <input
            value={query}
            onChange={(event) => onQuery(event.target.value)}
            placeholder="파일명 또는 경로"
          />
        </label>
        <span>총 {total}개</span>
      </div>

      {busy ? (
        <p className="empty">파일을 불러오는 중…</p>
      ) : files.length === 0 ? (
        <Empty
          message={
            query
              ? "검색 결과가 없다. 검색어를 지우면 전체가 보인다."
              : "Scan 결과가 없다. Scan 을 실행한다."
          }
        />
      ) : (
        <table>
          <thead>
            <tr>
              <th>
                <input
                  type="checkbox"
                  checked={visibleSelected}
                  onChange={(event) => onToggleVisible(event.target.checked)}
                  aria-label="이 페이지 전체 선택"
                />
              </th>
              <th>파일명</th>
              <th>경로</th>
              <th>형식</th>
              <th>크기</th>
              <th>수정일</th>
              <th>수집</th>
            </tr>
          </thead>
          <tbody>
            {files.map((file) => (
              <tr key={file.id}>
                <td>
                  <input
                    type="checkbox"
                    checked={file.selected && !file.excluded}
                    onChange={(event) => onToggle(file, event.target.checked)}
                    aria-label={`${file.name} 선택`}
                  />
                </td>
                <td>{file.name}</td>
                <td>
                  <code>{file.path}</code>
                </td>
                <td>{file.ext.toUpperCase() || "-"}</td>
                <td>{formatBytes(file.size_bytes)}</td>
                <td>{formatWhen(file.modified_at)}</td>
                {/* 「올렸다」는 말만으로는 확인이 안 된다 — 어디에 있는지가 있어야
                    스토리지에서 그 키를 찾아보고 「맞다」를 말할 수 있다. */}
                <td>
                  {file.collect_state === "collected" ? (
                    <code title={file.object_key}>{file.object_key || "collected"}</code>
                  ) : file.collect_state === "failed" ? (
                    <span role="alert">실패</span>
                  ) : (
                    "-"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {pages > 1 ? (
        <nav aria-label="페이지">
          <button type="button" disabled={page <= 0} onClick={() => onPage(page - 1)}>
            이전
          </button>
          <span>
            {page + 1} / {pages}
          </span>
          <button type="button" disabled={page + 1 >= pages} onClick={() => onPage(page + 1)}>
            다음
          </button>
        </nav>
      ) : null}
    </div>
  );
}
