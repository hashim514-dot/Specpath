import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { Nav } from "../components/Nav";
import { useAuth } from "../lib/auth";
import { supabase } from "@/integrations/supabase/client";

export const Route = createFileRoute("/auth")({
  head: () => ({
    meta: [
      { title: "Student login — SpecPath" },
      {
        name: "description",
        content: "Create a student account to save assessment history across devices.",
      },
      { property: "og:title", content: "Student login — SpecPath" },
      {
        property: "og:description",
        content: "Sign in to revisit your saved SpecPath results on any device.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: AuthPage,
});

const input = "mt-1 w-full rounded-md border border-input bg-background px-3 py-2";

function AuthPage() {
  const { user, loading, displayName } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<"sign-in" | "sign-up">("sign-in");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMessage("");
    if (mode === "sign-up") {
      const { data, error } = await supabase.auth.signUp({
        email,
        password,
        options: {
          data: { full_name: name.trim() },
          emailRedirectTo: `${window.location.origin}/auth`,
        },
      });
      if (error) setMessage(error.message);
      else if (data.session) navigate({ to: "/history" });
      else
        setMessage(
          "Account created! Check your email and click the confirmation link before signing in.",
        );
    } else {
      const { error } = await supabase.auth.signInWithPassword({ email, password });
      if (error) setMessage(error.message);
      else navigate({ to: "/history" });
    }
    setBusy(false);
  }

  return (
    <div className="min-h-screen">
      <Nav />
      <main className="mx-auto max-w-md px-4 py-12">
        <section className="rounded-lg border border-border bg-card p-6">
          {loading ? (
            <p className="text-muted-foreground">Checking your account…</p>
          ) : user ? (
            <div>
              <p className="font-mono text-sm text-primary">✓ Signed in</p>
              <h1 className="mt-2 font-display text-2xl font-bold">Welcome, {displayName}</h1>
              <p className="mt-2 text-sm text-muted-foreground">
                Your assessments are saved to this account.
              </p>
              <Link
                to="/history"
                className="mt-5 inline-block rounded-md bg-primary px-5 py-2 font-semibold text-primary-foreground"
              >
                Open my history →
              </Link>
            </div>
          ) : (
            <>
              <p className="font-mono text-sm text-primary">☁ Your results, on every device</p>
              <h1 className="mt-2 font-display text-3xl font-bold">
                {mode === "sign-in" ? "Welcome back" : "Create your account"}
              </h1>
              <p className="mt-2 text-sm text-muted-foreground">
                Sign in to save assessments and revisit every verdict later.
              </p>
              <form onSubmit={submit} className="mt-6 space-y-4 text-sm">
                {mode === "sign-up" && (
                  <label>
                    Your name
                    <input
                      className={input}
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      required
                      minLength={2}
                      autoComplete="name"
                      placeholder="e.g. Alishba Akbar"
                    />
                  </label>
                )}
                <label>
                  Email
                  <input
                    type="email"
                    className={input}
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                    autoComplete="email"
                    placeholder="student@example.com"
                  />
                </label>
                <label>
                  Password
                  <input
                    type="password"
                    className={input}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                    minLength={6}
                    autoComplete={mode === "sign-in" ? "current-password" : "new-password"}
                  />
                </label>
                {message && (
                  <p className="rounded-md bg-muted p-3 text-sm" role="status">
                    {message}
                  </p>
                )}
                <button
                  disabled={busy}
                  className="w-full rounded-md bg-primary px-5 py-3 font-semibold text-primary-foreground disabled:opacity-50"
                >
                  {busy ? "Please wait…" : mode === "sign-in" ? "Sign in" : "Create account"}
                </button>
              </form>
              <button
                onClick={() => {
                  setMode(mode === "sign-in" ? "sign-up" : "sign-in");
                  setMessage("");
                }}
                className="mt-4 w-full text-sm text-primary hover:underline"
              >
                {mode === "sign-in"
                  ? "New student? Create an account"
                  : "Already have an account? Sign in"}
              </button>
            </>
          )}
        </section>
      </main>
    </div>
  );
}
