"use client";

import { Ban, Check, Copy, KeyRound, Pencil, Plus, Printer, RefreshCw, ShieldAlert, Trash2, UserCheck, Wifi } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Failed, Panel, Pill, Stat } from "@/components/kit";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogConfirmFooter,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { api, post, useApi } from "@/lib/api";
import { dateTime } from "@/lib/format";
import type { IssuedCode, SecurityStatus, StaffAccount, TeamAccount, TrustedNetworks } from "@/lib/staff";

const ROLE_LABEL: Record<string, string> = { juror: "Jurado", mentor: "Mentor" };

async function copy(text: string, ok: string) {
  try {
    await navigator.clipboard.writeText(text);
    toast.success(ok);
  } catch {
    toast.error("No se pudo copiar. Seleccioná el texto y copialo a mano.");
  }
}

/** The one place a code is shown. It is gone once this closes (the server keeps only a hash). */
function CodeDialog({ issued, onClose }: { issued: IssuedCode | null; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  return (
    <Dialog
      open={!!issued}
      onOpenChange={(o) => {
        if (!o) {
          setCopied(false);
          onClose();
        }
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{issued?.title}</DialogTitle>
          <DialogDescription>{issued?.name}</DialogDescription>
        </DialogHeader>
        <p
          data-testid="issued-code"
          className="num select-all rounded-xl border bg-surface-2 px-4 py-5 text-center text-3xl font-semibold tracking-[0.25em] sm:text-4xl"
        >
          {issued?.code}
        </p>
        <p role="alert" className="rounded-lg border border-warning/30 bg-warning-soft px-3 py-2 text-warning">
          Anotalo ahora: no se vuelve a mostrar. Si se pierde, generás uno nuevo y el anterior deja de servir.
        </p>
        <DialogFooter>
          <Button
            variant="outline"
            onClick={async () => {
              if (!issued) return;
              await copy(issued.code, "Copiaste el código.");
              setCopied(true);
            }}
          >
            {copied ? <Check /> : <Copy />}
            {copied ? "Copiado" : "Copiar código"}
          </Button>
          <Button onClick={onClose}>Listo, lo anoté</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

const esc = (s: string) => s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

/** Full list of fresh team codes, shown once: copy all or print one sheet to hand out. */
type BulkRow = { id: string; name: string; code: string; role?: string };
type Bulk = { teams: BulkRow[]; staff: BulkRow[] };

function BulkDialog({ bulk, onClose }: { bulk: Bulk | null; onClose: () => void }) {
  const list = bulk ? [...bulk.teams, ...bulk.staff.map((p) => ({ ...p, name: `${p.name} (${ROLE_LABEL[p.role ?? ""]?.toLowerCase() ?? "staff"})` }))] : null;
  const text = (list ?? []).map((t) => `${t.name}: ${t.code}`).join("\n");
  function print() {
    const w = window.open("", "_blank", "width=720,height=900");
    if (!w) return toast.error("El navegador bloqueó la ventana de impresión.");
    const rows = (list ?? [])
      .map((t) => `<tr><td>${esc(t.name)}</td><td class="c">${esc(t.code)}</td></tr>`)
      .join("");
    w.document.write(
      `<!doctype html><meta charset="utf-8"><title>Códigos de equipo</title><style>body{font:16px system-ui;margin:32px}` +
        `table{border-collapse:collapse;width:100%}td{border-bottom:1px solid #ccc;padding:10px 8px}` +
        `.c{font:600 22px ui-monospace,monospace;letter-spacing:.15em;text-align:right}</style>` +
        `<h1>Códigos de equipo</h1><p>Un código por equipo. Es personal: no lo compartan.</p><table>${rows}</table>`,
    );
    w.document.close();
    w.focus();
    w.print();
  }
  return (
    <Dialog open={!!list} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{bulk?.staff.length ? "Códigos nuevos para equipos y staff" : "Códigos nuevos para todos los equipos"}</DialogTitle>
          <DialogDescription>Los códigos anteriores ya no sirven y las sesiones abiertas se cerraron.</DialogDescription>
        </DialogHeader>
        <ul className="max-h-[50dvh] divide-y overflow-y-auto rounded-xl border bg-surface">
          {(list ?? []).map((t) => (
            <li key={t.id} className="flex items-center justify-between gap-3 px-3 py-2">
              <span className="min-w-0 truncate">{t.name}</span>
              <span className="num shrink-0 text-lg font-semibold tracking-[0.15em]">{t.code}</span>
            </li>
          ))}
        </ul>
        <p role="alert" className="rounded-lg border border-warning/30 bg-warning-soft px-3 py-2 text-warning">
          Anotalos ahora: no se vuelven a mostrar.
        </p>
        <DialogFooter>
          <Button variant="outline" onClick={() => copy(text, "Copiaste todos los códigos.")}>
            <Copy /> Copiar todo
          </Button>
          <Button variant="outline" onClick={print}>
            <Printer /> Imprimir
          </Button>
          <Button onClick={onClose}>Listo</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

type Confirm = { title: string; body: string; label: string; destructive?: boolean; run: () => Promise<void> };

function ConfirmDialog({ confirm, onClose }: { confirm: Confirm | null; onClose: () => void }) {
  const [busy, setBusy] = useState(false);
  return (
    <Dialog open={!!confirm} onOpenChange={(o) => !o && !busy && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{confirm?.title}</DialogTitle>
          <DialogDescription>{confirm?.body}</DialogDescription>
        </DialogHeader>
        <DialogConfirmFooter
          cancelLabel="Cancelar"
          onCancel={onClose}
          confirmDisabled={busy}
          confirmLabel={busy ? "Un momento…" : confirm?.label}
          onConfirm={async () => {
            if (!confirm) return;
            setBusy(true);
            try {
              await confirm.run();
              onClose();
            } catch (e) {
              toast.error(e instanceof Error ? e.message : "No se pudo completar.");
            } finally {
              setBusy(false);
            }
          }}
        />
      </DialogContent>
    </Dialog>
  );
}

function RenameDialog({ team, onClose, onDone }: { team: TeamAccount | null; onClose: () => void; onDone: () => void }) {
  const [name, setName] = useState(team?.name ?? "");
  const [busy, setBusy] = useState(false);
  const can = name.trim().length > 0 && name.trim() !== team?.name && !busy;
  async function submit() {
    if (!team || !can) return;
    setBusy(true);
    try {
      await post(`/organizer/teams/${encodeURIComponent(team.id)}/rename`, { name: name.trim() });
      toast.success("Cambiaste el nombre del equipo.");
      onDone();
      onClose();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo cambiar el nombre.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog open={!!team} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Cambiar el nombre del equipo</DialogTitle>
          <DialogDescription>Es el nombre que se ve en los paneles y en la galería.</DialogDescription>
        </DialogHeader>
        <div className="space-y-1.5">
          <Label htmlFor="team-name">Nombre</Label>
          <Input id="team-name" value={name} maxLength={80} onChange={(e) => setName(e.target.value)} />
        </div>
        <DialogConfirmFooter
          cancelLabel="Cancelar"
          onCancel={onClose}
          confirmDisabled={!can}
          confirmLabel={busy ? "Guardando…" : "Guardar"}
          onConfirm={submit}
        />
      </DialogContent>
    </Dialog>
  );
}

function NewTeamDialog({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: (r: TeamAccount & { code: string }) => void }) {
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const can = name.trim().length > 0 && !busy;
  async function submit() {
    if (!can) return;
    setBusy(true);
    try {
      const r = await post<TeamAccount & { code: string }>("/organizer/teams", { name: name.trim() });
      setName("");
      onDone(r);
      onClose();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo crear el equipo.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog open={open} onOpenChange={(o) => !o && !busy && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Nuevo equipo</DialogTitle>
          <DialogDescription>Se crea con el próximo número libre y un código que se muestra una sola vez.</DialogDescription>
        </DialogHeader>
        <div className="space-y-1.5">
          <Label htmlFor="new-team-name">Nombre</Label>
          <Input
            id="new-team-name"
            value={name}
            maxLength={80}
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && submit()}
          />
        </div>
        <DialogConfirmFooter
          cancelLabel="Cancelar"
          onCancel={onClose}
          confirmDisabled={!can}
          confirmLabel={busy ? "Creando…" : "Crear equipo"}
          onConfirm={submit}
        />
      </DialogContent>
    </Dialog>
  );
}

function Hint({ hint }: { hint: string | null }) {
  return <span className="num text-sm text-faint">código ••••{hint ?? "??"}</span>;
}

const lastLogin = (iso: string | null) => (iso ? `Último ingreso ${dateTime(iso)}` : "Todavía no ingresó");

function Row({
  name,
  meta,
  hint,
  status,
  login,
  actions,
}: {
  name: React.ReactNode;
  meta?: string;
  hint: string | null;
  status: "active" | "disabled";
  login: string | null;
  actions: React.ReactNode;
}) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3">
      <div className="min-w-0 flex-1 basis-56">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium">{name}</span>
          {status === "disabled" && <Pill tone="danger">Desactivada</Pill>}
          {meta && <Pill>{meta}</Pill>}
        </div>
        <p className="mt-0.5 flex flex-wrap gap-x-3 text-sm text-muted-foreground">
          <Hint hint={hint} />
          <span>{lastLogin(login)}</span>
        </p>
      </div>
      <div className="flex flex-wrap gap-2">{actions}</div>
    </li>
  );
}

/** "Cuentas" tab (#157): team codes, jurors and mentors. Organisers only. */
export function AccountsPanel({ verticalNames }: { verticalNames: Record<string, string> }) {
  const teams = useApi<TeamAccount[]>("/organizer/teams/accounts");
  const staff = useApi<StaffAccount[]>("/organizer/staff");
  const security = useApi<SecurityStatus>("/organizer/security");
  const nets = useApi<TrustedNetworks>("/organizer/trusted-networks");
  const [issued, setIssued] = useState<IssuedCode | null>(null);
  const [bulk, setBulk] = useState<Bulk | null>(null);
  const [confirm, setConfirm] = useState<Confirm | null>(null);
  const [renaming, setRenaming] = useState<TeamAccount | null>(null);
  const [newTeam, setNewTeam] = useState(false);
  const [name, setName] = useState("");
  const [role, setRole] = useState<"juror" | "mentor">("juror");
  const [creating, setCreating] = useState(false);

  const reloadAll = () => {
    teams.reload();
    staff.reload();
    security.reload();
    nets.reload();
  };

  async function trustMine() {
    try {
      await post("/organizer/trusted-networks/mine", { label: "Wifi del evento" });
      toast.success("Marcaste tu red actual como red del evento.");
      nets.reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo guardar la red.");
    }
  }

  async function untrust(id: number, cidr: string) {
    try {
      await api(`/organizer/trusted-networks/${id}`, { method: "DELETE" });
      toast.success(`Sacaste ${cidr} de las redes del evento.`);
      nets.reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo sacar la red.");
    }
  }

  async function create() {
    setCreating(true);
    try {
      const r = await post<StaffAccount & { code: string }>("/organizer/staff", { role, name: name.trim() });
      setIssued({ title: `Código de ${ROLE_LABEL[role].toLowerCase()} nuevo`, name: r.name, code: r.code });
      setName("");
      reloadAll();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo crear la cuenta.");
    } finally {
      setCreating(false);
    }
  }

  const rotate = (path: string, who: string, kind: string) =>
    setConfirm({
      title: `¿Generar un código nuevo para ${who}?`,
      body: "El código anterior deja de servir y se cierran sus sesiones abiertas. El nuevo se muestra una sola vez.",
      label: "Generar código",
      run: async () => {
        const r = await post<{ code: string }>(path, {});
        setIssued({ title: `Código nuevo (${kind})`, name: who, code: r.code });
        reloadAll();
      },
    });

  const toggle = (path: string, who: string, disabled: boolean) =>
    setConfirm({
      title: disabled ? `¿Reactivar a ${who}?` : `¿Desactivar a ${who}?`,
      body: disabled
        ? "Vuelve a poder ingresar con su código actual."
        : "No va a poder ingresar y se cierran sus sesiones abiertas. Su historial (puntajes, mensajes) se conserva.",
      label: disabled ? "Reactivar" : "Desactivar",
      destructive: !disabled,
      run: async () => {
        await post(`${path}/${disabled ? "enable" : "disable"}`, {});
        toast.success(disabled ? `Reactivaste a ${who}.` : `Desactivaste a ${who}.`);
        reloadAll();
      },
    });

  const rotateAll = () =>
    setConfirm({
      title: "¿Generar códigos nuevos para todos los equipos?",
      body: "Todos los códigos de equipo cambian y se cierran todas las sesiones. Vas a ver la lista completa una sola vez para repartirla.",
      label: "Generar para todos",
      destructive: true,
      run: async () => {
        const r = await post<{ teams: BulkRow[] }>("/organizer/teams/rotate-all", {});
        setBulk({ teams: r.teams, staff: [] });
        reloadAll();
      },
    });

  const rotateEverything = () =>
    setConfirm({
      title: "¿Rotar todos los códigos (equipos, jurados y mentores)?",
      body: "Cambian todos los códigos menos el de administración y se cierran todas las sesiones, incluidas las de jurados y mentores. Vas a ver la lista completa una sola vez para repartirla.",
      label: "Rotar todo",
      destructive: true,
      run: async () => {
        setBulk(await post<Bulk>("/organizer/accounts/rotate-all", {}));
        reloadAll();
      },
    });

  const sec = security.data;
  return (
    <div className="space-y-8">
      <div>
        <h2>Cuentas</h2>
        <p className="mt-1 text-muted-foreground">
          Códigos de equipos, jurados y mentores. Los códigos se guardan cifrados: solo se ven al crearlos o renovarlos.
        </p>
      </div>

      {sec && (
        <div className="grid gap-3 sm:grid-cols-3">
          <Stat label="Ingresos fallidos (1 h)" value={sec.failed_logins_1h} hint={`${sec.failed_logins_24h} en 24 h`} tone={sec.failed_logins_1h > 20 ? "warning" : undefined} />
          <Stat
            label="Intentos sobre el admin (24 h)"
            value={sec.organizer_failed_24h}
            tone={sec.organizer_alert ? "danger" : undefined}
            hint={sec.last_failed_at ? `Último fallo ${dateTime(sec.last_failed_at)}` : "Sin fallos"}
          />
          {sec.flood_alert && (
            <p role="alert" className="flex items-start gap-2 rounded-xl border border-warning/30 bg-warning-soft px-4 py-3 text-warning sm:col-span-3">
              <ShieldAlert className="mt-0.5 size-5 shrink-0" />
              Hay muchos ingresos fallidos en el último minuto ({sec.failed_logins_1m}). Cada IP se limita sola; si sigue, revisá el tráfico.
            </p>
          )}
          {sec.organizer_alert && (
            <p role="alert" className="flex items-start gap-2 rounded-xl border border-danger/30 bg-danger-soft px-4 py-3 text-danger">
              <ShieldAlert className="mt-0.5 size-5 shrink-0" />
              Alguien probó códigos con formato de administrador. Si no fuiste vos, rotá el código del admin desde la consola.
            </p>
          )}
        </div>
      )}

      <section className="space-y-3" aria-labelledby="acc-nets">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h3 id="acc-nets">Red del evento</h3>
          <Button variant="outline" size="sm" className="max-sm:h-auto max-sm:py-2 max-sm:whitespace-normal" onClick={trustMine} disabled={!nets.data || nets.data.my_ip_trusted}>
            <Wifi /> Marcar mi red actual como red del evento
          </Button>
        </div>
        <p className="text-sm text-muted-foreground">
          En el wifi del lugar casi todos comparten una IP pública. Las redes marcadas acá tienen un límite de intentos fallidos mucho más alto y
          bloqueos cortos. Conectate al wifi del evento y marcala antes de abrir las puertas.
          {nets.data && (
            <>
              {" "}
              Tu IP ahora: <span className="num">{nets.data.my_ip}</span>
              {nets.data.my_ip_trusted ? " (red del evento)." : "."}
            </>
          )}
        </p>
        {nets.error ? (
          <Failed message={nets.error} retry={nets.reload} />
        ) : nets.data && nets.data.networks.length > 0 ? (
          <ul className="divide-y rounded-xl border bg-surface">
            {nets.data.networks.map((n) => (
              <li key={n.cidr} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                <div className="min-w-0">
                  <span className="num font-medium">{n.cidr}</span>
                  {n.label && <span className="ml-2 text-sm text-muted-foreground">{n.label}</span>}
                  <p className="text-sm text-muted-foreground">Ingresos fallidos (5 min): {n.failed_5m}</p>
                </div>
                {n.id != null ? (
                  <Button variant="ghost" size="sm" onClick={() => untrust(n.id as number, n.cidr)}>
                    <Trash2 /> Sacar
                  </Button>
                ) : (
                  <Pill>Config</Pill>
                )}
              </li>
            ))}
          </ul>
        ) : (
          nets.data && <p className="rounded-xl border border-dashed px-5 py-4 text-center text-muted-foreground">Todavía no marcaste ninguna red.</p>
        )}
      </section>

      <section className="space-y-3" aria-labelledby="acc-teams">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h3 id="acc-teams">Equipos</h3>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" onClick={() => setNewTeam(true)}>
              <Plus /> Nuevo equipo
            </Button>
            <Button variant="outline" size="sm" onClick={rotateAll}>
              <RefreshCw /> Generar códigos nuevos para todos
            </Button>
            <Button variant="outline" size="sm" onClick={rotateEverything}>
              <RefreshCw /> Rotar todo (equipos y staff)
            </Button>
          </div>
        </div>
        {teams.error ? (
          <Failed message={teams.error} retry={teams.reload} />
        ) : !teams.data ? (
          <p className="py-6 text-center text-muted-foreground">Cargando…</p>
        ) : (
          <ul className="divide-y rounded-xl border bg-surface">
            {teams.data.map((t) => (
              <Row
                key={t.id}
                name={
                  <>
                    {t.name} <span className="num text-sm font-normal text-faint">{t.id}</span>
                  </>
                }
                meta={t.vertical_id ? (verticalNames[t.vertical_id] ?? t.vertical_id) : undefined}
                hint={t.code_hint}
                status={t.status}
                login={t.last_login_at}
                actions={
                  <>
                    <Button variant="outline" size="sm" onClick={() => rotate(`/organizer/teams/${encodeURIComponent(t.id)}/rotate-code`, t.name, "equipo")}>
                      <KeyRound /> Nuevo código
                    </Button>
                    <Button variant="ghost" size="icon" aria-label={`Cambiar el nombre de ${t.name}`} onClick={() => setRenaming(t)}>
                      <Pencil />
                    </Button>
                    <Button variant="ghost" size="sm" onClick={() => toggle(`/organizer/teams/${encodeURIComponent(t.id)}`, t.name, t.status === "disabled")}>
                      {t.status === "disabled" ? <UserCheck /> : <Ban />}
                      {t.status === "disabled" ? "Reactivar" : "Desactivar"}
                    </Button>
                  </>
                }
              />
            ))}
          </ul>
        )}
      </section>

      <section className="space-y-3" aria-labelledby="acc-staff">
        <h3 id="acc-staff">Jurados y mentores</h3>
        <Panel className="space-y-3">
          <p className="font-medium">Nuevo jurado / mentor</p>
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (name.trim() && !creating) void create();
            }}
          >
            <div className="min-w-48 flex-1 space-y-1.5">
              <Label htmlFor="staff-name">Nombre</Label>
              <Input id="staff-name" value={name} maxLength={80} placeholder="Ej.: Lucía Pérez" onChange={(e) => setName(e.target.value)} />
            </div>
            <div className="w-40 space-y-1.5">
              <Label htmlFor="staff-role">Rol</Label>
              <Select value={role} onValueChange={(v) => setRole(v as "juror" | "mentor")}>
                <SelectTrigger id="staff-role" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="juror">Jurado</SelectItem>
                  <SelectItem value="mentor">Mentor</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <Button type="submit" disabled={!name.trim() || creating}>
              <Plus /> {creating ? "Creando…" : "Crear cuenta"}
            </Button>
          </form>
        </Panel>
        {staff.error ? (
          <Failed message={staff.error} retry={staff.reload} />
        ) : !staff.data ? (
          <p className="py-6 text-center text-muted-foreground">Cargando…</p>
        ) : staff.data.length === 0 ? (
          <p className="rounded-xl border border-dashed px-5 py-6 text-center text-muted-foreground">Todavía no hay jurados ni mentores.</p>
        ) : (
          <ul className="divide-y rounded-xl border bg-surface">
            {staff.data.map((s) => (
              <Row
                key={s.id}
                name={s.name}
                meta={ROLE_LABEL[s.role]}
                hint={s.code_hint}
                status={s.status}
                login={s.last_login_at}
                actions={
                  <>
                    <Button variant="outline" size="sm" onClick={() => rotate(`/organizer/staff/${encodeURIComponent(s.id)}/rotate-code`, s.name, ROLE_LABEL[s.role].toLowerCase())}>
                      <KeyRound /> Nuevo código
                    </Button>
                    <Button variant="ghost" size="sm" onClick={() => toggle(`/organizer/staff/${encodeURIComponent(s.id)}`, s.name, s.status === "disabled")}>
                      {s.status === "disabled" ? <UserCheck /> : <Ban />}
                      {s.status === "disabled" ? "Reactivar" : "Desactivar"}
                    </Button>
                  </>
                }
              />
            ))}
          </ul>
        )}
        <p className="text-sm text-muted-foreground">
          Las cuentas no se borran: los puntajes y mensajes de cada jurado quedan en el historial. La cuenta de administración se maneja solo desde la consola de AWS.
        </p>
      </section>

      <CodeDialog issued={issued} onClose={() => setIssued(null)} />
      <BulkDialog bulk={bulk} onClose={() => setBulk(null)} />
      <ConfirmDialog confirm={confirm} onClose={() => setConfirm(null)} />
      <NewTeamDialog
        key={newTeam ? "open" : "closed"}
        open={newTeam}
        onClose={() => setNewTeam(false)}
        onDone={(r) => {
          setIssued({ title: "Código del equipo nuevo", name: `${r.name} (${r.id})`, code: r.code });
          reloadAll();
        }}
      />
      <RenameDialog key={renaming?.id ?? "none"} team={renaming} onClose={() => setRenaming(null)} onDone={reloadAll} />
    </div>
  );
}
