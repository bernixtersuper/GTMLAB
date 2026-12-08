"use client";

import { useState } from "react";
import { toast } from "sonner";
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
import { Textarea } from "@/components/ui/textarea";
import { post } from "@/lib/api";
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
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button variant={award ? "default" : "destructive"} onClick={submit} disabled={busy}>
            {busy ? "Guardando…" : award ? "Otorgar" : "Revocar"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
