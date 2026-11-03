import { ErrorRetry } from "@/components/ardp/error-retry";
import { Button } from "@/components/ui/button";

interface Props {
  workspaceError: string | null;
  queryError: Error | null;
  warnings: string[];
  missingDocument: boolean;
  onRetry: () => void;
  onClearDocument: () => void;
}

export function AnalysisNotices(props: Props) {
  return (
    <>
      {props.workspaceError && (
        <p role="alert" className="text-destructive px-4 py-2 text-xs">
          {props.workspaceError}
        </p>
      )}
      {props.queryError && (
        <ErrorRetry variant="inline" message={props.queryError.message} onRetry={props.onRetry} />
      )}
      {props.warnings.length > 0 && (
        <details className="bg-amber-50 px-4 py-2 text-xs text-amber-900 dark:bg-amber-950 dark:text-amber-100">
          <summary className="cursor-pointer">
            일부 분석 정보 확인 필요 ({props.warnings.length})
          </summary>
          <ul className="max-h-28 list-inside list-disc overflow-y-auto pt-2">
            {props.warnings.map((warning, index) => (
              <li key={index}>{warning}</li>
            ))}
          </ul>
        </details>
      )}
      {props.missingDocument && (
        <p role="alert" className="text-destructive px-4 py-2 text-xs">
          이 작업에서 선택한 문서를 찾을 수 없습니다.
          <Button variant="link" size="xs" onClick={props.onClearDocument}>
            선택 해제
          </Button>
        </p>
      )}
    </>
  );
}
