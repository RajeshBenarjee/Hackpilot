import { Bus, ClipboardCheck, Gavel, Megaphone, LayoutDashboard, type LucideIcon, ScrollText, Settings, TrainFront, Users } from "lucide-react";
import type { Role } from "@/api/session";

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  roles: Role[];
  /** Sidebar section, in event order; "" = the top, unlabelled section. */
  group: "" | "Before the event" | "Event days" | "Records";
}

/** Sidebar entries, in event order. The server enforces the same roles. */
export const NAV: NavItem[] = [
  { to: "/", label: "Overview", icon: LayoutDashboard, roles: ["admin"], group: "" },
  { to: "/approvals", label: "Approvals", icon: ClipboardCheck, roles: ["admin"], group: "" },
  { to: "/promotion", label: "Promotion", icon: Megaphone, roles: ["admin"], group: "Before the event" },
  { to: "/registrations", label: "Registrations", icon: Users, roles: ["admin"], group: "Before the event" },
  { to: "/arrivals", label: "Arrivals", icon: TrainFront, roles: ["admin", "coordinator"], group: "Event days" },
  { to: "/logistics", label: "Logistics", icon: Bus, roles: ["admin", "coordinator"], group: "Event days" },
  { to: "/judging", label: "Judging", icon: Gavel, roles: ["admin"], group: "Event days" },
  { to: "/audit", label: "Audit log", icon: ScrollText, roles: ["admin"], group: "Records" },
  { to: "/settings", label: "Settings", icon: Settings, roles: ["admin"], group: "Records" },
];
