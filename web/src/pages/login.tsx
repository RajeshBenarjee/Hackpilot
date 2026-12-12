import { type FormEvent, useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router";
import { homeFor, useLogin, useSession } from "@/api/session";
import { LogoMark } from "@/components/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export function LoginPage() {
  const session = useSession();
  const login = useLogin();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const from = (location.state as { from?: string } | null)?.from;

  if (session.data) return <Navigate to={from ?? homeFor(session.data.role)} replace />;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    login.mutate(
      { email, password },
      { onSuccess: (me) => navigate(from ?? homeFor(me.role), { replace: true }) },
    );
  };

  return (
    <div className="grid min-h-svh lg:grid-cols-[1fr_minmax(420px,40%)]">
      <div className="relative hidden flex-col justify-between overflow-hidden border-r bg-sidebar p-12 lg:flex">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_20%_10%,rgba(139,92,246,0.22),transparent_55%),radial-gradient(ellipse_at_90%_90%,rgba(34,211,238,0.10),transparent_50%)]" aria-hidden />
        <svg className="pointer-events-none absolute inset-0 h-full w-full opacity-[0.05]" aria-hidden>
          <defs>
            <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
              <path d="M40 0H0V40" stroke="white" strokeWidth="1" fill="none" />
            </pattern>
          </defs>
          <rect width="100%" height="100%" fill="url(#grid)" />
        </svg>
        <div className="relative flex items-center gap-2.5">
          <LogoMark />
          <span className="text-lg font-semibold tracking-tight">HackPilot</span>
        </div>
        <div className="relative">
          <p className="max-w-lg text-3xl leading-tight font-semibold tracking-tight">Your hackathon. On autopilot.</p>
          <p className="mt-3 max-w-md text-muted-foreground">
            AI agents handle sign-ups, rooms, pickups, arrival calls and judging. You approve every step that reaches real people.
          </p>
          <ul className="mt-8 grid max-w-md grid-cols-3 gap-3 text-[13px]">
            {[
              ["7", "AI agents"],
              ["1", "approval queue"],
              ["0", "actions without you"],
            ].map(([n, label]) => (
              <li key={label} className="rounded-lg border bg-card/60 px-3 py-2.5">
                <p className="text-lg font-semibold tabular-nums">{n}</p>
                <p className="text-xs text-muted-foreground">{label}</p>
              </li>
            ))}
          </ul>
        </div>
      </div>
      <main className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-sm space-y-5" aria-label="Sign in">
          <div>
            <LogoMark className="mb-5 lg:hidden" />
            <h1>Sign in to HackPilot</h1>
            <p className="mt-1 text-sm text-muted-foreground">Organizers, coordinators and judges.</p>
          </div>
          <div className="space-y-2">
            <Label htmlFor="email">Email</Label>
            <Input id="email" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="password">Password</Label>
            <Input id="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </div>
          {login.error && (
            <p role="alert" className="rounded-md border border-escalated/40 bg-escalated/10 px-3 py-2 text-sm text-[#f87171]">
              {login.error.message}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={login.isPending}>
            {login.isPending ? "Signing in…" : "Sign in"}
          </Button>
          <p className="text-xs text-muted-foreground">
            Judges can also open the scoring link from their email without signing in.
          </p>
        </form>
      </main>
    </div>
  );
}
