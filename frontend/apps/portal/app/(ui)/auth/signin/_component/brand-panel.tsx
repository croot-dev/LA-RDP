import { Box, Database, FileText, GitBranch, Search } from "lucide-react";
import type { CSSProperties } from "react";

import { BrandLogo } from "@/components/layout/logo";
import { BrandHeadline } from "./brand-headline";
import styles from "./brand-panel.module.css";

const pipeline = [
  { label: "수집", icon: Database },
  { label: "추출", icon: FileText },
  { label: "의미분석", icon: Search },
  { label: "관계분석", icon: GitBranch },
  { label: "패키징", icon: Box },
] as const;

const RING_SCALES = [1, 0.69, 0.38] as const;

/**
 * 로그인 화면 좌측 브랜드 패널.
 *
 * @remarks
 * 같은 중심에서 퍼지는 파장과 파이프라인 윤곽을 가로지르는 하이라이트로 흐름을 표현한다.
 * 모션은 CSS 모듈에서 관리하며, 모션 줄이기 설정에서는 정지 상태를 유지한다.
 */
export function BrandPanel() {
  return (
    <section
      aria-label="ARDP 소개"
      className={`${styles.panel} relative hidden min-h-svh overflow-hidden bg-[#143f5b] text-white lg:flex lg:flex-col`}
    >
      <div aria-hidden="true" className="pointer-events-none absolute right-[-7%] top-[6%] size-52">
        {RING_SCALES.map((scale, index) => (
          <span
            key={scale}
            className={`ardp-ring-ripple ${styles.ringRipple} border-[#79aac9]/28 absolute inset-0 rounded-full border`}
            style={
              {
                "--ring-rest-scale": scale,
                animationDelay: `${(-index * 8) / 3}s`,
              } as CSSProperties
            }
          />
        ))}
      </div>
      <div
        aria-hidden="true"
        className={`ardp-orb-breathe ${styles.orbBreathe} pointer-events-none absolute bottom-[18%] left-[-19%] size-80 rounded-full border border-[#79aac9]/30`}
      />

      <div className="px-[7.5%] pt-[6%]">
        <BrandLogo />
      </div>

      <div className="relative z-10 mt-[16vh] px-[11%]">
        <p className="text-xs font-semibold text-[#8fb7cb]">DATA TO INTELLIGENCE</p>
        <BrandHeadline />
        <div className="mt-7 h-1 w-14 rounded-full bg-[#8fb7cb]" />
        <p className="mt-6 text-base leading-7 text-[#c3d2dc]">
          수집부터 분석, 거버넌스, 패키징까지
          <br />
          AI Ready Data 전 과정을 하나의 흐름으로 관리합니다.
        </p>
      </div>

      <div className="relative z-10 mt-auto px-[11%] pb-[15vh]">
        <div className="relative">
          <ol className="flex items-start">
            {pipeline.map(({ label, icon: Icon }, index) => (
              <li key={label} className="relative flex min-w-0 flex-1 flex-col items-center">
                {index < pipeline.length - 1 ? (
                  <span aria-hidden="true" className={`ardp-dash-march ${styles.dashMarch}`} />
                ) : null}
                <span
                  className={`ardp-node-signal ${styles.nodeSignal} flex items-center justify-center rounded-full border border-[#8fb7cb]/60 bg-[#204d68] text-[#b8cfda]`}
                >
                  <Icon aria-hidden="true" className={`${styles.nodeIcon} size-6 stroke-[1.5]`} />
                </span>
                <span className="mt-3 text-xs font-medium text-[#c3d2dc]">{label}</span>
              </li>
            ))}
          </ol>
          <div aria-hidden="true" className={styles.pipelineHighlight}>
            {pipeline.map(({ label, icon: Icon }) => (
              <span key={label} className={styles.highlightStage}>
                <span className={styles.highlightNode}>
                  <Icon aria-hidden="true" focusable="false" className="size-6 stroke-[1.5]" />
                </span>
              </span>
            ))}
          </div>
        </div>
      </div>

      <footer className="absolute bottom-[7%] left-[11%] right-[11%] flex justify-between border-t border-[#79aac9]/20 pt-5 text-[0.625rem] text-[#7f9aab]">
        <span>LIG AI READY DATA PLATFORM</span>
        <span>AUTHORIZED ACCESS ONLY</span>
      </footer>
    </section>
  );
}
