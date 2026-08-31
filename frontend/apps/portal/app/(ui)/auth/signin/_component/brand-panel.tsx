import { Box, Database, FileText, GitBranch, Search } from "lucide-react";
import { BrandLogo } from "@/components/layout/logo";
const pipeline = [
  { label: "수집", icon: Database },
  { label: "추출", icon: FileText },
  { label: "의미분석", icon: Search },
  { label: "관계분석", icon: GitBranch },
  { label: "패키징", icon: Box },
] as const;

/** 우상단 동심원 세 고리의 위치. 파장이 시차를 두고 퍼지도록 순서대로 지연을 준다. */
const RING_INSET = ["inset-0", "inset-8", "inset-16"] as const;

/**
 * 로그인 화면 좌측 브랜드 패널.
 *
 * @remarks
 * 모션은 기존 장식 요소에만 건다. 배경 레이어를 새로 더하지 않는다.
 * 동심원 파장(7초) · 큰 원 호흡(16초) · 점선 이동(2.6초) · 노드 점등(9초) 네 가지이며,
 * 점선은 파이프라인 진행 방향과 같은 쪽으로 흘러 장식이 아니라 흐름을 설명한다.
 * 키프레임은 `globals.css` 에 있고 `prefers-reduced-motion` 전역 블록이 일괄 차단.
 */
export function BrandPanel() {
  return (
    <section
      aria-label="ARDP 소개"
      className="relative hidden min-h-svh overflow-hidden bg-[#143f5b] text-white lg:flex lg:flex-col"
    >
      {/* 고리마다 시차를 주려면 각각 움직여야 해 의사요소 대신 span 으로 나눈다. 정지 외형은 동일 */}
      <div aria-hidden="true" className="absolute right-[-7%] top-[6%] size-52">
        {RING_INSET.map((inset, index) => (
          <span
            key={inset}
            className={`ardp-ring-ripple absolute ${inset} rounded-full border border-[#79aac9]/20`}
            style={{ animationDelay: `${index * -2.33}s` }}
          />
        ))}
      </div>
      <div
        aria-hidden="true"
        className="ardp-orb-breathe absolute bottom-[-1%] right-[-19%] size-80 rounded-full border border-[#79aac9]/15"
      />

      <div className="px-[7.5%] pt-[6%]">
        <BrandLogo />
      </div>

      <div className="relative z-10 mt-[16vh] px-[11%]">
        <p className="text-xs font-semibold text-[#8fb7cb]">DATA TO INTELLIGENCE</p>
        <h2 className="mt-5 text-[clamp(2rem,2.5vw,2.625rem)] font-semibold leading-[1.28] tracking-[-0.04em]">
          데이터를 연결하고,
          <br />
          AI를 준비합니다.
        </h2>
        <div className="mt-7 h-1 w-14 rounded-full bg-[#8fb7cb]" />
        <p className="mt-6 text-base leading-7 text-[#c3d2dc]">
          수집부터 분석, 거버넌스, 패키징까지
          <br />
          AI Ready Data 전 과정을 하나의 흐름으로 관리합니다.
        </p>
      </div>

      <ol className="relative z-10 mt-auto flex items-start px-[11%] pb-[15vh]">
        {pipeline.map(({ label, icon: Icon }, index) => (
          <li key={label} className="relative flex min-w-0 flex-1 flex-col items-center">
            {index < pipeline.length - 1 ? (
              <span
                aria-hidden="true"
                className="ardp-dash-march absolute left-[calc(50%+1.75rem)] top-[1.65rem] h-px w-[calc(100%-3.5rem)]"
              />
            ) : null}
            <span
              className="ardp-node-signal flex size-[3.35rem] items-center justify-center rounded-full border border-[#8fb7cb] bg-[#204d68] text-[#b8cfda]"
              style={{ animationDelay: `${index * 0.5}s` }}
            >
              <Icon aria-hidden="true" className="size-6 stroke-[1.5]" />
            </span>
            <span className="mt-3 text-xs font-medium text-[#c3d2dc]">{label}</span>
          </li>
        ))}
      </ol>

      <footer className="absolute bottom-[7%] left-[11%] right-[11%] flex justify-between border-t border-[#79aac9]/20 pt-5 text-[0.625rem] text-[#7f9aab]">
        <span>LIG AI READY DATA PLATFORM</span>
        <span>AUTHORIZED ACCESS ONLY</span>
      </footer>
    </section>
  );
}
