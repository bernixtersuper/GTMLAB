"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { getSession } from "@/lib/api";

/**
 * Client-side role guard (004 design §1). Renders children only for a session with one of `roles`;
 * anyone else goes back to `/` (the login routes them home). The server stays the source of truth.
 */
export function RoleGate({ roles, children }: { roles: readonly string[]; children: React.ReactNode }) {
  const router = useRouter();
  const [ok, setOk] = useState(false);
  const key = roles.join(",");
  useEffect(() => {
    const s = getSession();
    if (!s || !key.split(",").includes(s.role)) {
      router.replace("/");
      return;
    }
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the session lives in sessionStorage, read once on mount
    setOk(true);
  }, [router, key]);
  // Children always render (hidden until the check passes) so Next can prerender the segment for
  // instant navigation, like the team shell does.
  return (
    <div hidden={!ok} aria-busy={!ok}>
      {children}
    </div>
  );
}
