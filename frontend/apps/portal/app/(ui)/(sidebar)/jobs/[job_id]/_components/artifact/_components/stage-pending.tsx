/** 아직 도달하지 않은 단계의 안내 문구. */
export function StagePending({ stage }: { stage: "추출" | "의미 분석" }) {
  return (
    <p className="text-muted-foreground p-5 text-sm">
      아직 {stage} 단계에 도달하지 않아 볼 수 있는 결과가 없습니다.
    </p>
  );
}
