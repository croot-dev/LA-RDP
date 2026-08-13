import { Panel } from "@ardp/ui";

import { SourceStep } from "@/features/jobs/source-step";

export const dynamic = "force-dynamic";

// 마법사의 단계. ②③ 은 담당 컴포넌트(외주 파싱·임베딩, Destination)가 붙을 때 열린다.
//
// 지금 못 하는 것을 «누를 수 있게» 두지 않는다. 눌러서 아무 일도 안 일어나면
// 고객은 자기가 잘못한 줄 알고, 그 상태로 지원 문의가 온다.
const STEPS = [
  { id: 1, label: "Source 설정", ready: true },
  { id: 2, label: "분석 옵션", ready: false },
  { id: 3, label: "Destination 설정", ready: false },
];

export default function NewJobPage() {
  return (
    <>
      <h1>Job 생성</h1>

      <ol aria-label="단계">
        {STEPS.map((step) => (
          <li key={step.id} aria-current={step.ready && step.id === 1 ? "step" : undefined}>
            {step.id}. {step.label}
            {step.ready ? null : <small> (준비 중)</small>}
          </li>
        ))}
      </ol>

      <SourceStep />

      <Panel title="다음 단계">
        <p className="empty">
          분석 옵션과 Destination 설정은 담당 컴포넌트가 붙을 때 열린다. 지금은 확정한
          목록이 수집 대상이 되고, 수집은 오케스트레이터가 파일 단위로 요청한다.
        </p>
      </Panel>
    </>
  );
}
