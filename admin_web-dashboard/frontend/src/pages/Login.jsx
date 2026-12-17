import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Loader2, ShieldCheck, Building2, AlertCircle, Lock } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("admin@cleannode.com");
  const [password, setPassword] = useState("admin123");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    const res = await login(email, password);
    setLoading(false);
    if (res.ok) navigate("/");
    else setError(res.error);
  };

  return (
    <div className="grid min-h-screen w-full lg:grid-cols-2">
      {/* Brand panel */}
      <div className="relative hidden flex-col justify-between overflow-hidden bg-sidebar p-10 text-sidebar-foreground lg:flex">
        <div className="pointer-events-none absolute -right-24 -top-24 size-96 rounded-full bg-sidebar-primary/20 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-24 -left-16 size-80 rounded-full bg-primary/20 blur-3xl" />
        
        {/* Government / Department Header */}
        <div className="relative flex items-center gap-3.5">
          <img
            src="/cleannode_logo.jpg"
            alt="CleanNode Official Logo"
            className="size-12 shrink-0 rounded-xl object-cover ring-2 ring-white/20 shadow-md"
          />
          <div>
            <div className="flex items-center gap-2">
              <p className="text-xl font-bold tracking-tight text-white">CleanNode</p>
              <span className="rounded bg-primary/25 px-1.5 py-0.5 text-[10px] font-bold text-primary ring-1 ring-primary/30">
                ADMIN CONSOLE
              </span>
            </div>
            <p className="text-[11px] font-semibold tracking-wider text-sidebar-foreground/75 uppercase">
              Bruhat Bengaluru Mahanagara Palike (BBMP)
            </p>
          </div>
        </div>

        {/* Center narrative */}
        <div className="relative max-w-lg space-y-4">
          <div className="inline-flex items-center gap-2 rounded-full bg-sidebar-accent/70 px-3 py-1 text-xs text-white/90 ring-1 ring-white/10">
            <Building2 className="size-3.5 text-primary" />
            <span>Public Health &amp; Sanitation Engineering Division</span>
          </div>
          <h1 className="text-3xl font-extrabold leading-tight text-white xl:text-4xl">
            Centralized Municipal Sanitation Command &amp; Predictive Analytics Portal
          </h1>
          <p className="text-sm text-sidebar-foreground/80 leading-relaxed">
            Real-time IoT telemetry, AI-driven Physical Cleanliness Index (PCI) monitoring,
            multisensor anomaly detection, and municipal SLA oversight across monitored BBMP ward facilities.
          </p>

          <div className="rounded-xl border border-white/10 bg-sidebar-accent/40 p-4 text-xs text-sidebar-foreground/80 space-y-2">
            <div className="flex items-center gap-1.5 font-semibold text-white">
              <Lock className="size-3.5 text-amber-400" />
              <span>Restricted Municipal Authority Access</span>
            </div>
            <p className="text-[11px] leading-relaxed text-sidebar-foreground/70">
              This web control console is strictly authorized for Municipal Administrators, Zonal Joint Commissioners,
              and Executive Engineers. Field sanitation supervisors, door inspectors, and cleaning staff must
              authenticate using the <strong>CleanNode Android Mobile Application</strong>.
            </p>
          </div>
        </div>

        {/* Footer verification badge */}
        <div className="relative flex items-center justify-between text-xs text-sidebar-foreground/60 border-t border-sidebar-border pt-4">
          <span className="flex items-center gap-1.5">
            <ShieldCheck className="size-4 text-emerald-400" /> Government of Karnataka · Smart City Mission
          </span>
          <span className="font-mono text-[11px]">v2.4-PROD</span>
        </div>
      </div>

      {/* Form panel */}
      <div className="flex items-center justify-center bg-background p-6">
        <form onSubmit={submit} className="w-full max-w-sm space-y-5" data-testid="login-form">
          <div className="lg:hidden flex items-center gap-3">
            <img
              src="/cleannode_logo.jpg"
              alt="CleanNode Logo"
              className="size-11 shrink-0 rounded-xl object-cover ring-1 ring-border shadow-sm"
            />
            <div>
              <p className="text-lg font-bold">CleanNode</p>
              <p className="text-[10px] font-semibold tracking-wider text-muted-foreground uppercase">
                BBMP Municipal Command
              </p>
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between">
              <h2 className="text-2xl font-bold text-foreground">Sign In</h2>
              <span className="rounded bg-primary/10 px-2 py-0.5 text-[10px] font-bold text-primary uppercase">
                Admin Scope
              </span>
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              BBMP Municipal Authority &amp; City Health Officer Command Access
            </p>
          </div>

          {error ? (
            <div className="flex items-start gap-2 rounded-lg bg-danger/10 p-3 text-sm text-danger" data-testid="login-error">
              <AlertCircle className="size-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          ) : null}

          <div className="space-y-2">
            <Label htmlFor="email">Official Email ID</Label>
            <Input
              id="email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              data-testid="login-email"
              placeholder="admin@cleannode.com"
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="password">Security Password</Label>
            <Input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              data-testid="login-password"
            />
          </div>

          <Button type="submit" className="w-full font-semibold" disabled={loading} data-testid="login-submit">
            {loading ? <Loader2 className="size-4 animate-spin" /> : "Access Municipal Command Console"}
          </Button>

          {/* Scope notice card */}
          <div className="rounded-lg border border-border/80 bg-muted/40 p-3 text-xs text-muted-foreground space-y-1.5">
            <div className="flex items-center justify-between">
              <p className="font-semibold text-foreground">Municipal Administrator Credentials</p>
              <span className="text-[10px] rounded bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 font-bold px-1.5 py-0.2">
                VERIFIED
              </span>
            </div>
            <p className="font-mono text-[11px] text-foreground/80">admin@cleannode.com / admin123</p>
            <p className="text-[10px] text-muted-foreground/90 border-t border-border/50 pt-1">
              * Supervisors &amp; cleaning crews must log in via the <strong>CleanNode Mobile App</strong>.
            </p>
          </div>
        </form>
      </div>
    </div>
  );
}
