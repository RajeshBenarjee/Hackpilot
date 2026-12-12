import { Dialog as DialogPrimitive } from "radix-ui";
import { CornerDownLeft, Search, User, UsersRound } from "lucide-react";
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { useParticipants, useTeams } from "@/api/queries";
import type { Me } from "@/api/session";
import { NAV } from "@/nav";
import { cn } from "@/lib/utils";

interface Result {
  id: string;
  group: "Pages" | "Teams" | "Participants";
  label: string;
  hint: string;
  icon: ReactNode;
  to: string;
}

const LIMIT = 6;

/** Ctrl/⌘+K search over pages, and (organizers) teams and participants from the API. */
export function CommandPalette({ me, open, onOpenChange }: { me: Me; open: boolean; onOpenChange: (open: boolean) => void }) {
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const navigate = useNavigate();
  const isAdmin = me.role === "admin";
  const teams = useTeams(open && isAdmin);
  const people = useParticipants(open && isAdmin);
  const list = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) setQuery("");
  }, [open]);

  const results = useMemo<Result[]>(() => {
    const needle = query.trim().toLowerCase();
    const has = (...parts: (string | undefined)[]) => parts.some((p) => p?.toLowerCase().includes(needle));
    const pages = NAV.filter((n) => n.roles.includes(me.role) && (!needle || has(n.label, n.keywords, n.group)))
      .slice(0, needle ? LIMIT : NAV.length)
      .map<Result>((n) => {
        const Icon = n.icon;
        return { id: `page-${n.to}`, group: "Pages", label: n.label, hint: n.group, icon: <Icon />, to: n.to };
      });
    if (!needle || !isAdmin) return pages;
    const teamHits = (teams.data ?? [])
      .filter((t) => has(t.name, t.team_id, t.college, t.track))
      .slice(0, LIMIT)
      .map<Result>((t) => ({
        id: `team-${t.team_id}`,
        group: "Teams",
        label: t.name,
        hint: [t.team_id, t.track, t.college].filter(Boolean).join(" · "),
        icon: <UsersRound />,
        to: `/teams?q=${encodeURIComponent(t.name)}`,
      }));
    const peopleHits = (people.data ?? [])
      .filter((p) => has(p.name, p.college, p.city, p.team_id))
      .slice(0, LIMIT)
      .map<Result>((p) => ({
        id: `person-${p.id}`,
        group: "Participants",
        label: p.name,
        hint: [p.college, p.city].filter(Boolean).join(" · "),
        icon: <User />,
        to: `/registrations?q=${encodeURIComponent(p.name)}`,
      }));
    return [...pages, ...teamHits, ...peopleHits];
  }, [query, me.role, isAdmin, teams.data, people.data]);

  useEffect(() => setActive(0), [query]);
  useEffect(() => {
    list.current?.querySelector(`[data-index="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }, [active]);

  const go = (r: Result | undefined) => {
    if (!r) return;
    onOpenChange(false);
    navigate(r.to);
  };

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((i) => Math.min(i + 1, results.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      go(results[active]);
    }
  };

  const loading = isAdmin && query.trim() && (teams.isPending || people.isPending);
  let lastGroup = "";

  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-black/70 backdrop-blur-[2px]" />
        <DialogPrimitive.Content
          className="fixed top-[12vh] left-1/2 z-50 w-[calc(100%-2rem)] max-w-xl -translate-x-1/2 overflow-hidden rounded-xl border bg-card shadow-2xl shadow-black/60"
          onKeyDown={onKey}
        >
          <DialogPrimitive.Title className="sr-only">Search</DialogPrimitive.Title>
          <DialogPrimitive.Description className="sr-only">Search pages, teams and participants</DialogPrimitive.Description>
          <div className="flex items-center gap-2 border-b px-4">
            <Search className="size-4 text-muted-foreground" />
            <input
              autoFocus
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={isAdmin ? "Search pages, teams, participants…" : "Search pages…"}
              aria-label="Search"
              role="combobox"
              aria-expanded
              aria-controls="palette-results"
              aria-activedescendant={results[active] ? `palette-${results[active].id}` : undefined}
              className="h-12 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
            />
            <kbd className="rounded border px-1.5 py-0.5 text-[10px] text-muted-foreground">Esc</kbd>
          </div>
          <div ref={list} id="palette-results" role="listbox" className="max-h-[50vh] overflow-y-auto p-2">
            {results.length === 0 && (
              <p className="px-3 py-8 text-center text-sm text-muted-foreground">{loading ? "Searching…" : "No results"}</p>
            )}
            {results.map((r, i) => {
              const header = r.group !== lastGroup ? r.group : "";
              lastGroup = r.group;
              return (
                <div key={r.id}>
                  {header && <p className="px-3 pt-2 pb-1 text-xs text-muted-foreground">{header}</p>}
                  <div
                    id={`palette-${r.id}`}
                    role="option"
                    aria-selected={i === active}
                    data-index={i}
                    onMouseMove={() => setActive(i)}
                    onClick={() => go(r)}
                    className={cn(
                      "flex cursor-pointer items-center gap-3 rounded-md px-3 py-2 text-sm [&_svg]:size-4 [&_svg]:text-muted-foreground",
                      i === active && "bg-accent",
                    )}
                  >
                    {r.icon}
                    <span className="truncate">{r.label}</span>
                    <span className="ml-auto truncate pl-4 text-xs text-muted-foreground">{r.hint}</span>
                    {i === active && <CornerDownLeft className="shrink-0" />}
                  </div>
                </div>
              );
            })}
          </div>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
