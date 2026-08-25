import Image from "next/image";
import logo from "./lig_logo_white.svg";

export const BrandLogo = () => {
  return (
    <header className="relative z-10">
      <div className="flex gap-3">
        <span className="-skew-x-24 -mr-0.5 ml-1.5 mt-1.5 block h-6 w-2.5 bg-[#8fb7cb]" />
        <div className="flex items-center gap-1.5">
          <Image src={logo} alt="LIG" className="size-10 shrink-0" />
          <span className="text-lg font-semibold text-[#c3d2dc]">ARDP</span>
        </div>
      </div>
      <p className="-mt-1.5 text-[0.625rem] tracking-[0.04em] text-[#8ea5b4]">
        AI READY DATA PLATFORM
      </p>
    </header>
  );
};
