"use client";

import { ChevronDown, ChevronUp } from "lucide-react";
import { useId, useState } from "react";
import { Pagination } from "@/components/ardp/pagination";
import { Button } from "@/components/ui/button";
import type { MeaningListPage } from "../data/meaning-list";
import { MeaningRows } from "./meaning-rows";
import { Empty, InspectorSection } from "./shared";

interface Props {
  title: string;
  listing: MeaningListPage;
  defaultExpanded?: boolean;
  loading: boolean;
  onPage: (page: number) => void;
  onSelect: (id: string) => void;
}

/** 목록 펼침은 화면을 이동하거나 그래프의 탐색 범위를 바꾸지 않는다. */
export function MeaningList({
  title,
  listing,
  defaultExpanded = false,
  loading,
  onPage,
  onSelect,
}: Props) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const listId = useId();
  const canExpand = listing.total > listing.preview.length;
  const showList = canExpand && expanded;

  return (
    <InspectorSection
      title={`${title} · ${listing.total.toLocaleString()}`}
      action={
        canExpand && (
          <Button
            type="button"
            variant="ghost"
            size="xs"
            aria-expanded={showList}
            aria-controls={listId}
            onClick={() => setExpanded((open) => !open)}
          >
            {showList ? "목록 접기" : "목록 펼치기"}
            {showList ? <ChevronUp /> : <ChevronDown />}
          </Button>
        )
      }
    >
      <div hidden={showList}>
        <MeaningRows items={listing.preview} onSelect={onSelect} />
        {!listing.total && <Empty>표시할 항목이 없습니다.</Empty>}
      </div>
      {/* 접거나 상세를 열어도 현재 페이지의 스크롤 위치를 유지한다. */}
      <div id={listId} hidden={!showList}>
        <div
          key={listing.page}
          className="max-h-80 overflow-y-auto overscroll-contain [scrollbar-gutter:stable]"
        >
          <MeaningRows items={listing.items} onSelect={onSelect} />
        </div>
        {listing.total > listing.pageSize && (
          <Pagination
            className="border-t pt-3"
            page={listing.page}
            pageSize={listing.pageSize}
            total={listing.total}
            onPage={onPage}
            disabled={loading}
            jumpable={false}
          />
        )}
      </div>
    </InspectorSection>
  );
}
