import { LogOut } from "lucide-react";
import { Outlet, useNavigate } from "react-router";
import { useSettings } from "@/api/queries";
import { type Me, useLogout } from "@/api/session";
import { LogoMark } from "@/components/layout";
import { Button } from "@/components/ui/button";

/** The judge's own frame: no sidebar, built for a phone in one hand. */
export function JudgeLayout({ me }: { me: Me }) {
  const settings = useSettings();
  const logout = useLogout();
  const navigate = useNavigate();
  return (
    <div className="min-h-svh">
      <header className="sticky top-0 z-10 border-b bg-sidebar/95 backdrop-blur">
        <div className="mx-auto flex max-w-2xl items-center justify-between gap-3 px-4 py-3">
          <div className="flex min-w-0 items-center gap-2.5">
            <LogoMark className="size-6" />
            <div className="min-w-0">
            <p className="truncate text-sm font-semibold">{settings.data?.event_name ?? "HackPilot"}</p>
            <p className="truncate text-xs text-muted-foreground">{me.name}</p>
            </div>
          </div>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => logout.mutate(undefined, { onSettled: () => navigate("/login", { replace: true }) })}
          >
            <LogOut /> Sign out
          </Button>
        </div>
      </header>
      <main className="mx-auto max-w-2xl px-4 py-6">
        <Outlet />
      </main>
    </div>
  );
}

