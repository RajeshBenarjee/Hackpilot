import { type FormEvent, useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router";
import { homeFor, useLogin, useSession } from "@/api/session";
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
      <div className="relative hidden flex-col justify-end overflow-hidden bg-rail p-12 text-white lg:flex">
        <svg className="absolute inset-0 h-full w-full opacity-[0.07]" aria-hidden>
          <defs>
            <pattern id="track" width="48" height="48" patternUnits="userSpaceOnUse">
              <path d="M0 24h48M12 18v12M36 18v12" stroke="white" strokeWidth="2" />
            </pattern>
          </defs>
          <rect width="100%" height="100%" fill="url(#track)" />
        </svg>
        <p className="relative max-w-md text-3xl leading-tight font-semibold">
          Every team, from first post to final certificate.
        </p>
        <p className="relative mt-3 max-w-md text-white/70">
          Approve what the system proposes, watch arrivals as they happen, and release results when
          judging is done.
        </p>
      </div>
      <main className="flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-sm space-y-5" aria-label="Sign in">
          <div>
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
            <p role="alert" className="text-sm text-escalated">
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
