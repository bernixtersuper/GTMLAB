"use client";

import { Send } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Chips, Failed, Field, Panel, Pill } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { post } from "@/lib/api";
import { dateTime } from "@/lib/format";
import { useResource } from "@/lib/jury";
import { MESSAGE_LINKS, ROLE_ES, type SentMessage, type StaffMessageIn } from "@/lib/staff";
import { cn } from "@/lib/utils";

const NO_LINK = "none";

/** Send a staff message (002/FR-32) to every team or a chosen few. Mentors can send too. */
export function MessagesPanel({ teams, isOrganizer }: { teams: { id: string; name: string }[]; isOrganizer: boolean }) {
  const [body, setBody] = useState("");
  const [level, setLevel] = useState<"info" | "urgent">("info");
  const [all, setAll] = useState(true);
  const [targets, setTargets] = useState<string[]>([]);
  const [link, setLink] = useState(NO_LINK);
  const [busy, setBusy] = useState(false);
  const sent = useResource<SentMessage[]>("/messages");
  const names = Object.fromEntries(teams.map((t) => [t.id, t.name]));

  const len = body.trim().length;
  const can = len >= 2 && len <= 280 && (all || targets.length > 0) && !busy;

  async function send() {
    if (!can) return;
    setBusy(true);
    const msg: StaffMessageIn = {
      body: body.trim(),
      level,
      targets: all ? null : targets,
      link: link === NO_LINK ? null : link,
    };
    try {
      await post("/staff/messages", msg);
      toast.success(all ? "Mensaje enviado a todos los equipos." : `Mensaje enviado a ${targets.length} equipo${targets.length === 1 ? "" : "s"}.`);
      setBody("");
      setTargets([]);
      setLevel("info");
      setLink(NO_LINK);
      sent.reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo enviar.");
    } finally {
      setBusy(false);
    }
  }

  async function withdraw(id: string) {
    try {
      await post(`/organizer/messages/${encodeURIComponent(id)}/withdraw`, {});
      toast.success("Retiraste el mensaje.");
      sent.reload();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo retirar.");
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <Panel className="space-y-5">
        <h3>Nuevo mensaje</h3>
        <Field label="Mensaje" htmlFor="msg-body" hint={`${len}/280 caracteres. Les llega a los equipos en menos de 10 s.`}>
          <Textarea
            id="msg-body"
            value={body}
            maxLength={280}
            onChange={(e) => setBody(e.target.value)}
            placeholder="Ej.: En 15 minutos cierra el checkpoint 2. Subí tu entrega desde Pitch."
          />
        </Field>

        <Field label="Prioridad">
          <div className="flex gap-2">
            {(["info", "urgent"] as const).map((l) => (
              <button
                key={l}
                type="button"
                aria-pressed={level === l}
                onClick={() => setLevel(l)}
                className={cn(
                  "h-9 rounded-full border px-3.5 text-sm font-medium transition-colors",
                  level === l ? "border-primary bg-primary-soft text-primary" : "bg-surface text-muted-foreground hover:bg-muted",
                )}
              >
                {l === "info" ? "Informativo" : "Urgente"}
              </button>
            ))}
          </div>
        </Field>

        <Field label="Para">
          <div className="space-y-3">
            <div className="flex gap-2">
              {[true, false].map((v) => (
                <button
                  key={String(v)}
                  type="button"
                  aria-pressed={all === v}
                  onClick={() => setAll(v)}
                  className={cn(
                    "h-9 rounded-full border px-3.5 text-sm font-medium transition-colors",
                    all === v ? "border-primary bg-primary-soft text-primary" : "bg-surface text-muted-foreground hover:bg-muted",
                  )}
                >
                  {v ? "Todos los equipos" : "Elegir equipos"}
                </button>
              ))}
            </div>
            {!all && (
              <Chips options={teams.map((t) => t.id)} value={targets} onChange={setTargets} render={(id) => names[id] ?? id} />
            )}
          </div>
        </Field>

        <Field label="Link (opcional)" htmlFor="msg-link">
          <Select value={link} onValueChange={setLink}>
            <SelectTrigger id="msg-link" className="w-full sm:w-64">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {MESSAGE_LINKS.map((l) => (
                <SelectItem key={l.value || NO_LINK} value={l.value || NO_LINK}>
                  {l.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>

        <Button onClick={send} disabled={!can}>
          <Send />
          {busy ? "Enviando…" : "Enviar mensaje"}
        </Button>
      </Panel>

      <section className="space-y-3">
        <h3>Enviados</h3>
        {sent.error ? (
          <Failed message={sent.error.message} retry={sent.reload} />
        ) : !sent.data ? (
          <p className="text-muted-foreground">Cargando…</p>
        ) : !sent.data.length ? (
          <p className="text-muted-foreground">Todavía no se mandó ningún mensaje.</p>
        ) : (
          <ul className="space-y-2">
            {sent.data.map((m) => (
              <li key={m.id} className={cn("rounded-xl border bg-surface px-4 py-3", m.withdrawn_at && "opacity-60")}>
                <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
                  {m.level === "urgent" && <Pill tone="warning">Urgente</Pill>}
                  {m.withdrawn_at && <Pill>Retirado</Pill>}
                  <span>{ROLE_ES[m.from_role] ?? m.from_role}{m.sent_by ? ` · ${m.sent_by}` : ""}</span>
                  <span>·</span>
                  <span className="num">{dateTime(m.created_at)}</span>
                </div>
                <p className="mt-1">{m.body}</p>
                <div className="mt-1 flex flex-wrap items-center justify-between gap-2 text-sm text-muted-foreground">
                  <span>
                    {m.targets ? `Para: ${m.targets.map((t) => names[t] ?? t).join(", ")}` : "Para todos"}
                    {m.link && ` · ${MESSAGE_LINKS.find((l) => l.value === m.link)?.label ?? m.link}`}
                  </span>
                  {isOrganizer && !m.withdrawn_at && (
                    <Button variant="ghost" size="xs" onClick={() => withdraw(m.id)}>
                      Retirar
                    </Button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
