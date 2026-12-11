import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { createBrowserRouter, Navigate, RouterProvider, useLocation } from "react-router";
import { Toaster } from "sonner";
import { ApiError } from "@/api/client";
import { LiveProvider } from "@/api/live";
import { homeFor, type Role, useSession } from "@/api/session";
import { Layout } from "@/components/layout";
import { ErrorState, Loading } from "@/components/page";
import { ApprovalsPage } from "@/pages/approvals";
import { ArrivalsPage } from "@/pages/arrivals";
import { AuditPage, SettingsPage } from "@/pages/audit";
import { JudgeHomePage, JudgeLayout, JudgeTeamPage, ScoreLinkPage } from "@/pages/judge";
import { JudgingPage } from "@/pages/judging";
import { LoginPage } from "@/pages/login";
import { LogisticsPage } from "@/pages/logistics";
import { OverviewPage } from "@/pages/overview";
import { RegistrationsPage } from "@/pages/registrations";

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
    <div className="py-20 text-center">
      <h1>Page not found</h1>
      <p className="mt-2 text-muted-foreground">Check the address, or use the menu.</p>
    </div>
  );
}

const admin: Role[] = ["admin"];

export const routes = [
  { path: "/login", element: <LoginPage /> },
  { path: "/judge/score/:token", element: <ScoreLinkPage /> },
  {
    element: <Shell />,
    children: [
      { index: true, element: <Only roles={admin}><OverviewPage /></Only> },
      { path: "approvals", element: <Only roles={admin}><ApprovalsPage /></Only> },
      { path: "registrations", element: <Only roles={admin}><RegistrationsPage /></Only> },
      { path: "arrivals", element: <Only roles={["admin", "coordinator"]}><ArrivalsPage /></Only> },
      { path: "logistics", element: <Only roles={["admin", "coordinator"]}><LogisticsPage /></Only> },
      { path: "judging", element: <Only roles={admin}><JudgingPage /></Only> },
      { path: "judge", element: <Only roles={["judge"]}><JudgeHomePage /></Only> },
      { path: "judge/teams/:teamId", element: <Only roles={["judge"]}><JudgeTeamPage /></Only> },
      { path: "audit", element: <Only roles={admin}><AuditPage /></Only> },
      { path: "settings", element: <Only roles={admin}><SettingsPage /></Only> },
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
