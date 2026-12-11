import { LogOut, Menu, Radio, X } from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router";
import { useLive } from "@/api/live";
import { useProposals, useSettings } from "@/api/queries";
import { type Me, useLogout } from "@/api/session";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { NAV } from "@/nav";
import { cn } from "@/lib/utils";

function Sidebar({ me, onNavigate }: { me: Me; onNavigate?: () => void }) {
  const isAdmin = me.role === "admin";
  const pending = useProposals("PENDING", isAdmin);
  const waiting = isAdmin ? (pending.data?.length ?? 0) : 0;
  const items = NAV.filter((n) => n.roles.includes(me.role));
  return (
    <nav aria-label="Main" className="flex flex-1 flex-col gap-0.5 px-3">
      {items.map(({ to, label, icon: Icon }) => (
        <NavLink
          key={to}
          to={to}
          end={to === "/"}
          onClick={onNavigate}
          className={({ isActive }) =>
            cn(
              "flex items-center gap-3 rounded-md px-3 py-2 text-sm text-white/75 hover:bg-white/8 hover:text-white",
              isActive && "bg-white/12 font-medium text-white",
            )
          }
        >
          <Icon className="size-4" />
          <span className="flex-1">{label}</span>
          {to === "/approvals" && waiting > 0 && (
            <span className="rounded-full bg-amber px-1.5 text-xs font-semibold text-rail-deep" aria-label={`${waiting} waiting`}>
              {waiting}
            </span>
          )}
        </NavLink>
      ))}
    </nav>
  );
}

function Brand() {
  return (
    <div className="flex items-center gap-2 px-6 py-5 text-white">
      <svg viewBox="0 0 32 32" className="size-7" aria-hidden>
        <rect width="32" height="32" rx="7" fill="#ffffff1a" />
        <path d="M8 22h16M10 22V11l6-3 6 3v11" stroke="#E8A317" strokeWidth="2.4" fill="none" strokeLinejoin="round" />
      </svg>
      <span className="text-lg font-semibold tracking-tight">HackPilot</span>
    </div>
  );
}

export function Layout({ me }: { me: Me }) {
  const [open, setOpen] = useState(false);
  const live = useLive();
  const settings = useSettings();
  const logout = useLogout();
  const navigate = useNavigate();
  const isAdmin = me.role === "admin";

  const signOut = () =>
    logout.mutate(undefined, { onSettled: () => navigate("/login", { replace: true }) });

  return (
    <div className="flex min-h-svh">
      <aside className="sticky top-0 hidden h-svh w-60 shrink-0 flex-col bg-rail lg:flex">
        <Brand />
        <Sidebar me={me} />
        <p className="px-6 py-4 text-xs text-white/55">
          {me.name}
          {me.station && <><br />{me.station}</>}
        </p>
      </aside>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal aria-label="Menu">
          <button type="button" className="absolute inset-0 bg-black/40" aria-label="Close menu" onClick={() => setOpen(false)} />
          <aside className="relative flex h-full w-64 flex-col bg-rail">
            <div className="flex items-center justify-between pr-3">
              <Brand />
              <Button variant="ghost" size="icon" className="text-white hover:bg-white/10" onClick={() => setOpen(false)} aria-label="Close menu">
                <X />
              </Button>
            </div>
            <Sidebar me={me} onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b bg-background/95 px-4 backdrop-blur lg:px-8">
          <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
            <Menu />
          </Button>
          <p className="truncate text-sm font-medium">{settings.data?.event_name ?? "HackPilot"}</p>
          {settings.data?.mode === "fake" && <Badge tone="outline">Demo data</Badge>}
          {isAdmin && settings.data?.auto_approve && (
            <Badge tone="amber" title="Proposals run without waiting for approval">Auto-approve on</Badge>
          )}
          <span
            className={cn("ml-auto inline-flex items-center gap-1.5 text-xs", live.connected ? "text-confirmed" : "text-muted-foreground")}
            title={live.connected ? "Updates arrive as they happen" : "Refreshing every 10 seconds"}
          >
            <Radio className="size-3.5" />
            {live.connected ? "Live" : "Polling"}
          </span>
          <Button variant="ghost" size="sm" onClick={signOut} disabled={logout.isPending}>
            <LogOut />
            <span className="hidden sm:inline">Sign out</span>
          </Button>
        </header>
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
