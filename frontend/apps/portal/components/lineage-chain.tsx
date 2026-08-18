// 계보 그래프는 «차트»가 아니라 구조다. ECharts 를 끌어오기 전에
// 서버에서 그릴 수 있는 형태로 먼저 만든다 — SSR 회피 비용이 크고,
// 계보는 애니메이션보다 «인쇄해서 감사에 낼 수 있는 것»이어야 한다.
export type LineageStep = {
  operation_id: string;
  step: string;
  input_digests: string[];
  output_digests: string[];
};

export function LineageChain({ steps }: { steps: LineageStep[] }) {
  return (
    <ol className="m-0 list-none p-0">
      {steps.map((s) => (
        <li
          key={s.operation_id}
          className="flex items-baseline gap-4 border-b border-dashed py-1.5 last:border-b-0"
        >
          <code className="font-mono text-xs">{s.step}</code>
          <span className="text-xs text-muted-foreground">
            {s.input_digests.length}입력 → {s.output_digests.length}출력
          </span>
          <span className="ml-auto font-mono text-[0.6875rem] text-muted-foreground/70">
            {s.operation_id}
          </span>
        </li>
      ))}
    </ol>
  );
}
