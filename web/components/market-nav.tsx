"use client";

import { Rocket } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useNow, useTeam } from "@/lib/team";
import { cn } from "@/lib/utils";

/** Sub-sections of the Mercado tab (002 FR-15 rev 2, spec 003 design §9). */
const LINKS = [
  { href: "/equipo/metricas", label: "Resultados" },
  { href: "/equipo/mercado", label: "Zonas" },
  { href: "/equipo/canales", label: "Canales" },
  { href: "/equipo/lanzar", label: "Lanzar" },
] as const;

/** True while the team can run its next launch, on the event clock. */
export function useLaunchOpen(): boolean {
  const { launchWindow: w } = useTeam();
  const now = useNow();
  if (!w?.can_launch || !w.closes_at) return false;
  return now == null || now.getTime() < Date.parse(w.closes_at);
}

export function MarketNav() {
  const path = usePathname();
  const open = useLaunchOpen();
  return (
    <nav className="scroll-hint [--hint-bg:var(--background)] -mt-2 mb-8 flex gap-2 overflow-x-auto pb-1" aria-label="Mercado">
      {LINKS.map((l) => {
        const active = path === l.href;
        const launch = l.href === "/equipo/lanzar";
        return (
          <Link
            key={l.href}
            href={l.href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex h-9 shrink-0 items-center gap-1.5 rounded-full border px-4 text-sm font-medium transition-colors",
              active ? "border-section bg-surface-2 text-foreground" : "bg-surface text-muted-foreground hover:bg-muted hover:text-foreground",
            )}
          >
            {launch && <Rocket className="size-3.5" />}
            {l.label}
            {launch && open && !active && <span className="size-1.5 rounded-full bg-brand" aria-label="Ventana abierta" />}
          </Link>
        );
      })}
    </nav>
  );
}
