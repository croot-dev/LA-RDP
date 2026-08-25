import { Box, Database, FileText, GitBranch, Search } from "lucide-react";
import { BrandLogo } from "@/components/layout/logo";
const pipeline = [
  { label: "수집", icon: Database },
  { label: "추출", icon: FileText },
  { label: "의미분석", icon: Search },
  { label: "관계분석", icon: GitBranch },
  { label: "패키징", icon: Box },
] as const;

export function BrandPanel() {
  return (
    <section
      aria-label="ARDP 소개"
      className="relative hidden min-h-svh overflow-hidden bg-[#143f5b] text-white lg:flex lg:flex-col"
    >
      <div
        aria-hidden="true"
        className="absolute right-[-7%] top-[6%] size-52 rounded-full border border-[#79aac9]/20 before:absolute before:inset-8 before:rounded-full before:border before:border-[#79aac9]/20 after:absolute after:inset-16 after:rounded-full after:border after:border-[#79aac9]/20"
      />
      <div
        aria-hidden="true"
        className="absolute bottom-[-1%] right-[-19%] size-80 rounded-full border border-[#79aac9]/15"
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
                className="absolute left-[calc(50%+1.75rem)] top-[1.65rem] h-px w-[calc(100%-3.5rem)] border-t border-dashed border-[#8fb7cb]/70"
              />
            ) : null}
            <span className="flex size-[3.35rem] items-center justify-center rounded-full border border-[#8fb7cb] bg-[#204d68] text-[#b8cfda]">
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
