"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { getSession, type Session } from "@/lib/api";

/** Where each token role lands after login (004 FR-12, design §1). */
export function homeFor(role: string | null | undefined): string {
  switch (role) {
    case "team":
      return "/equipo/lab"; // the team shell sends teams without a vertical to /vertical
    case "juror":
      return "/jurado";
    case "organizer":
    case "mentor":
      return "/staff";
    default:
      return "/";
  }
}

/**
 * Client-side guard: returns the session once it's known to have one of `roles`, otherwise
 * redirects (no session → login, wrong role → that role's home). The server stays the source of truth.
 * Null during prerender, the first client render and while redirecting.
 */
export function useRequireRole(roles: readonly string[]): Session | null {
  const router = useRouter();
  const [session, setSession] = useState<Session | null>(null);
  const key = roles.join(",");

  useEffect(() => {
    const s = getSession();
    if (!s) {
      router.replace("/");
      return;
    }
    if (!key.split(",").includes(s.role)) {
      router.replace(homeFor(s.role));
      return;
    }
    // eslint-disable-next-line react-hooks/set-state-in-effect -- session lives in sessionStorage, read once on mount
    setSession(s);
  }, [router, key]);

  return session;
}
