"use client";

import { useState } from "react";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { Pagination } from "@/components/ardp/pagination";
import { documentRelationLabel } from "../data/document-relations";
import { documentIndex } from "../data/documents";
import type { AnalysisDocument, DocumentRelation } from "../data/types";
import { DocumentRelationDetail } from "./document-relation-detail";
import { Empty } from "./shared";

interface Props {
  document: AnalysisDocument;
  documents: AnalysisDocument[];
  relations: DocumentRelation[];
  selected: DocumentRelation | null;
  pending: boolean;
  error: Error | null;
  onRetry: () => void;
  onSelect: (id: string) => void;
  onDocument: (id: string) => void;
}
const PAGE_SIZE = 25;

export function DocumentRelations(props: Props) {
  const [requestedPage, setPage] = useState(1);
  const page = Math.min(requestedPage, Math.max(1, Math.ceil(props.relations.length / PAGE_SIZE)));
  const documents = documentIndex(props.documents);
  return (
    <>
      {props.pending && (
        <p role="status" className="text-muted-foreground p-4 text-xs">
          문서 관계 불러오는 중…
        </p>
      )}
      {props.error && (
        <ErrorRetry variant="inline" message={props.error.message} onRetry={props.onRetry} />
      )}
      <div hidden={Boolean(props.selected)} className="space-y-3 p-4">
        <h3 className="break-words text-sm font-semibold">{props.document.name}</h3>
        {props.relations.length > 0 ? (
          <>
            <p className="text-muted-foreground text-xs">
              문서 간 관계 {props.relations.length}개 · 선택하면 판정 이유 표시
            </p>
            <ul className="space-y-2">
              {props.relations.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE).map((relation) => (
                <li key={relation.id}>
                  <button
                    type="button"
                    className="hover:bg-muted focus-visible:ring-ring w-full space-y-1 rounded-md border p-3 text-left focus-visible:outline-none focus-visible:ring-2"
                    onClick={() => props.onSelect(relation.id)}
                  >
                    <span className="block text-xs font-semibold">
                      {documentRelationLabel(relation.predicate)}
                    </span>
                    <span className="block break-words text-xs">
                      {documents.get(relation.source)?.name} →{" "}
                      {documents.get(relation.target)?.name}
                    </span>
                    {relation.reason && (
                      <span className="text-muted-foreground line-clamp-2 text-xs">
                        {relation.reason}
                      </span>
                    )}
                  </button>
                </li>
              ))}
            </ul>
            {props.relations.length > PAGE_SIZE && (
              <Pagination
                page={page}
                pageSize={PAGE_SIZE}
                total={props.relations.length}
                onPage={setPage}
                jumpable={false}
              />
            )}
          </>
        ) : !props.pending && !props.error ? (
          <Empty>이 문서에 표시할 문서 간 관계가 없습니다.</Empty>
        ) : null}
      </div>
      {props.selected && (
        <DocumentRelationDetail
          relation={props.selected}
          documents={props.documents}
          onDocument={props.onDocument}
        />
      )}
    </>
  );
}
