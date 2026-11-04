import { Button } from "@/components/ui/button";
import { documentRelationLabel } from "../data/document-relations";
import type { AnalysisDocument, DocumentRelation } from "../data/types";

export function DocumentRelationDetail({
  relation,
  documents,
  onDocument,
}: {
  relation: DocumentRelation;
  documents: AnalysisDocument[];
  onDocument: (id: string) => void;
}) {
  return (
    <div className="space-y-4 p-4 text-sm">
      <h3 className="font-semibold">{documentRelationLabel(relation.predicate)}</h3>
      <dl className="space-y-3">
        {[
          { label: "출발 문서", id: relation.source },
          { label: "대상 문서", id: relation.target },
        ].map(({ label, id }) => (
          <div key={id}>
            <dt className="text-muted-foreground text-xs">{label}</dt>
            <dd>
              <Button
                variant="link"
                className="h-auto max-w-full justify-start whitespace-normal px-0 text-left"
                onClick={() => onDocument(id)}
              >
                {documents.find((document) => document.id === id)?.name ?? id}
              </Button>
            </dd>
          </div>
        ))}
      </dl>
      <div>
        <h4 className="mb-1 text-xs font-medium">판정 이유</h4>
        <p className="whitespace-pre-wrap break-words leading-relaxed">
          {relation.reason ?? "기록된 판정 이유가 없습니다."}
        </p>
      </div>
    </div>
  );
}
