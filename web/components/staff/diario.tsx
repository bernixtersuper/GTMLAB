"use client";

import { Megaphone, RefreshCw, Undo2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Empty, Failed, Field, Panel, Pill } from "@/components/kit";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogConfirmFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { post } from "@/lib/api";
import { dateTime, time } from "@/lib/format";
import { useResource } from "@/lib/jury";
import {
  diarioNarrative,
  FACTOR_MAX,
  FACTOR_MIN,
  usePolled,
  type MarketEvent,
  type MarketEventIn,
} from "@/lib/staff";
import type { Schedule } from "@/lib/types";
import { cn } from "@/lib/utils";

const POLL_MS = 15_000;
const PCT_MIN = Math.round((FACTOR_MIN - 1) * 100);
const PCT_MAX = Math.round((FACTOR_MAX - 1) * 100);
const HEADLINE_MIN = 3;
const HEADLINE_MAX = 200;
const BODY_MAX = 3000;

const factorFmt = new Intl.NumberFormat("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 3 });
/** A whole-number percentage change as a factor, without float noise (-15 → 0.85). */
const toFactor = (pct: number) => (100 + pct) / 100;
const signed = (pct: number) => (pct > 0 ? `+${pct}%` : `${pct}%`);
/** A factor as a signed percentage change, one decimal at most (0.85 → "−15%"). */
const factorPct = (f: number) => {
  const p = Math.round((f - 1) * 1000) / 10;
  return p === 0 ? "0%" : `${p > 0 ? "+" : "−"}${String(Math.abs(p)).replace(".", ",")}%`;
};

/** Diario de la noche (spec 003 FR-14, BR-11). Organisers publish and withdraw; mentors read. */
export function DiarioPanel({ canWrite, teamCount }: { canWrite: boolean; teamCount: number }) {
  const events = usePolled<MarketEvent[]>("/organizer/market/events", POLL_MS);
  const schedule = useResource<Schedule>("/schedule");
  const [withdrawing, setWithdrawing] = useState<MarketEvent | null>(null);

  const list = events.data;
  const budget = usePolled<{ factor: number }>("/organizer/market/budget-factor", POLL_MS);
  const current = budget.data?.factor ?? null;
  const reloadAll = () => {
    events.reload();
    budget.reload();
  };
  const diario = schedule.data?.items.find((i) => i.id === "diario");
  const lastClose = schedule.data?.items.find((i) => i.id === "cierre-l3");
  const closed = !!(lastClose && schedule.data && Date.parse(schedule.data.now) >= Date.parse(lastClose.starts_at));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2>Diario de la noche</h2>
          <p className="mt-1 text-muted-foreground">
            Una noticia de mercado para todos: cambia el presupuesto de los consumidores de cada equipo por igual y les llega
            como caso. Solo afecta los lanzamientos y encuestas que corran después de publicarla.
          </p>
          {diario && (
            <p className="mt-1 text-sm text-muted-foreground">
              Programada a las <span className="num text-foreground">{time(diario.starts_at)}</span>
              {lastClose && (
                <>
                  , antes del cierre del lanzamiento 3 (<span className="num">{time(lastClose.starts_at)}</span>)
                </>
              )}
              .
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={reloadAll}>
            <RefreshCw /> Actualizar
          </Button>
        </div>
      </div>
      {closed && (
        <p className="rounded-lg border border-warning/40 bg-warning-soft/40 px-3 py-2 text-sm text-warning">
          Ya pasó el cierre del lanzamiento 3: una noticia nueva no le cambia ningún lanzamiento a nadie.
        </p>
      )}

      <div className={canWrite ? "grid gap-6 xl:grid-cols-2 xl:items-start" : undefined}>
        {canWrite && <PublishForm teamCount={teamCount} onDone={reloadAll} />}

        <Panel className="space-y-3">
          <h3>Publicadas</h3>
          {current != null && (
            <p>
              <Pill tone={current === 1 ? "neutral" : current < 1 ? "warning" : "success"}>
                Presupuesto hoy: × {factorFmt.format(current)}
              </Pill>
            </p>
          )}
          {events.error && list && <p className="text-sm text-warning">No pudimos actualizar: {events.error.message}</p>}
          {list == null ? (
            events.error ? (
              <Failed message={events.error.message} retry={events.reload} />
            ) : (
              <p className="text-muted-foreground">Cargando…</p>
            )
          ) : !list.length ? (
            <Empty title="Todavía no hay noticias">{canWrite ? "Publicá la primera desde el formulario." : "Las publica la organización."}</Empty>
          ) : (
            <ul className="space-y-2">
              {list.map((e) => (
                <EventRow key={e.id} event={e} canWrite={canWrite} onWithdraw={() => setWithdrawing(e)} />
              ))}
            </ul>
          )}
        </Panel>
      </div>

      {canWrite && (
        <WithdrawDialog
          key={withdrawing?.id ?? "none"}
          event={withdrawing}
          teamCount={teamCount}
          onClose={() => setWithdrawing(null)}
          onDone={reloadAll}
        />
      )}
    </div>
  );
}

function EventRow({ event: e, canWrite, onWithdraw }: { event: MarketEvent; canWrite: boolean; onWithdraw: () => void }) {
  const isWithdrawal = e.withdraws != null;
  const withdrawn = e.withdrawn_by != null;
  return (
    <li className={cn("rounded-lg border px-3 py-2.5", (withdrawn || isWithdrawal) && "bg-muted/40")}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className={cn("font-medium", withdrawn && "text-muted-foreground line-through")}>{e.headline_es}</p>
          <p className="text-sm text-faint">
            #{e.id}, {dateTime(e.published_at)}, {e.published_by}
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          {e.params.factor != null && (
            <span className="num text-sm text-muted-foreground">
              × {factorFmt.format(e.params.factor)} ({factorPct(e.params.factor)})
            </span>
          )}
          {isWithdrawal ? (
            <Pill>Retiro de #{e.withdraws}</Pill>
          ) : withdrawn ? (
            <Pill tone="neutral">Retirada (#{e.withdrawn_by})</Pill>
          ) : (
            <Pill tone="success">Vigente</Pill>
          )}
          {canWrite && !isWithdrawal && !withdrawn && (
            <Button size="xs" variant="outline" onClick={onWithdraw}>
              <Undo2 /> Retirar
            </Button>
          )}
        </div>
      </div>
      {e.body_es && <p className="mt-1 text-sm whitespace-pre-line text-muted-foreground">{e.body_es}</p>}
    </li>
  );
}

const reach = (n: number) => (n > 0 ? `Le llega a los ${n} equipos` : "Le llega a todos los equipos");

function PublishForm({ teamCount, onDone }: { teamCount: number; onDone: () => void }) {
  const [pct, setPct] = useState(-15);
  const [headline, setHeadline] = useState("");
  const [body, setBody] = useState("");
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const factor = toFactor(pct);
  const title = headline.trim();
  const can = pct !== 0 && title.length >= HEADLINE_MIN && !busy;

  const setPctClamped = (v: number) => {
    if (Number.isFinite(v)) setPct(Math.max(PCT_MIN, Math.min(PCT_MAX, Math.round(v))));
  };

  async function publish() {
    if (!can) return;
    setBusy(true);
    setError(null);
    try {
      const body_es = body.trim();
      await post<MarketEvent>("/organizer/market/events", {
        kind: "budget_shift",
        params: { factor },
        headline_es: title,
        body_es,
      } satisfies MarketEventIn);
      toast.success("Publicaste la noticia: ya les llegó a todos los equipos.");
      setHeadline("");
      setBody("");
      setConfirm(false);
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo publicar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel className="space-y-4">
      <h3>Publicar una noticia</h3>
      <Field
        label="Cambio en el presupuesto de los consumidores"
        htmlFor="diario-pct"
        hint={`Entre ${PCT_MIN}% y +${PCT_MAX}%. Se aplica a todas las personas del mercado de cada equipo.`}
      >
        <div className="flex items-center gap-3">
          <input
            type="range"
            aria-label="Cambio en el presupuesto (deslizador)"
            min={PCT_MIN}
            max={PCT_MAX}
            step={1}
            value={pct}
            onChange={(e) => setPctClamped(Number(e.target.value))}
            className="h-2 flex-1 accent-primary"
          />
          <div className="flex items-center gap-1">
            <Input
              id="diario-pct"
              type="number"
              min={PCT_MIN}
              max={PCT_MAX}
              step={1}
              value={pct}
              onChange={(e) => setPctClamped(Number(e.target.value))}
              className="num w-20 text-right"
            />
            <span className="text-muted-foreground">%</span>
          </div>
        </div>
        <p className="num text-sm">
          {signed(pct)} → factor <span className="font-medium">{factorFmt.format(factor)}</span>
          {pct === 0 && <span className="ml-2 font-sans text-warning">Con 0% la noticia no cambia nada.</span>}
        </p>
      </Field>
      <Field label="Titular" htmlFor="diario-headline" hint={`Obligatorio. Es el título del caso que reciben los equipos.`}>
        <Input
          id="diario-headline"
          value={headline}
          maxLength={HEADLINE_MAX}
          onChange={(e) => setHeadline(e.target.value)}
          placeholder="Ej.: Se enfría el consumo: los hogares recortan gastos"
        />
      </Field>
      <Field label="Bajada (opcional)" htmlFor="diario-body" hint="Contexto de la noticia. El impacto en el presupuesto se agrega solo.">
        <Textarea
          id="diario-body"
          value={body}
          maxLength={BODY_MAX}
          onChange={(e) => setBody(e.target.value)}
          placeholder="Ej.: Según una consultora, la inflación de noviembre golpeó el bolsillo de los consumidores jóvenes."
        />
      </Field>

      <CasePreview title={title} factor={factor} body={body} />

      {error && <p className="text-sm text-danger">{error}</p>}
      <div className="flex justify-end">
        <Button onClick={() => setConfirm(true)} disabled={!can}>
          <Megaphone /> Publicar
        </Button>
      </div>

      <Dialog open={confirm} onOpenChange={(o) => !busy && setConfirm(o)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>¿Publicar la noticia?</DialogTitle>
            <DialogDescription>
              {reach(teamCount)} y afecta sus próximos lanzamientos. Queda registrada con tu nombre; no se borra, se puede retirar.
            </DialogDescription>
          </DialogHeader>
          <CasePreview title={title} factor={factor} body={body} />
          {error && <p className="text-sm text-danger">{error}</p>}
          <DialogConfirmFooter
            cancelLabel="Cancelar"
            onCancel={() => setConfirm(false)}
            onConfirm={publish}
            cancelDisabled={busy}
            confirmDisabled={!can}
            confirmLabel={busy ? "Publicando…" : "Publicar"}
          />
        </DialogContent>
      </Dialog>
    </Panel>
  );
}

/** What teams see as their case: the headline as title and the backend's narrative. */
function CasePreview({ title, factor, body }: { title: string; factor: number; body: string }) {
  return (
    <div className="space-y-1 rounded-lg border border-dashed bg-muted/40 px-3 py-2.5">
      <p className="text-sm text-muted-foreground">Así lo reciben los equipos (caso de Mercado)</p>
      <p className="font-medium">{title || <span className="text-faint">Sin titular</span>}</p>
      <p className="text-sm whitespace-pre-line">{diarioNarrative(body, factor)}</p>
    </div>
  );
}

function WithdrawDialog({
  event,
  teamCount,
  onClose,
  onDone,
}: {
  event: MarketEvent | null;
  teamCount: number;
  onClose: () => void;
  onDone: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function withdraw() {
    if (!event) return;
    setBusy(true);
    setError(null);
    try {
      await post<MarketEvent>(`/organizer/market/events/${event.id}/withdraw`, {});
      toast.success("Retiraste la noticia.");
      onDone();
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo retirar.");
      onDone();
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={!!event} onOpenChange={(o) => !o && !busy && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>¿Retirar la noticia?</DialogTitle>
          <DialogDescription>
            «{event?.headline_es}». Se deshace el cambio de {event?.params.factor != null ? factorPct(event.params.factor) : ""} en el presupuesto,
            solo para los lanzamientos y encuestas que corran desde ahora. {reach(teamCount)} como caso. El retiro queda
            registrado; nada se borra.
          </DialogDescription>
        </DialogHeader>
        {error && <p className="text-sm text-danger">{error}</p>}
        <DialogConfirmFooter
          cancelLabel="Cancelar"
          onCancel={onClose}
          onConfirm={withdraw}
          cancelDisabled={busy}
          confirmDisabled={busy}
          confirmLabel={busy ? "Retirando…" : "Retirar"}
        />
      </DialogContent>
    </Dialog>
  );
}
