import { Link, useNavigate } from "@tanstack/react-router";
import { useQueryClient } from "@tanstack/react-query";
import { useAuth } from "../lib/auth";
import { supabase } from "@/integrations/supabase/client";

export function Nav() {
  const cls = "px-3 py-2 rounded-md text-sm font-medium hover:bg-muted";
  const { user, loading, displayName } = useAuth();
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  async function signOut() {
    await queryClient.cancelQueries();
    queryClient.clear();
    await supabase.auth.signOut();
    navigate({ to: "/auth", replace: true });
  }

  return (
    <header className="print:hidden border-b border-border bg-card">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2 px-4 py-3">
        <Link to="/" className="font-display text-xl font-bold">
          Spec<span className="text-primary">Path</span>
        </Link>
        <nav className="flex flex-wrap items-center gap-1">
          <Link
            to="/"
            className={cls}
            activeOptions={{ exact: true }}
            activeProps={{ className: "bg-muted" }}
          >
            Home
          </Link>
          <Link to="/assess" className={cls} activeProps={{ className: "bg-muted" }}>
            Assess
          </Link>
          <Link to="/compare" className={cls} activeProps={{ className: "bg-muted" }}>
            Compare
          </Link>
          <Link to="/history" className={cls} activeProps={{ className: "bg-muted" }}>
            History
          </Link>
          <Link to="/admin" className={cls} activeProps={{ className: "bg-muted" }}>
            Admin
          </Link>
          {!loading &&
            (user ? (
              <span className="ml-1 flex items-center gap-1">
                <span
                  className="hidden max-w-32 truncate px-2 text-xs text-muted-foreground sm:inline"
                  title={displayName}
                >
                  ☁ {displayName}
                </span>
                <button onClick={signOut} className={cls}>
                  Sign out
                </button>
              </span>
            ) : (
              <Link
                to="/auth"
                className={`${cls} border border-primary text-primary`}
                activeProps={{ className: "bg-muted" }}
              >
                Sign in
              </Link>
            ))}
        </nav>
      </div>
    </header>
  );
}
