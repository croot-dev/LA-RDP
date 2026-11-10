"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { BrandLoading } from "@/components/ardp/brand-loading";
import { readSession } from "@/lib/auth";

export function AuthGuard({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [allowed, setAllowed] = useState(false);

  useEffect(() => {
    if (readSession()) {
      const timer = window.setTimeout(() => setAllowed(true), 1_500);
      return () => window.clearTimeout(timer);
    }

    router.replace("/auth/signin");
  }, [router]);

  if (!allowed) return <BrandLoading variant="screen" description="LA-RDP를 준비하고 있습니다." />;

  return <>{children}</>;
}
