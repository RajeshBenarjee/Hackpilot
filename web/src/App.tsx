import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, type ReactNode, Suspense } from "react";
import { createBrowserRouter, Navigate, RouterProvider, useLocation } from "react-router";
import { Toaster } from "sonner";
import { ApiError } from "@/api/client";
import { LiveProvider } from "@/api/live";
import { homeFor, type Role, useSession } from "@/api/session";
import { Layout } from "@/components/layout";
import { ErrorState, Loading } from "@/components/page";
import { JudgeLayout } from "@/pages/judge-layout";
import { LoginPage } from "@/pages/login";
import { OverviewPage } from "@/pages/overview";

export function makeQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 5_000,
        retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
        refetchOnWindowFocus: true,
      },
    },
  });
}

/** The signed-in shell; sends everyone else to /login and wrong roles home. */
function Shell() {
  const session = useSession();
  const location = useLocation();
  if (session.isPending)
    return (
      <div className="mx-auto max-w-md p-10">
        <Loading rows={3} />
      </div>
    );
  if (session.error) return <div className="p-10"><ErrorState error={session.error} onRetry={() => void session.refetch()} /></div>;
  if (!session.data) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (session.data.role === "judge") return <JudgeLayout me={session.data} />;
  return (
    <LiveProvider enabled>
      <Layout me={session.data} />
    </LiveProvider>
  );
}

function Only({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const me = useSession().data;
  if (!me) return null;
  return roles.includes(me.role) ? <>{children}</> : <Navigate to={homeFor(me.role)} replace />;
}

function NotFound() {
  return (
    <div className="py-24 text-center">
      <p className="text-sm text-[#a78bfa]">404</p>
      <h1 className="mt-1">Page not found</h1>
      <p className="mt-2 text-sm text-muted-foreground">Check the address, or use the menu or Ctrl K search.</p>
    </div>
  );
}

const admin: Role[] = ["admin"];

/** Pages load on first visit, keeping the first download small. */

const ApprovalsPage = lazy(() => import("@/pages/approvals").then((x) => ({ default: x.ApprovalsPage })));
const ArrivalsPage = lazy(() => import("@/pages/arrivals").then((x) => ({ default: x.ArrivalsPage })));
const RegistrationsPage = lazy(() => import("@/pages/registrations").then((x) => ({ default: x.RegistrationsPage })));
const JudgingPage = lazy(() => import("@/pages/judging").then((x) => ({ default: x.JudgingPage })));
const AuditPage = lazy(() => import("@/pages/audit").then((x) => ({ default: x.AuditPage })));
const SettingsPage = lazy(() => import("@/pages/audit").then((x) => ({ default: x.SettingsPage })));
const JudgeHomePage = lazy(() => import("@/pages/judge").then((x) => ({ default: x.JudgeHomePage })));
const JudgeTeamPage = lazy(() => import("@/pages/judge").then((x) => ({ default: x.JudgeTeamPage })));
const ScoreLinkPage = lazy(() => import("@/pages/judge").then((x) => ({ default: x.ScoreLinkPage })));
const PromotionPage = lazy(() => import("@/pages/promotion").then((m) => ({ default: m.PromotionPage })));
const TeamsPage = lazy(() => import("@/pages/registrations").then((x) => ({ default: x.TeamsPage })));
const AccommodationPage = lazy(() => import("@/pages/logistics").then((x) => ({ default: x.AccommodationPage })));
const TransportationPage = lazy(() => import("@/pages/logistics").then((x) => ({ default: x.TransportationPage })));
const AnalyticsPage = lazy(() => import("@/pages/analytics").then((x) => ({ default: x.AnalyticsPage })));
const EventPage = lazy(() => import("@/pages/event").then((x) => ({ default: x.EventPage })));
const AgentsPage = lazy(() => import("@/pages/agents").then((x) => ({ default: x.AgentsPage })));
const WorkflowsPage = lazy(() => import("@/pages/agents").then((x) => ({ default: x.WorkflowsPage })));
const FeedbackPage = lazy(() => import("@/pages/postevent").then((x) => ({ default: x.FeedbackPage })));
const CertificatesPage = lazy(() => import("@/pages/postevent").then((x) => ({ default: x.CertificatesPage })));
const ReportsPage = lazy(() => import("@/pages/postevent").then((x) => ({ default: x.ReportsPage })));
const NotificationsPage = lazy(() => import("@/pages/notifications").then((x) => ({ default: x.NotificationsPage })));

/** The old combined Logistics page: organizers land on rooms, coordinators on pickups. */
function LogisticsRedirect() {
  const me = useSession().data;
  const { search } = useLocation();
  return <Navigate to={`${me?.role === "admin" ? "/accommodation" : "/transportation"}${search}`} replace />;
}

function Later({ children }: { children: ReactNode }) {
  return <Suspense fallback={<Loading rows={6} />}>{children}</Suspense>;
}

export const routes = [
  { path: "/login", element: <LoginPage /> },
  { path: "/judge/score/:token", element: <Later><ScoreLinkPage /></Later> },
  {
    element: <Shell />,
    children: [
      { index: true, element: <Only roles={admin}><OverviewPage /></Only> },
      { path: "approvals", element: <Only roles={admin}><Later><ApprovalsPage /></Later></Only> },
      { path: "promotion", element: <Only roles={admin}><Later><PromotionPage /></Later></Only> },
      { path: "registrations", element: <Only roles={admin}><Later><RegistrationsPage /></Later></Only> },
      { path: "arrivals", element: <Only roles={["admin", "coordinator"]}><Later><ArrivalsPage /></Later></Only> },
      { path: "logistics", element: <LogisticsRedirect /> },
      { path: "accommodation", element: <Only roles={admin}><Later><AccommodationPage /></Later></Only> },
      { path: "transportation", element: <Only roles={["admin", "coordinator"]}><Later><TransportationPage /></Later></Only> },
      { path: "teams", element: <Only roles={admin}><Later><TeamsPage /></Later></Only> },
      { path: "analytics", element: <Only roles={admin}><Later><AnalyticsPage /></Later></Only> },
      { path: "event", element: <Only roles={admin}><Later><EventPage /></Later></Only> },
      { path: "agents", element: <Only roles={admin}><Later><AgentsPage /></Later></Only> },
      { path: "workflows", element: <Only roles={admin}><Later><WorkflowsPage /></Later></Only> },
      { path: "feedback", element: <Only roles={admin}><Later><FeedbackPage /></Later></Only> },
      { path: "certificates", element: <Only roles={admin}><Later><CertificatesPage /></Later></Only> },
      { path: "reports", element: <Only roles={admin}><Later><ReportsPage /></Later></Only> },
      { path: "notifications", element: <Only roles={admin}><Later><NotificationsPage /></Later></Only> },
      { path: "judging", element: <Only roles={admin}><Later><JudgingPage /></Later></Only> },
      { path: "judge", element: <Only roles={["judge"]}><Later><JudgeHomePage /></Later></Only> },
      { path: "judge/teams/:teamId", element: <Only roles={["judge"]}><Later><JudgeTeamPage /></Later></Only> },
      { path: "audit", element: <Only roles={admin}><Later><AuditPage /></Later></Only> },
      { path: "settings", element: <Only roles={admin}><Later><SettingsPage /></Later></Only> },
      { path: "*", element: <NotFound /> },
    ],
  },
];

const queryClient = makeQueryClient();
const router = createBrowserRouter(routes);

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
      <Toaster position="bottom-right" richColors closeButton />
    </QueryClientProvider>
  );
}
