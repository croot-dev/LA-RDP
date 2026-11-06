import { FileText } from "lucide-react";
import Image from "next/image";
import logo from "@/components/layout/lairdp_logo-dark.svg";
import { Progress } from "@/components/ui/progress";
import { cn } from "@/lib/utils";
import styles from "./brand-loading.module.css";

export interface BrandLoadingProps {
  description?: string;
  className?: string;
  variant?: "section" | "page" | "screen";
  delayed?: boolean;
}

/** 전체 화면·페이지·부분 영역에서 공유하는 브랜드 로딩. 짧은 전환은 delayed로 표시를 생략한다. */
export function BrandLoading({
  description = "화면을 준비하고 있습니다.",
  className,
  variant = "section",
  delayed = false,
}: BrandLoadingProps) {
  return (
    <div
      className={cn(
        styles.loading,
        variant === "page" && styles.page,
        variant === "screen" && styles.screen,
        delayed && styles.delayed,
        className,
      )}
      role="status"
      aria-live="polite"
    >
      <div className={styles.network} aria-hidden="true">
        <svg viewBox="0 0 320 144" fill="none" className={styles.connections}>
          <g className={styles.paths}>
            <path d="M40 40H80L108 72H120M40 104H80L108 72" />
            <path d="M200 72H224L256 32H280M224 72H280M224 72L256 112H280" />
          </g>
          <g className={styles.signals}>
            <path d="M40 40H80L108 72H120M40 104H80L108 72" />
            <path d="M200 72H224L256 32H280M224 72H280M224 72L256 112H280" />
          </g>
          <g className={styles.nodes}>
            <circle cx="280" cy="32" r="5" />
            <circle cx="280" cy="72" r="5" />
            <circle cx="280" cy="112" r="5" />
          </g>
        </svg>
        <span className={styles.document}>
          <FileText size={17} strokeWidth={1.5} />
        </span>
        <span className={styles.document} data-secondary>
          <FileText size={17} strokeWidth={1.5} />
        </span>
        <div className={styles.emblem}>
          <Image src={logo} alt="" width={52} height={41} unoptimized />
        </div>
      </div>
      <p className={styles.wordmark}>
        L<span>A</span>-RDP
      </p>
      <p className={styles.tagline}>AI READY DATA PLATFORM</p>
      <p className={styles.message}>데이터를 연결하고, 의미를 발견합니다.</p>
      <p className={styles.description}>{description}</p>
      <Progress value={null} aria-label="화면 준비 중" className={styles.progress} />
    </div>
  );
}
