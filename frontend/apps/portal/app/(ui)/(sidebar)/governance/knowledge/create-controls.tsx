"use client";

import { createContext, useContext, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";

const KnowledgeCreateContext = createContext<{
  open: boolean;
  setOpen: (open: boolean) => void;
} | null>(null);

export function KnowledgeCreateProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <KnowledgeCreateContext.Provider value={{ open, setOpen }}>
      {children}
    </KnowledgeCreateContext.Provider>
  );
}

export function useKnowledgeCreate() {
  const context = useContext(KnowledgeCreateContext);
  if (!context) throw new Error("KnowledgeCreateProvider is required");
  return context;
}

export function KnowledgeCreateButton() {
  const { setOpen } = useKnowledgeCreate();
  return <Button onClick={() => setOpen(true)}>+ 지식 생성</Button>;
}
