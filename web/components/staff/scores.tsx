"use client";

import { Lock, LockOpen, RefreshCw, Scale } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { Chips, Empty, Failed, Panel, Pill } from "@/components/kit";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { post } from "@/lib/api";
import { dateTime } from "@/lib/format";
import { useResource } from "@/lib/jury";
import { usePolled, type Rubric, type Scoreboard, type Tiebreak } from "@/lib/staff";
import { cn } from "@/lib/utils";

const POLL_MS = 10_000;

const twoDp = new Intl.NumberFormat("es-AR", { minimumFractionDigits: 0, maximumFractionDigits: 2 });
const score = (n: number | null | undefined) => (n == null ? "—" : twoDp.format(n));

/** Column header for a criterion: drops the parenthetical and the part after " y ", so it fits on one line. */
const shortTitle = (t: string) => t.replace(/\s*\(.*?\)/g, "").split(/\s+y\s+/)[0].trim() || t;

/** Horizontal scroller that fades the edge where more columns are hidden (the phone scroll cue). */
function ScrollFade({ children, className }: { children: React.ReactNode; className?: string }) {
  const box = useRef<HTMLDivElement>(null);
  const [edge, setEdge] = useState({ left: false, right: false });
  useEffect(() => {
    // The Table component renders its own overflow container: that is the element that scrolls
    const el = box.current?.querySelector<HTMLElement>('[data-slot="table-container"]');
    if (!el) return;
    const measure = () => {
      const left = el.scrollLeft > 1;
      const right = el.scrollLeft + el.clientWidth < el.scrollWidth - 1;
      setEdge((e) => (e.left === left && e.right === right ? e : { left, right }));
    };
    measure();
    el.addEventListener("scroll", measure, { passive: true });
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    if (el.firstElementChild) ro.observe(el.firstElementChild);
    return () => {
      el.removeEventListener("scroll", measure);
      ro.disconnect();
    };
  }, []);
  return (
    <div ref={box} className={cn("relative overflow-hidden rounded-xl border bg-surface", className)}>
      {children}
      <div
        aria-hidden
        className={cn("pointer-events-none absolute inset-y-0 left-0 w-8 bg-gradient-to-r from-surface to-transparent transition-opacity", edge.left ? "opacity-100" : "opacity-0")}
      />
      <div
        aria-hidden
        data-testid="scroll-hint-right"
        className={cn("pointer-events-none absolute inset-y-0 right-0 w-10 bg-gradient-to-l from-surface to-transparent transition-opacity", edge.right ? "opacity-100" : "opacity-0")}
      />
    </div>
  );
}

const pairKey = (a: string, b: string) => [a, b].sort().join("|");

/** Scores board (spec 003 FR-04, FR-05). Organisers close/reopen and record tie-breaks; mentors read. */
export function ScoresPanel({ canWrite }: { canWrite: boolean }) {
  const board = usePolled<Scoreboard>("/organizer/scores", POLL_MS);
  const tiebreaks = usePolled<Tiebreak[]>("/organizer/tiebreaks", POLL_MS);
  const rubric = useResource<Rubric>("/jury/rubric");
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [breaking, setBreaking] = useState<[string, string] | null>(null);

  const data = board.data;
  const names = useMemo(() => Object.fromEntries((data?.teams ?? []).map((t) => [t.id, t.name])), [data]);
  const nameOf = (id: string) => names[id] ?? id;
  const criteria = rubric.data?.criteria ?? Object.keys(data?.teams.find((t) => t.total != null)?.by_criterion ?? {}).map((id) => ({ id, title_es: id }));

  // Teams in a tie nobody broke yet, to highlight their rows
  const unresolved = useMemo(() => {
    const s = new Set<string>();
    for (const t of data?.tie_details ?? []) if (!t.resolved) t.teams.forEach((id) => s.add(id));
    return s;
  }, [data]);
  const tied = useMemo(() => new Set((data?.ties ?? []).map(([a, b]) => pairKey(a, b))), [data]);

  const reloadAll = () => {
    board.reload();
    tiebreaks.reload();
  };

  async function toggleClosed() {
    if (!data) return;
    setBusy(true);
    try {
      await post(`/organizer/scores/${data.closed ? "reopen" : "close"}`, {});
      toast.success(data.closed ? "Reabriste el puntaje: el jurado puede volver a cambiar notas." : "Cerraste el puntaje.");
      setConfirm(false);
      board.reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo cambiar.");
    } finally {
      setBusy(false);
    }
  }

  if (!data)
    return board.error ? (
      <Failed message={board.error.message} retry={board.reload} />
    ) : (
      <p className="py-10 text-center text-muted-foreground">Cargando…</p>
    );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2>Puntajes</h2>
            {data.closed ? <Pill tone="warning">Puntaje cerrado</Pill> : <Pill tone="success">Puntaje abierto</Pill>}
          </div>
          <p className="mt-1 text-muted-foreground">
            Promedio de las planillas completas de cada jurado. Empates: {score(rubric.data?.tie_margin ?? 2)} puntos o menos de
            diferencia. Se actualiza solo cada 10 s.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={reloadAll}>
            <RefreshCw /> Actualizar
          </Button>
          {canWrite && (
            <Button variant={data.closed ? "outline" : "destructive"} size="sm" onClick={() => setConfirm(true)}>
              {data.closed ? <LockOpen /> : <Lock />}
              {data.closed ? "Reabrir" : "Cerrar puntaje"}
            </Button>
          )}
        </div>
      </div>
      {board.error && <p className="text-sm text-warning">No pudimos actualizar: {board.error.message}</p>}

      <ScrollFade>
        <Table className="text-base">
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="w-12 pl-4 text-right">#</TableHead>
              <TableHead>Equipo</TableHead>
              <TableHead className="text-right">Total</TableHead>
              {criteria.map((c) => (
                <TableHead key={c.id} className="text-right" title={c.title_es}>
                  <span aria-hidden>{shortTitle(c.title_es)}</span>
                  <span className="sr-only">{c.title_es}</span>
                </TableHead>
              ))}
              <TableHead className="pr-4 text-right">Jurados</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.teams.map((t, i) => {
              const scored = t.total != null; // the server ranks unscored teams last
              const rank = i + 1;
              const flag = unresolved.has(t.id);
              return (
                <TableRow key={t.id} className={cn(flag && "bg-warning-soft/60 hover:bg-warning-soft")}>
                  <TableCell className="num pl-4 text-right text-muted-foreground">{scored ? rank : "—"}</TableCell>
                  <TableCell>
                    <span className="flex items-center gap-2">
                      <span className="font-medium">{t.name}</span>
                      {flag && <Pill tone="warning">Empate</Pill>}
                    </span>
                    <span className="num text-sm text-faint">{t.id}</span>
                  </TableCell>
                  <TableCell className="num text-right font-heading text-lg">
                    {scored ? score(t.total) : <span className="font-sans text-sm text-muted-foreground">Sin planillas completas</span>}
                  </TableCell>
                  {criteria.map((c) => (
                    <TableCell key={c.id} className="num text-right text-muted-foreground">
                      {score(t.by_criterion[c.id])}
                    </TableCell>
                  ))}
                  <TableCell className="num pr-4 text-right">{t.jurors_scored}</TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </ScrollFade>
      {criteria.length > 0 && (
        <p className="-mt-3 text-sm text-faint sm:hidden">Deslizá la tabla para ver las notas por criterio.</p>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel className="space-y-3">
          <h3>Empates</h3>
          {!data.tie_details.length ? (
            <p className="text-muted-foreground">No hay empates en el tablero.</p>
          ) : (
            <ul className="space-y-2">
              {data.tie_details.map((t) => (
                <li
                  key={pairKey(...t.teams)}
                  className={cn("rounded-lg border px-3 py-2.5", !t.resolved && "border-warning/40 bg-warning-soft/40")}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium">
                      {nameOf(t.teams[0])} <span className="text-muted-foreground">vs</span> {nameOf(t.teams[1])}
                      <span className="num ml-2 text-sm text-muted-foreground">dif. {score(t.diff)}</span>
                    </span>
                    {t.resolved ? (
                      <Pill tone="success">Desempatado</Pill>
                    ) : canWrite ? (
                      <Button size="xs" onClick={() => setBreaking(t.teams)}>
                        <Scale /> Desempatar
                      </Button>
                    ) : (
                      <Pill tone="warning">Sin desempatar</Pill>
                    )}
                  </div>
                  {t.resolved && (
                    <p className="mt-1 text-sm text-muted-foreground">
                      Gana <span className="text-foreground">{nameOf(t.winner ?? "")}</span>. {t.reason}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel className="space-y-3">
          <h3>Desempates registrados</h3>
          {tiebreaks.data == null ? (
            tiebreaks.error ? (
              <Failed message={tiebreaks.error.message} retry={tiebreaks.reload} />
            ) : (
              <p className="text-muted-foreground">Cargando…</p>
            )
          ) : !tiebreaks.data.length ? (
            <Empty title="Todavía no hay desempates">Se registran desde la lista de empates.</Empty>
          ) : (
            <ul className="space-y-2">
              {tiebreaks.data.map((tb) => (
                <li key={tb.id} className="rounded-lg border px-3 py-2.5">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="font-medium">{tb.teams.map(nameOf).join(" · ")}</span>
                    <span className="text-sm text-faint">
                      {dateTime(tb.created_at)} · {tb.created_by}
                    </span>
                  </div>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Gana <span className="text-foreground">{nameOf(tb.winner)}</span>. {tb.reason}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      {canWrite && (
        <>
          <Dialog open={confirm} onOpenChange={setConfirm}>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>{data.closed ? "¿Reabrir el puntaje?" : "¿Cerrar el puntaje?"}</DialogTitle>
                <DialogDescription>
                  {data.closed
                    ? "El jurado vuelve a poder cargar y cambiar notas."
                    : "El jurado ya no va a poder cargar ni cambiar notas hasta que lo reabras. Las notas cargadas quedan como están."}
                </DialogDescription>
              </DialogHeader>
              <DialogFooter>
                <Button variant="ghost" onClick={() => setConfirm(false)}>
                  Cancelar
                </Button>
                <Button variant={data.closed ? "default" : "destructive"} onClick={toggleClosed} disabled={busy}>
                  {busy ? "Guardando…" : data.closed ? "Reabrir" : "Cerrar puntaje"}
                </Button>
              </DialogFooter>
            </DialogContent>
          </Dialog>
          <TiebreakDialog
            key={breaking ? pairKey(...breaking) : "none"}
            pair={breaking}
            tied={tied}
            teams={data.teams.filter((t) => t.total != null).map((t) => ({ id: t.id, name: t.name }))}
            onClose={() => setBreaking(null)}
            onDone={reloadAll}
          />
        </>
      )}
    </div>
  );
}

/**
 * POST /organizer/tiebreaks (FR-05). Starts from a tied pair; other teams tied with every selected
 * one can join (a three-way tie). The server rejects (409) teams that aren't all tied right now.
 */
function TiebreakDialog({
  pair,
  tied,
  teams,
  onClose,
  onDone,
}: {
  pair: [string, string] | null;
  tied: Set<string>;
  teams: { id: string; name: string }[];
  onClose: () => void;
  onDone: () => void;
}) {
  const [extra, setExtra] = useState<string[]>([]);
  const [winner, setWinner] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const name = (id: string) => teams.find((t) => t.id === id)?.name ?? id;

  const selected = pair ? [...pair, ...extra] : [];
  const tiedWithAll = (id: string, with_: string[]) => with_.every((o) => o === id || tied.has(pairKey(id, o)));
  const base = pair ? [...pair] : [];
  // Candidates: tied with both teams of the pair; each extra must also be tied with the other extras
  const candidates = pair ? teams.map((t) => t.id).filter((id) => !base.includes(id) && tiedWithAll(id, base)) : [];
  const can = !!pair && selected.includes(winner) && reason.trim().length > 0 && !busy;

  function toggleExtras(next: string[]) {
    const ok = next.filter((id) => tiedWithAll(id, [...base, ...next]));
    setExtra(ok);
    if (winner && ![...base, ...ok].includes(winner)) setWinner("");
  }

  async function submit() {
    if (!can) return;
    setBusy(true);
    try {
      await post("/organizer/tiebreaks", { teams: selected, winner, reason: reason.trim() });
      toast.success(`Registraste el desempate: gana ${name(winner)}.`);
      onDone();
      onClose();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo registrar el desempate.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={!!pair} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Desempatar</DialogTitle>
          <DialogDescription>
            El jurado rediscute Adaptabilidad y decide. Queda registrado con tu nombre y el motivo; no se borra.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <p>
            <span className="text-muted-foreground">Equipos: </span>
            <span className="font-medium">{selected.map(name).join(" · ")}</span>
          </p>
          {candidates.length > 0 && (
            <div className="space-y-1.5">
              <Label>También empatados con los dos (opcional)</Label>
              <Chips options={candidates} value={extra} onChange={toggleExtras} render={name} />
            </div>
          )}
          <div className="space-y-1.5">
            <Label htmlFor="tb-winner">Ganador</Label>
            <Select value={winner} onValueChange={setWinner}>
              <SelectTrigger id="tb-winner" className="w-full">
                <SelectValue placeholder="Elegí el equipo que gana" />
              </SelectTrigger>
              <SelectContent>
                {selected.map((id) => (
                  <SelectItem key={id} value={id}>
                    {name(id)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="tb-reason">Motivo</Label>
            <Textarea
              id="tb-reason"
              value={reason}
              maxLength={2000}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Ej.: en Adaptabilidad, su pivot del lanzamiento 2 estuvo mejor sostenido con evidencia"
            />
          </div>
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button onClick={submit} disabled={!can}>
            {busy ? "Guardando…" : "Registrar desempate"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
