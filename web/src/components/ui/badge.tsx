import { cva, type VariantProps } from "class-variance-authority";
import type * as React from "react";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium whitespace-nowrap",
  {
    variants: {
      tone: {
        neutral: "bg-white/6 text-muted-foreground ring-1 ring-inset ring-white/8",
        rail: "bg-violet/14 text-[#c4b5fd] ring-1 ring-inset ring-violet/25",
        cyan: "bg-cyan/10 text-cyan ring-1 ring-inset ring-cyan/25",
        confirmed: "bg-confirmed/12 text-[#4ade80] ring-1 ring-inset ring-confirmed/25",
        amber: "bg-amber/12 text-[#fbbf24] ring-1 ring-inset ring-amber/25",
        escalated: "bg-escalated/12 text-[#f87171] ring-1 ring-inset ring-escalated/30",
        outline: "border border-border text-foreground",
      },
    },
    defaultVariants: { tone: "neutral" },
  },
);

export type BadgeTone = NonNullable<VariantProps<typeof badgeVariants>["tone"]>;

export function Badge({
  className,
  tone,
  ...props
}: React.ComponentProps<"span"> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />;
}
