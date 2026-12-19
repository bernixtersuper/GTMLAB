"use client";

import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogConfirmFooter,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { post } from "@/lib/api";
import { usd } from "@/lib/format";
import type { AchievementNode, AchievementTree, Vertical } from "@/lib/jury";

/** POST /organizer/teams/{team_id}/vertical (FR-04): organiser override, with a reason. */
export function VerticalDialog({
  team,
  current,
  verticals,
  onClose,
  onDone,
}: {
  team: { id: string; name: string } | null;
  current: string | null | undefined;
  verticals: Vertical[];
  onClose: () => void;
  onDone: () => void;
}) {
  const [vertical, setVertical] = useState<string>(current ?? "");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const can = !!vertical && vertical !== current && reason.trim().length >= 3 && !busy;

  async function submit() {
    if (!team || !can) return;
    setBusy(true);
    try {
      await post(`/organizer/teams/${encodeURIComponent(team.id)}/vertical`, { vertical_id: vertical, reason: reason.trim() });
      toast.success(`Cambiaste la vertical de ${team.name}.`);
      onDone();
      onClose();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo cambiar la vertical.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={!!team} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Cambiar la vertical</DialogTitle>
          <DialogDescription>
            {team?.name}. El cambio queda registrado con tu nombre y el motivo; la elección anterior no se borra.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="vertical">Vertical</Label>
            <Select value={vertical} onValueChange={setVertical}>
              <SelectTrigger id="vertical" className="w-full">
                <SelectValue placeholder="Elegí una vertical" />
              </SelectTrigger>
              <SelectContent>
                {verticals.map((v) => (
                  <SelectItem key={v.id} value={v.id}>
                    <span className="size-2 rounded-full" style={{ background: v.accent }} aria-hidden />
                    {v.name_es}
                    {v.id === current && " (actual)"}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="reason">Motivo</Label>
            <Textarea
              id="reason"
              value={reason}
              maxLength={500}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Ej.: el equipo pidió cambiar porque eligió por error"
            />
          </div>
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button onClick={submit} disabled={!can}>
            {busy ? "Guardando…" : "Cambiar vertical"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** POST /organizer/teams/{team_id}/launch-grants (#195): extra launch chances, with a reason. */
export function LaunchGrantDialog({
  team,
  onClose,
  onDone,
}: {
  team: { id: string; name: string; launches_done?: number; extra_launches?: number } | null;
  onClose: () => void;
  onDone: () => void;
}) {
  const [extra, setExtra] = useState("1");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const can = reason.trim().length >= 3 && !busy;
  const total = 3 + (team?.extra_launches ?? 0);

  async function submit() {
    if (!team || !can) return;
    setBusy(true);
    try {
      await post(`/organizer/teams/${encodeURIComponent(team.id)}/launch-grants`, { extra: Number(extra), reason: reason.trim() });
      toast.success(`Le diste ${extra === "1" ? "una chance" : `${extra} chances`} de lanzamiento a ${team.name}.`);
      onDone();
      onClose();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo dar la chance.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={!!team} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Dar chances de lanzamiento</DialogTitle>
          <DialogDescription>
            {team?.name}: hizo {team?.launches_done ?? 0} de {total} lanzamientos. La chance se puede usar en la ventana actual y suma
            al total. Nunca abre un lanzamiento después del último cierre. Queda registrada con tu nombre y el motivo, y no se
            puede deshacer.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="extra">Chances</Label>
            <Select value={extra} onValueChange={setExtra}>
              <SelectTrigger id="extra" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {["1", "2", "3"].map((n) => (
                  <SelectItem key={n} value={n}>
                    {n === "1" ? "1 chance" : `${n} chances`}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="grant-reason">Motivo</Label>
            <Textarea
              id="grant-reason"
              value={reason}
              maxLength={500}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Ej.: perdió el lanzamiento 1 porque la vertical quedó mal tomada"
            />
          </div>
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button onClick={submit} disabled={!can}>
            {busy ? "Guardando…" : "Dar chance"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** POST /organizer/teams/{team_id}/cash (#196): add, remove or set a team's cash, with a reason. */
export function CashDialog({
  team,
  onClose,
  onDone,
}: {
  team: { id: string; name: string; cash_usd?: number } | null;
  onClose: () => void;
  onDone: () => void;
}) {
  const [mode, setMode] = useState<"add" | "remove" | "set">("add");
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const value = Number(amount);
  const can = amount.trim() !== "" && Number.isFinite(value) && value >= 0 && reason.trim().length >= 3 && !busy;
  const now = team?.cash_usd ?? 0;
  const after = mode === "add" ? now + value : mode === "remove" ? now - value : value;
  const fmt = (n: number) => usd(Math.round(n * 100) / 100);

  async function submit() {
    if (!team || !can) return;
    setBusy(true);
    try {
      const r = await post<{ cash_usd: number }>(`/organizer/teams/${encodeURIComponent(team.id)}/cash`, {
        mode,
        amount_usd: value,
        reason: reason.trim(),
      });
      toast.success(`Caja de ${team.name}: ${usd(r.cash_usd)}.`);
      onDone();
      onClose();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo ajustar la caja.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={!!team} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Ajustar la caja</DialogTitle>
          <DialogDescription>
            {team?.name}: hoy tiene {fmt(now)}. El ajuste queda como un movimiento más en su caja, con tu motivo; nada se borra.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="cash-mode">Qué hacer</Label>
            <Select value={mode} onValueChange={(v) => setMode(v as typeof mode)}>
              <SelectTrigger id="cash-mode" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="add">Sumar plata</SelectItem>
                <SelectItem value="remove">Restar plata</SelectItem>
                <SelectItem value="set">Fijar el saldo</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="cash-amount">{mode === "set" ? "Saldo nuevo (USD)" : "Monto (USD)"}</Label>
            <Input id="cash-amount" type="number" min={0} step="0.01" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
            {can && <p className="text-sm text-muted-foreground">Queda en {fmt(after)}.</p>}
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="cash-reason">Motivo</Label>
            <Textarea
              id="cash-reason"
              value={reason}
              maxLength={300}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Ej.: devolvemos el gasto del lanzamiento 1, que salió mal por la vertical"
            />
          </div>
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button onClick={submit} disabled={!can}>
            {busy ? "Guardando…" : "Ajustar caja"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Award or revoke a staff node (FR-07). Returns the new tree from the server. */
export function AwardDialog({
  teamId,
  target,
  onClose,
  onDone,
}: {
  teamId: string;
  target: { node: AchievementNode; action: "award" | "revoke" } | null;
  onClose: () => void;
  onDone: (tree: AchievementTree) => void;
}) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const award = target?.action === "award";

  async function submit() {
    if (!target) return;
    setBusy(true);
    try {
      const tree = await post<AchievementTree>(
        `/organizer/teams/${encodeURIComponent(teamId)}/achievements/${encodeURIComponent(target.node.id)}/${target.action}`,
        note.trim() ? { note: note.trim() } : {},
      );
      toast.success(award ? `Otorgaste “${target.node.title_es}”.` : `Revocaste “${target.node.title_es}”.`);
      setNote("");
      onDone(tree);
      onClose();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo guardar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={!!target} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{award ? "Otorgar logro" : "Revocar logro"}</DialogTitle>
          <DialogDescription>
            {target?.node.title_es}. {award ? target?.node.how_es : "Queda registrado; el otorgamiento anterior no se borra."}
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-1.5">
          <Label htmlFor="note">Nota (opcional)</Label>
          <Textarea
            id="note"
            value={note}
            maxLength={500}
            onChange={(e) => setNote(e.target.value)}
            placeholder={award ? "Ej.: grabaron el reel en el stand de BOTR" : "Ej.: se otorgó al equipo equivocado"}
          />
        </div>
        <DialogConfirmFooter
          cancelLabel="Cancelar"
          onCancel={onClose}
          onConfirm={submit}
          confirmDisabled={busy}
          confirmLabel={busy ? "Guardando…" : award ? "Otorgar" : "Revocar"}
        />
      </DialogContent>
    </Dialog>
  );
}
