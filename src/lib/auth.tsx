// One shared login state for the whole app. Server functions still verify every request.
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { useRouter } from "@tanstack/react-router";
import type { User } from "@supabase/supabase-js";
import type { QueryClient } from "@tanstack/react-query";
import { supabase } from "@/integrations/supabase/client";

type AuthValue = { user: User | null; loading: boolean; displayName: string };
const AuthContext = createContext<AuthValue>({ user: null, loading: true, displayName: "" });
export const useAuth = () => useContext(AuthContext);

export function AuthProvider({
  children,
  queryClient,
}: {
  children: ReactNode;
  queryClient: QueryClient;
}) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();

  useEffect(() => {
    supabase.auth.getUser().then(({ data }) => {
      setUser(data.user);
      setLoading(false);
    });

    const { data } = supabase.auth.onAuthStateChange((event, session) => {
      if (event !== "SIGNED_IN" && event !== "SIGNED_OUT" && event !== "USER_UPDATED") return;
      setUser(session?.user ?? null);
      setLoading(false);
      router.invalidate();
      if (event !== "SIGNED_OUT") queryClient.invalidateQueries();
    });
    return () => data.subscription.unsubscribe();
  }, [queryClient, router]);

  const metadata = user?.user_metadata as { full_name?: string } | undefined;
  const displayName = metadata?.full_name || user?.email || "";
  return (
    <AuthContext.Provider value={{ user, loading, displayName }}>{children}</AuthContext.Provider>
  );
}
