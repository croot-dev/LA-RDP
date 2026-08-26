import Image from "next/image";
import logo from "./lairdp_logo-dark.svg";

export const BrandLogo = () => {
  return (
    <header className="relative z-10">
      <div className="flex gap-2">
        <Image src={logo} alt="LIG" className="size-12 shrink-0" />
        {/* 사이드바가 접히면 워드마크를 숨긴다. 이 변형은 `data-collapsible="icon"` 조상이
            있을 때만 걸리므로 로그인 화면에서는 그대로 보인다 */}
        <div className="group-data-[collapsible=icon]:hidden">
          <p className="text-xl font-semibold tracking-wide text-white">
            L<span className="text-[#4AB3F0]">AI</span>RDP
          </p>
          <p className="mt-0.5 text-[0.625rem] tracking-[0.04em] text-[#A9BECD]">
            AI READY DATA PLATFORM
          </p>
        </div>
      </div>
    </header>
  );
};
