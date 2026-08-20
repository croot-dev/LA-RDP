// import { NotificationButton } from "@/components/layout/notification-button";
import { UserMenu } from "@/components/layout/user-menu";
import { Separator } from "@/components/ui/separator";
import { SidebarTrigger } from "@/components/ui/sidebar";

export const LayoutHeader = () => {
  return (
    <header className="bg-card/95 sticky top-0 z-30 flex h-[var(--app-header-height)] items-center gap-3 border-b px-6 backdrop-blur">
      <SidebarTrigger className="-ml-1" />

      <div className="ml-auto flex items-center gap-1">
        {/* <NotificationButton /> */}
        <Separator orientation="vertical" className="mx-1 h-6" />
        <UserMenu />
      </div>
    </header>
  );
};
