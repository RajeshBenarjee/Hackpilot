import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { Sparkline } from "@/components/charts";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

/** One headline number. `trend` only when the API has real history for it. */
export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  trend,
  tone,
  to,
  loading,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  icon?: LucideIcon;
  trend?: number[];
  tone?: "warning" | "error" | "success";
  to?: string;
  loading?: boolean;
}) {
  const body = (
    <>
      <div className="flex items-center gap-2 text-[13px] text-muted-foreground">
        {Icon && <Icon className="size-4" />}
        <span className="truncate">{label}</span>
      </div>
      <div className="mt-3 flex items-end justify-between gap-3">
        <div className="min-w-0">
          {loading ? (
            <Skeleton className="h-7 w-16" />
          ) : (
            <p
              className={cn(
                "text-2xl font-semibold tracking-tight tabular-nums",
                tone === "warning" && "text-[#fbbf24]",
                tone === "error" && "text-[#f87171]",
                tone === "success" && "text-[#4ade80]",
              )}
            >
              {value}
            </p>
          )}
          {hint && <p className="mt-1 truncate text-xs text-muted-foreground">{hint}</p>}
        </div>
        {trend && <Sparkline values={trend} />}
      </div>
    </>
  );
  const cls = "block rounded-xl border bg-card p-4 transition-colors";
  return to ? (
    <Link to={to} className={cn(cls, "hover:border-[#34405c] hover:bg-[#131b2b]")}>
      {body}
    </Link>
  ) : (
    <div className={cls}>{body}</div>
  );
}

export function StatGrid({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5", className)}>{children}</div>;
}

/** Small "not connected to the backend" notice, used instead of pretending a feature works. */
export function NotConnected({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <p className={cn("rounded-lg border border-dashed px-3 py-2 text-xs text-muted-foreground", className)}>
      <span className="font-medium text-foreground">Not connected yet. </span>
      {children}
    </p>
  );
}
