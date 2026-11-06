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
      setAllowed(true);
      return;
    }

    router.replace("/auth/signin");
  }, [router]);

  if (!allowed)
    return <BrandLoading variant="screen" delayed description="LA-RDP를 준비하고 있습니다." />;

  return <>{children}</>;
}
