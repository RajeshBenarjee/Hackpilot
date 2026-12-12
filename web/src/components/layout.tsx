import { DropdownMenu } from "radix-ui";
import {
  Bell,
  Bot,
  Check,
  ChevronRight,
  ChevronsUpDown,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings,
  X,
} from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";
import { useAlerts } from "@/api/alerts";
import { useLive } from "@/api/live";
import { useLeaders, useSettings } from "@/api/queries";
import { type Me, useLogout } from "@/api/session";
import { CommandPalette } from "@/components/command-palette";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { NAV, type NavGroup, navFor } from "@/nav";

const COLLAPSE_KEY = "hackpilot.sidebar.collapsed";

export function initials(name: string): string {
  const words = name.replace(/\(.*?\)/g, "").trim().split(/\s+/).filter(Boolean);
  return ((words[0]?.[0] ?? "") + (words.length > 1 ? (words.at(-1)?.[0] ?? "") : "")).toUpperCase() || "?";
}

export const ROLE_LABEL: Record<Me["role"], string> = { admin: "Organizer", coordinator: "Coordinator", judge: "Judge" };

export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cn("size-7 shrink-0", className)} aria-hidden>
      <defs>
        <linearGradient id="hp-mark" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#8B5CF6" />
          <stop offset="1" stopColor="#6D28D9" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="8" fill="url(#hp-mark)" />
      {/* A flight path: a pilot's heading line that ends in an arrow on target. */}
      <path d="M8 21.5c4.5 0 6-11 10.5-11H24" stroke="#fff" strokeWidth="2.4" fill="none" strokeLinecap="round" />
      <path d="M21 7.5l3.2 3-3.2 3" stroke="#22D3EE" strokeWidth="2.4" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function useBadges(me: Me): Record<string, { count: number; tone: "violet" | "red" }> {
  const isAdmin = me.role === "admin";
  const alerts = useAlerts(isAdmin);
  const leaders = useLeaders();
  const escalated = (leaders.data ?? []).filter((l) => l.status === "ESCALATED").length;
  const out: Record<string, { count: number; tone: "violet" | "red" }> = {};
  if (isAdmin && alerts.pending) out["/approvals"] = { count: alerts.pending, tone: "violet" };
  if (escalated) out["/arrivals"] = { count: escalated, tone: "red" };
  if (isAdmin && alerts.items.length) out["/notifications"] = { count: alerts.items.length, tone: "violet" };
  return out;
}

function Sidebar({ me, collapsed, onNavigate }: { me: Me; collapsed: boolean; onNavigate?: () => void }) {
  const items = NAV.filter((n) => n.roles.includes(me.role));
  const groups = [...new Set(items.map((n) => n.group))] as NavGroup[];
  const badges = useBadges(me);
  return (
    <nav aria-label="Main" className="flex flex-1 flex-col gap-4 overflow-y-auto px-2.5 pb-4">
      {groups.map((group) => (
        <div key={group} className="flex flex-col gap-px">
          {collapsed ? (
            <div className="mx-2 mb-1 border-t border-white/6" aria-hidden />
          ) : (
            <p className="px-2.5 pb-1 text-[11px] font-medium text-[#5d6a85]">{group}</p>
          )}
          {items
            .filter((n) => n.group === group)
            .map(({ to, label, icon: Icon }) => {
              const badge = badges[to];
              return (
                <NavLink
                  key={to}
                  to={to}
                  end={to === "/"}
                  onClick={onNavigate}
                  title={collapsed ? label : undefined}
                  aria-label={collapsed ? label : undefined}
                  className={({ isActive }) =>
                    cn(
                      "group relative flex h-8 items-center gap-2.5 rounded-md px-2.5 text-[13px] text-[#9aa5bd] transition-colors hover:bg-white/[0.04] hover:text-foreground",
                      collapsed && "justify-center px-0",
                      isActive &&
                        "bg-white/[0.06] font-medium text-foreground before:absolute before:inset-y-1.5 before:-left-2.5 before:w-0.5 before:rounded-r-full before:bg-violet",
                    )
                  }
                >
                  {({ isActive }) => (
                    <>
                      <Icon className={cn("size-4 shrink-0", isActive ? "text-[#a78bfa]" : "opacity-80")} />
                      {!collapsed && <span className="flex-1 truncate">{label}</span>}
                      {badge &&
                        (collapsed ? (
                          <span
                            className={cn("absolute top-1 right-2 size-1.5 rounded-full", badge.tone === "red" ? "bg-escalated" : "bg-violet")}
                            aria-label={`${badge.count} waiting`}
                          />
                        ) : (
                          <span
                            className={cn(
                              "min-w-5 rounded-md px-1 text-center text-[11px] font-semibold tabular-nums",
                              badge.tone === "red" ? "bg-escalated/15 text-[#f87171]" : "bg-violet/20 text-[#c4b5fd]",
                            )}
                            aria-label={`${badge.count} waiting`}
                          >
                            {badge.count}
                          </span>
                        ))}
                    </>
                  )}
                </NavLink>
              );
            })}
        </div>
      ))}
    </nav>
  );
}

function Brand({ collapsed }: { collapsed?: boolean }) {
  return (
    <Link to="/" className={cn("flex h-14 items-center gap-2.5 px-4", collapsed && "justify-center px-0")}>
      <LogoMark />
      {!collapsed && (
        <span className="leading-tight">
          <span className="block text-[15px] font-semibold tracking-tight text-foreground">HackPilot</span>
          <span className="block text-[11px] text-[#5d6a85]">Your hackathon, on autopilot</span>
        </span>
      )}
    </Link>
  );
}

function Breadcrumbs() {
  const { pathname } = useLocation();
  const item = navFor(pathname);
  const crumbs = item ? [item.group, item.label] : ["Page not found"];
  return (
    <nav aria-label="Breadcrumb" className="hidden min-w-0 items-center gap-1.5 text-[13px] xl:flex">
      {crumbs.map((c, i) => (
        <span key={c} className="flex min-w-0 items-center gap-1.5">
          {i > 0 && <ChevronRight className="size-3.5 shrink-0 text-[#4a5672]" />}
          <span className={cn("truncate", i === crumbs.length - 1 ? "text-foreground" : "text-muted-foreground")}>{c}</span>
        </span>
      ))}
    </nav>
  );
}

const menuContent =
  "z-50 min-w-56 rounded-lg border bg-card p-1 text-sm shadow-2xl shadow-black/50";
const menuItem =
  "flex cursor-default items-center gap-2 rounded-md px-2 py-1.5 outline-none select-none data-[disabled]:opacity-50 data-[highlighted]:bg-accent [&_svg]:size-4 [&_svg]:text-muted-foreground";

/** Shows the one event this installation runs; the backend has no multi-event support. */
function EventSwitcher() {
  const settings = useSettings();
  const name = settings.data?.event_name ?? "HackPilot";
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <button
          type="button"
          className="flex h-8 w-full min-w-0 items-center gap-2 rounded-md border bg-white/[0.02] px-2.5 text-[13px] hover:bg-accent"
        >
          <span className="size-2 shrink-0 rounded-full bg-confirmed" aria-hidden />
          <span className="min-w-0 truncate">{name}</span>
          <ChevronsUpDown className="size-3.5 shrink-0 text-muted-foreground" />
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="start" sideOffset={6} className={menuContent}>
          <DropdownMenu.Label className="px-2 py-1.5 text-xs text-muted-foreground">Hackathon</DropdownMenu.Label>
          <DropdownMenu.Item asChild className={menuItem}>
            <Link to="/event">
              <Check className="!text-[#a78bfa]" />
              <span className="flex-1">
                <span className="block">{name}</span>
                <span className="block text-xs text-muted-foreground">{settings.data?.event_dates}</span>
              </span>
            </Link>
          </DropdownMenu.Item>
          <DropdownMenu.Separator className="my-1 h-px bg-border" />
          <DropdownMenu.Item disabled className={menuItem}>
            <span className="text-xs">This installation runs one event. Change it in .env.</span>
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

function UserMenu({ me, onSignOut }: { me: Me; onSignOut: () => void }) {
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <button type="button" className="flex items-center gap-2 rounded-md p-1 hover:bg-accent" aria-label="Account">
          <span className="grid size-7 place-items-center rounded-full bg-gradient-to-br from-violet to-[#6d28d9] text-[11px] font-semibold text-white">
            {initials(me.name)}
          </span>
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={6} className={menuContent}>
          <div className="px-2 py-1.5">
            <p className="font-medium">{me.name}</p>
            <p className="text-xs text-muted-foreground">
              {ROLE_LABEL[me.role]}
              {me.station ? ` at ${me.station}` : ""}
            </p>
          </div>
          <DropdownMenu.Separator className="my-1 h-px bg-border" />
          {me.role === "admin" && (
            <DropdownMenu.Item asChild className={menuItem}>
              <Link to="/settings">
                <Settings /> Settings
              </Link>
            </DropdownMenu.Item>
          )}
          <DropdownMenu.Item className={menuItem} onSelect={onSignOut}>
            <LogOut /> Sign out
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

function IconLink({ to, label, children, count }: { to: string; label: string; children: ReactNode; count?: number }) {
  return (
    <Button asChild variant="ghost" size="icon" className="relative size-8">
      <Link to={to} aria-label={count ? `${label} (${count})` : label} title={label}>
        {children}
        {!!count && (
          <span className="absolute -top-0.5 -right-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-violet px-1 text-[10px] font-semibold text-white tabular-nums">
            {count > 99 ? "99+" : count}
          </span>
        )}
      </Link>
    </Button>
  );
}

export function Layout({ me }: { me: Me }) {
  const [open, setOpen] = useState(false);
  const [searching, setSearching] = useState(false);
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(COLLAPSE_KEY) === "1");
  const live = useLive();
  const settings = useSettings();
  const logout = useLogout();
  const navigate = useNavigate();
  const isAdmin = me.role === "admin";
  const alerts = useAlerts(isAdmin);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearching((s) => !s);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const toggle = () =>
    setCollapsed((c) => {
      localStorage.setItem(COLLAPSE_KEY, c ? "0" : "1");
      return !c;
    });

  const signOut = () => logout.mutate(undefined, { onSettled: () => navigate("/login", { replace: true }) });

  return (
    <div className="flex min-h-svh">
      <aside
        className={cn(
          "sticky top-0 hidden h-svh shrink-0 flex-col border-r bg-sidebar transition-[width] duration-200 lg:flex",
          collapsed ? "w-16" : "w-60",
        )}
      >
        <Brand collapsed={collapsed} />
        <Sidebar me={me} collapsed={collapsed} />
        <div className={cn("border-t p-2.5", collapsed && "flex justify-center")}>
          <button
            type="button"
            onClick={toggle}
            className="flex h-8 w-full items-center gap-2.5 rounded-md px-2.5 text-[13px] text-[#9aa5bd] hover:bg-white/[0.04] hover:text-foreground"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <PanelLeftOpen className="mx-auto size-4" /> : <PanelLeftClose className="size-4" />}
            {!collapsed && "Collapse"}
          </button>
        </div>
      </aside>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal aria-label="Menu">
          <button type="button" className="absolute inset-0 bg-black/70" aria-label="Close menu" onClick={() => setOpen(false)} />
          <aside className="relative flex h-full w-64 flex-col border-r bg-sidebar">
            <div className="flex items-center justify-between pr-2">
              <Brand />
              <Button variant="ghost" size="icon" onClick={() => setOpen(false)} aria-label="Close menu">
                <X />
              </Button>
            </div>
            <Sidebar me={me} collapsed={false} onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b bg-background/85 px-3 backdrop-blur-md sm:gap-3 lg:px-6">
          <Button variant="ghost" size="icon" className="size-8 lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
            <Menu />
          </Button>
          <div className="min-w-0 flex-1 sm:max-w-64 sm:flex-none">
            <EventSwitcher />
          </div>
          <Breadcrumbs />
          {settings.data?.mode === "fake" && (
            <Badge tone="amber" className="hidden shrink-0 sm:inline-flex">
              Demo data
            </Badge>
          )}
          {isAdmin && settings.data?.auto_approve && (
            <Badge tone="escalated" className="hidden shrink-0 sm:inline-flex" title="Proposals run without waiting for approval">
              Auto-approve on
            </Badge>
          )}
          <div className="ml-auto flex shrink-0 items-center gap-1 sm:gap-1.5">
            <button
              type="button"
              onClick={() => setSearching(true)}
              className="hidden h-8 w-56 items-center gap-2 rounded-md border bg-white/[0.02] px-2.5 text-[13px] text-muted-foreground hover:bg-accent md:flex"
            >
              <Search className="size-3.5" />
              Search
              <kbd className="ml-auto rounded border px-1 text-[10px]">Ctrl K</kbd>
            </button>
            <Button variant="ghost" size="icon" className="size-8 md:hidden" onClick={() => setSearching(true)} aria-label="Search">
              <Search />
            </Button>
            <span
              className={cn(
                "hidden items-center gap-1.5 rounded-md px-2 text-xs sm:inline-flex",
                live.connected ? "text-[#4ade80]" : "text-muted-foreground",
              )}
              title={live.connected ? "Updates arrive as they happen" : "Refreshing every 10 seconds"}
            >
              <span className="relative flex size-2">
                {live.connected && <span className="absolute inset-0 animate-ping rounded-full bg-confirmed/60" />}
                <span className={cn("relative size-2 rounded-full", live.connected ? "bg-confirmed" : "bg-muted-foreground")} />
              </span>
              {live.connected ? "Live" : "Polling"}
            </span>
            {isAdmin && (
              <>
                <IconLink to="/agents" label="AI agents">
                  <Bot className="text-cyan" />
                </IconLink>
                <IconLink to="/notifications" label="Notifications" count={alerts.items.length}>
                  <Bell />
                </IconLink>
              </>
            )}
            <UserMenu me={me} onSignOut={signOut} />
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-6 lg:px-8">
          <Outlet />
        </main>
      </div>
      <CommandPalette me={me} open={searching} onOpenChange={setSearching} />
    </div>
  );
}
