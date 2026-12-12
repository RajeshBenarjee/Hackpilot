import {
  Award,
  BarChart3,
  BedDouble,
  Bell,
  Bot,
  Bus,
  CalendarRange,
  ClipboardCheck,
  FileText,
  Gavel,
  LayoutDashboard,
  type LucideIcon,
  Megaphone,
  MessageSquareText,
  ScrollText,
  Settings,
  TrainFront,
  Users,
  UsersRound,
  Workflow,
} from "lucide-react";
import type { Role } from "@/api/session";

export type NavGroup = "Overview" | "Hackathon" | "AI automation" | "Post event" | "System";

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  roles: Role[];
  group: NavGroup;
  /** Shown in global search as extra words to match. */
  keywords?: string;
}

const ADMIN: Role[] = ["admin"];
const OPS: Role[] = ["admin", "coordinator"];

/** Sidebar entries, in lifecycle order. The server enforces the same roles. */
export const NAV: NavItem[] = [
  { to: "/", label: "Command Center", icon: LayoutDashboard, roles: ADMIN, group: "Overview", keywords: "home dashboard overview" },
  { to: "/approvals", label: "Approvals", icon: ClipboardCheck, roles: ADMIN, group: "Overview", keywords: "proposals approve reject" },
  { to: "/analytics", label: "Analytics", icon: BarChart3, roles: ADMIN, group: "Overview", keywords: "charts colleges cities skills" },
  { to: "/event", label: "Event", icon: CalendarRange, roles: ADMIN, group: "Hackathon", keywords: "hackathon venue dates tracks" },
  { to: "/promotion", label: "Promotion", icon: Megaphone, roles: ADMIN, group: "Hackathon", keywords: "posts social campaign" },
  { to: "/registrations", label: "Registrations", icon: Users, roles: ADMIN, group: "Hackathon", keywords: "participants sign-ups form" },
  { to: "/teams", label: "Teams", icon: UsersRound, roles: ADMIN, group: "Hackathon", keywords: "leaders" },
  { to: "/accommodation", label: "Accommodation", icon: BedDouble, roles: ADMIN, group: "Hackathon", keywords: "rooms logistics" },
  { to: "/transportation", label: "Transportation", icon: Bus, roles: OPS, group: "Hackathon", keywords: "pickups vehicles logistics re-plans" },
  { to: "/arrivals", label: "Arrival tracking", icon: TrainFront, roles: OPS, group: "Hackathon", keywords: "calls voice stations" },
  { to: "/judging", label: "Judging", icon: Gavel, roles: ADMIN, group: "Hackathon", keywords: "panels scores leaderboard evaluation" },
  { to: "/agents", label: "AI agents", icon: Bot, roles: ADMIN, group: "AI automation", keywords: "automation ai" },
  { to: "/workflows", label: "Workflows", icon: Workflow, roles: ADMIN, group: "AI automation", keywords: "pipeline lifecycle" },
  { to: "/audit", label: "Activity log", icon: ScrollText, roles: ADMIN, group: "AI automation", keywords: "audit history decisions" },
  { to: "/feedback", label: "Feedback", icon: MessageSquareText, roles: ADMIN, group: "Post event", keywords: "nps survey sentiment" },
  { to: "/certificates", label: "Certificates", icon: Award, roles: ADMIN, group: "Post event", keywords: "pdf thank you" },
  { to: "/reports", label: "Reports", icon: FileText, roles: ADMIN, group: "Post event", keywords: "final report export" },
  { to: "/notifications", label: "Notifications", icon: Bell, roles: ADMIN, group: "System", keywords: "alerts escalations" },
  { to: "/settings", label: "Settings", icon: Settings, roles: ADMIN, group: "System", keywords: "configuration" },
];

/** The nav entry a path belongs to (longest matching prefix). */
export function navFor(pathname: string): NavItem | undefined {
  if (pathname === "/") return NAV[0];
  return NAV.filter((n) => n.to !== "/" && (pathname === n.to || pathname.startsWith(`${n.to}/`))).sort(
    (a, b) => b.to.length - a.to.length,
  )[0];
}
