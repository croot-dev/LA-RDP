"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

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

  if (!allowed) return null;

  return <>{children}</>;
}
