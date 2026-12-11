import { Bus, ClipboardCheck, Gavel, Megaphone, LayoutDashboard, type LucideIcon, ScrollText, Settings, TrainFront, Users } from "lucide-react";
import type { Role } from "@/api/session";

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  roles: Role[];
}

/** Sidebar entries, in event order. The server enforces the same roles. */
export const NAV: NavItem[] = [
  { to: "/", label: "Overview", icon: LayoutDashboard, roles: ["admin"] },
  { to: "/approvals", label: "Approvals", icon: ClipboardCheck, roles: ["admin"] },
  { to: "/promotion", label: "Promotion", icon: Megaphone, roles: ["admin"] },
  { to: "/registrations", label: "Registrations", icon: Users, roles: ["admin"] },
  { to: "/arrivals", label: "Arrivals", icon: TrainFront, roles: ["admin", "coordinator"] },
  { to: "/logistics", label: "Logistics", icon: Bus, roles: ["admin", "coordinator"] },
  { to: "/judging", label: "Judging", icon: Gavel, roles: ["admin"] },
  { to: "/audit", label: "Audit log", icon: ScrollText, roles: ["admin"] },
  { to: "/settings", label: "Settings", icon: Settings, roles: ["admin"] },
];
