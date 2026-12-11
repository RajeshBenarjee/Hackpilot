import { LogOut } from "lucide-react";
import { Outlet, useNavigate } from "react-router";
import { useSettings } from "@/api/queries";
import { type Me, useLogout } from "@/api/session";
import { Button } from "@/components/ui/button";

/** The judge's own frame: no sidebar, built for a phone in one hand. */
export function JudgeLayout({ me }: { me: Me }) {
  const settings = useSettings();
  const logout = useLogout();
  const navigate = useNavigate();
  return (
    <div className="min-h-svh">
      <header className="sticky top-0 z-10 bg-rail text-white">
        <div className="mx-auto flex max-w-2xl items-center justify-between gap-3 px-4 py-3">
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold">{settings.data?.event_name ?? "HackPilot"}</p>
            <p className="truncate text-xs text-white/70">{me.name}</p>
          </div>
          <Button
            variant="ghost"
            size="sm"
            className="text-white hover:bg-white/10 hover:text-white"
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

