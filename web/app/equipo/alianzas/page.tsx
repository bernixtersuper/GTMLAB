"use client";

import Link from "next/link";
import { Load, Panel } from "@/components/kit";
import { useApi } from "@/lib/api";
import type { Alliance } from "@/lib/types";

/** Side quest (spec 003 FR-16, spec 005 FR-03): who your ally is. Staff register alliances. */
export default function Alianzas() {
  const state = useApi<Alliance>("/alliance");
  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-3xl sm:text-4xl">Alianzas</h1>
        <p className="mt-3 text-muted-foreground">
          Un equipo aliado comparte con vos lo que cuesta un influencer o un evento: cada uno paga la mitad y recibe su propio alcance.
        </p>
      </div>
      <Load state={state}>
        {(a) =>
          a.ally ? (
            <Panel>
              <p className="text-sm text-muted-foreground">Tu aliado</p>
              <p className="mt-1 font-heading text-2xl">{a.ally.name}</p>
              <Link href="/equipo/lanzar" className="mt-3 inline-block text-sm font-medium hover:underline">
                Usarlo en un lanzamiento →
              </Link>
            </Panel>
          ) : (
            <Panel>
              <p className="font-medium">Todavía no tenés una alianza registrada.</p>
              <p className="mt-1 text-muted-foreground">Hablá con otro equipo y, si se ponen de acuerdo, pasen por la organización para registrarla.</p>
            </Panel>
          )
        }
      </Load>
    </div>
  );
}
