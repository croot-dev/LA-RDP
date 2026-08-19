import { SidebarTrigger } from "../ui/sidebar";

export const LayoutHeader = () => {
  return (
    <header className="sticky top-0 z-30 flex h-[var(--app-header-height)] items-center gap-3 border-b bg-card/95 px-6 backdrop-blur">
      <SidebarTrigger className="-ml-1" />
      <div>
        <p className="text-lg font-semibold tracking-[-0.02em] text-foreground">ARDP Operations</p>
        <p className="text-xs text-muted-foreground">Workflow Manager</p>
      </div>
    </header>
  );
};
