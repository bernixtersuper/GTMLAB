"use client";

import { Handshake, RefreshCw, Unlink } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { Empty, Failed, Pill } from "@/components/kit";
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
import { usePolled, type Alliance } from "@/lib/staff";

const POLL_MS = 15_000;
const REASON_MAX = 500;

type TeamRef = { id: string; name: string };

/** Alliances (spec 003 FR-16, BR-12, OQ-09). Organisers register and dissolve; mentors read. */
export function AlliancesPanel({ canWrite, teams }: { canWrite: boolean; teams: TeamRef[] }) {
  const alliances = usePolled<Alliance[]>("/organizer/alliances", POLL_MS);
  const [registering, setRegistering] = useState(false);
  const [dissolving, setDissolving] = useState<Alliance | null>(null);

  const list = alliances.data;
  // One alliance per team for the night (OQ-09): teams in an active one can't be picked again
  const allied = useMemo(() => new Set((list ?? []).filter((a) => a.active).flatMap((a) => a.teams.map((t) => t.id))), [list]);
  const free = teams.filter((t) => !allied.has(t.id));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2>Alianzas</h2>
          <p className="mt-1 text-muted-foreground">
            Las arreglan los equipos en persona y las registra la organización. Una por equipo en toda la noche. Su único efecto:
            pueden compartir una compra de influencer o evento y cada uno paga la mitad. No juntan mercado, caja ni datos.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={alliances.reload}>
            <RefreshCw /> Actualizar
          </Button>
          {canWrite && (
            <Button size="sm" onClick={() => setRegistering(true)} disabled={!list || free.length < 2}>
              <Handshake /> Registrar alianza
            </Button>
          )}
        </div>
      </div>
      {alliances.error && list && <p className="text-sm text-warning">No pudimos actualizar: {alliances.error.message}</p>}

      {list == null ? (
        alliances.error ? (
          <Failed message={alliances.error.message} retry={alliances.reload} />
        ) : (
          <p className="py-10 text-center text-muted-foreground">Cargando…</p>
        )
      ) : !list.length ? (
        <Empty title="Todavía no hay alianzas">
          {canWrite ? "Cuando dos equipos se pongan de acuerdo, registrala acá." : "Las registra la organización."}
        </Empty>
      ) : (
        <div className="overflow-x-auto rounded-xl border bg-surface">
          <Table className="text-base">
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead className="pl-4">Equipos</TableHead>
                <TableHead>Registrada</TableHead>
                <TableHead>Estado</TableHead>
                {canWrite && <TableHead className="pr-4 text-right" />}
              </TableRow>
            </TableHeader>
            <TableBody>
              {list.map((a) => (
                <TableRow key={a.id}>
                  <TableCell className="pl-4">
                    <span className={a.active ? "font-medium" : "text-muted-foreground"}>
                      {a.teams[0].name} <span className="text-muted-foreground">+</span> {a.teams[1].name}
                    </span>
                    <span className="num block text-sm text-faint">
                      {a.teams[0].id} · {a.teams[1].id}
                    </span>
                  </TableCell>
                  <TableCell className="text-muted-foreground">{dateTime(a.created_at)}</TableCell>
                  <TableCell>{a.active ? <Pill tone="success">Activa</Pill> : <Pill>Disuelta</Pill>}</TableCell>
                  {canWrite && (
                    <TableCell className="pr-4 text-right">
                      {a.active && (
                        <Button size="xs" variant="outline" onClick={() => setDissolving(a)}>
                          <Unlink /> Disolver
                        </Button>
                      )}
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      {canWrite && (
        <>
          <RegisterDialog
            key={registering ? "open" : "closed"}
            open={registering}
            teams={free}
            onClose={() => setRegistering(false)}
            onDone={alliances.reload}
          />
          <DissolveDialog
            key={dissolving?.id ?? "none"}
            alliance={dissolving}
            onClose={() => setDissolving(null)}
            onDone={alliances.reload}
          />
        </>
      )}
    </div>
  );
}

/** POST /organizer/alliances. The server re-checks OQ-09 and answers 409 (or 404) with the reason. */
function RegisterDialog({
  open,
  teams,
  onClose,
  onDone,
}: {
  open: boolean;
  teams: TeamRef[];
  onClose: () => void;
  onDone: () => void;
}) {
  const [a, setA] = useState("");
  const [b, setB] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const name = (id: string) => teams.find((t) => t.id === id)?.name ?? id;
  const can = !!a && !!b && a !== b && !busy;

  async function submit() {
    if (!can) return;
    setBusy(true);
    setError(null);
    try {
      await post<Alliance>("/organizer/alliances", { team_a: a, team_b: b });
      toast.success(`Registraste la alianza entre ${name(a)} y ${name(b)}.`);
      onDone();
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo registrar la alianza.");
      onDone(); // someone else may have allied one of them: refresh the lists
    } finally {
      setBusy(false);
    }
  }

  const pick = (id: string, value: string, set: (v: string) => void, other: string, label: string) => (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      <Select
        value={value}
        onValueChange={(v) => {
          set(v);
          setError(null);
        }}
      >
        <SelectTrigger id={id} className="w-full">
          <SelectValue placeholder="Elegí un equipo" />
        </SelectTrigger>
        <SelectContent>
          {teams
            .filter((t) => t.id !== other)
            .map((t) => (
              <SelectItem key={t.id} value={t.id}>
                {t.name}
              </SelectItem>
            ))}
        </SelectContent>
      </Select>
    </div>
  );

  return (
    <Dialog open={open} onOpenChange={(o) => !o && !busy && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Registrar alianza</DialogTitle>
          <DialogDescription>
            Solo aparecen los equipos que todavía no tienen alianza. Es una por equipo en toda la noche y queda registrada con tu
            nombre.
          </DialogDescription>
        </DialogHeader>
        <div className="grid gap-4 sm:grid-cols-2">
          {pick("al-a", a, setA, b, "Equipo")}
          {pick("al-b", b, setB, a, "Se alía con")}
        </div>
        {error && <p className="text-sm text-danger">{error}</p>}
        <DialogFooter>
          <Button variant="ghost" onClick={onClose} disabled={busy}>
            Cancelar
          </Button>
          <Button onClick={submit} disabled={!can}>
            {busy ? "Guardando…" : "Registrar alianza"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** POST /organizer/alliances/{id}/dissolve, with a required reason. Launches already run keep their split. */
function DissolveDialog({ alliance, onClose, onDone }: { alliance: Alliance | null; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const can = !!alliance && reason.trim().length > 0 && !busy;

  async function submit() {
    if (!alliance || !can) return;
    setBusy(true);
    setError(null);
    try {
      await post<Alliance>(`/organizer/alliances/${alliance.id}/dissolve`, { reason: reason.trim() });
      toast.success("Disolviste la alianza.");
      onDone();
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "No se pudo disolver la alianza.");
      onDone();
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={!!alliance} onOpenChange={(o) => !o && !busy && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Disolver la alianza</DialogTitle>
          <DialogDescription>
            {alliance && `${alliance.teams[0].name} + ${alliance.teams[1].name}. `}
            Es para deshacer un registro equivocado. Los lanzamientos que ya corrieron mantienen el costo compartido; desde ahora
            ya no pueden compartir compras. Queda registrado con tu nombre y el motivo.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-1.5">
          <Label htmlFor="al-reason">Motivo</Label>
          <Textarea
            id="al-reason"
            value={reason}
            maxLength={REASON_MAX}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Ej.: la registramos con el equipo equivocado"
          />
        </div>
        {error && <p className="text-sm text-danger">{error}</p>}
        <DialogFooter>
          <Button variant="ghost" onClick={onClose} disabled={busy}>
            Cancelar
          </Button>
          <Button variant="destructive" onClick={submit} disabled={!can}>
            {busy ? "Disolviendo…" : "Disolver"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
