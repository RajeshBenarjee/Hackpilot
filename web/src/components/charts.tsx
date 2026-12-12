import type { ReactNode } from "react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { cn } from "@/lib/utils";

/* One series per chart, one hue (violet): no categorical palette to validate.
   Text stays in text tokens; the coloured mark carries identity. */

const VIOLET = "#8B5CF6";
const GRID = "#1c2539";
const AXIS = "#6b7690";

/** A tiny trend line with no axes, for stat cards. Hidden from screen readers (the card has the number). */
export function Sparkline({ values, className }: { values: number[]; className?: string }) {
  if (values.length < 2) return null;
  const data = values.map((v, i) => ({ i, v }));
  return (
    <div className={cn("h-9 w-24", className)} aria-hidden>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 2, right: 0, bottom: 2, left: 0 }}>
          <defs>
            <linearGradient id="spark-fill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor={VIOLET} stopOpacity={0.35} />
              <stop offset="1" stopColor={VIOLET} stopOpacity={0} />
            </linearGradient>
          </defs>
          <Area dataKey="v" type="monotone" stroke={VIOLET} strokeWidth={1.75} fill="url(#spark-fill)" isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

function ChartTooltip({ active, payload, label, unit }: { active?: boolean; payload?: { value: number }[]; label?: string; unit: string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-md border bg-card px-2.5 py-1.5 text-xs shadow-xl shadow-black/40">
      <p className="text-muted-foreground">{label}</p>
      <p className="font-medium tabular-nums">
        {payload[0]?.value} {unit}
      </p>
    </div>
  );
}

/** Area chart over days; `y` picks the value (e.g. daily count or the running total). */
export function TrendChart({
  data,
  x,
  y,
  unit,
  height = 200,
  formatX = (v) => v,
}: {
  data: Record<string, string | number>[];
  x: string;
  y: string;
  unit: string;
  height?: number;
  formatX?: (v: string) => string;
}) {
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -10 }}>
          <defs>
            <linearGradient id="trend-fill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor={VIOLET} stopOpacity={0.28} />
              <stop offset="1" stopColor={VIOLET} stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis
            dataKey={x}
            tickFormatter={(v: string) => formatX(String(v))}
            tick={{ fill: AXIS, fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            minTickGap={24}
          />
          <YAxis tick={{ fill: AXIS, fontSize: 11 }} axisLine={false} tickLine={false} allowDecimals={false} width={44} />
          <Tooltip
            cursor={{ stroke: "#3a4766", strokeWidth: 1 }}
            content={({ active, payload, label }) => (
              <ChartTooltip active={active} payload={payload as unknown as { value: number }[]} label={formatX(String(label))} unit={unit} />
            )}
          />
          <Area dataKey={y} type="monotone" stroke={VIOLET} strokeWidth={2} fill="url(#trend-fill)" activeDot={{ r: 4, stroke: "#111827", strokeWidth: 2 }} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Ranked horizontal bars in plain HTML: crisp text, exact values, no legend needed. */
export function BarList({
  items,
  limit = 8,
  empty = "No data yet.",
  tone = "violet",
}: {
  items: { label: string; value: number; hint?: ReactNode }[];
  limit?: number;
  empty?: string;
  tone?: "violet" | "cyan";
}) {
  if (items.length === 0) return <p className="py-6 text-center text-sm text-muted-foreground">{empty}</p>;
  const shown = [...items].sort((a, b) => b.value - a.value).slice(0, limit);
  const max = Math.max(...shown.map((i) => i.value), 1);
  return (
    <ul className="space-y-2">
      {shown.map((i) => (
        <li key={i.label} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 text-[13px]">
          <span className="truncate" title={i.label}>
            {i.label}
          </span>
          <span className="text-right text-muted-foreground tabular-nums">
            {i.value}
            {i.hint}
          </span>
          <span className="col-span-2 h-1.5 rounded-full bg-white/[0.05]">
            <span
              className={cn("block h-1.5 rounded-full", tone === "cyan" ? "bg-cyan/80" : "bg-violet")}
              style={{ width: `${Math.max(2, (i.value / max) * 100)}%` }}
            />
          </span>
        </li>
      ))}
      {items.length > limit && <li className="pt-1 text-xs text-muted-foreground">and {items.length - limit} more</li>}
    </ul>
  );
}

/** A progress bar with its value as text; `tone` follows state, not decoration. */
export function Meter({
  value,
  max,
  tone = "violet",
  label,
  className,
}: {
  value: number;
  max: number;
  tone?: "violet" | "success" | "warning" | "error" | "cyan";
  label?: string;
  className?: string;
}) {
  const share = max > 0 ? Math.min(1, value / max) : 0;
  const color = { violet: "bg-violet", success: "bg-confirmed", warning: "bg-amber", error: "bg-escalated", cyan: "bg-cyan" }[tone];
  return (
    <span
      className={cn("block h-1.5 w-full rounded-full bg-white/[0.06]", className)}
      role="meter"
      aria-valuemin={0}
      aria-valuemax={max}
      aria-valuenow={value}
      aria-label={label}
    >
      <span className={cn("block h-1.5 rounded-full transition-[width] duration-500", color)} style={{ width: `${share * 100}%` }} />
    </span>
  );
}
