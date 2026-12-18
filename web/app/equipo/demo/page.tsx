"use client";

import { ExternalLink, FileUp } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { Field, Load, Panel, Pill, Section, Stat } from "@/components/kit";
import { PitchDialog } from "@/components/reels/publish-dialogs";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api, API_URL, getSession, post, useApi } from "@/lib/api";
import { GALLERY_ENABLED } from "@/lib/features";
import { dateTime, num, pct, usd } from "@/lib/format";
import type { FormState, Launch, MyPitch, Workspace } from "@/lib/types";

const MAX_MB = 20;

function Editor({ ws, onSaved }: { ws: Workspace; onSaved: () => void }) {
  const [v, setV] = useState({
    name: ws.fields.name ?? "",
    tagline: ws.fields.tagline ?? "",
    description: ws.fields.description ?? "",
    landing_url: ws.fields.landing_url ?? "",
  });
  const [busy, setBusy] = useState(false);
  const dirty = (Object.keys(v) as (keyof typeof v)[]).some((k) => v[k] !== (ws.fields[k] ?? ""));
  const badUrl = v.landing_url.trim() !== "" && !/^https?:\/\/\S+\.\S+/.test(v.landing_url.trim());

  async function save() {
    setBusy(true);
    try {
      await post("/workspace", Object.fromEntries(Object.entries(v).map(([k, t]) => [k, t.trim()])));
      toast.success("Página guardada.");
      onSaved();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo guardar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel className="space-y-5">
      <Field label="Nombre de la startup" htmlFor="w-name">
        <Input id="w-name" maxLength={80} value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} />
      </Field>
      <Field label="Pitch en una línea" htmlFor="w-tag" hint={`${v.tagline.length}/160`}>
        <Input id="w-tag" maxLength={160} value={v.tagline} onChange={(e) => setV({ ...v, tagline: e.target.value })} />
      </Field>
      <Field label="Descripción" htmlFor="w-desc">
        <Textarea id="w-desc" rows={5} maxLength={4000} value={v.description} onChange={(e) => setV({ ...v, description: e.target.value })} />
      </Field>
      <Field label="Landing page" htmlFor="w-url" hint={badUrl ? "Tiene que empezar con https://" : undefined}>
        <Input
          id="w-url"
          type="url"
          inputMode="url"
          placeholder="https://"
          aria-invalid={badUrl}
          value={v.landing_url}
          onChange={(e) => setV({ ...v, landing_url: e.target.value })}
        />
      </Field>
      <div className="flex items-center gap-3 border-t pt-5">
        <Button onClick={save} disabled={!dirty || badUrl || busy}>
          {busy ? "Guardando…" : "Guardar"}
        </Button>
        {ws.updated_at && <p className="text-sm text-muted-foreground">Última versión: {dateTime(ws.updated_at)}</p>}
      </div>
    </Panel>
  );
}

function Deck({ ws, onSaved }: { ws: Workspace; onSaved: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);

  async function upload(file: File) {
    if (file.type !== "application/pdf") return toast.error("Subí el deck en PDF.");
    if (file.size > MAX_MB * 1024 * 1024) return toast.error(`El deck pesa más de ${MAX_MB} MB.`);
    setBusy(true);
    try {
      await api("/workspace/deck", { method: "POST", body: file, headers: { "Content-Type": "application/pdf" } });
      toast.success("Deck subido.");
      onSaved();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "No se pudo subir.");
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  async function view() {
    // The deck needs the bearer token, so fetch it and open a blob URL
    const res = await fetch(`${API_URL}/workspace/deck`, { headers: { Authorization: `Bearer ${getSession()?.token}` } });
    if (!res.ok) return toast.error("No se pudo abrir el deck.");
    window.open(URL.createObjectURL(await res.blob()), "_blank", "noopener");
  }

  return (
    <Panel className="flex flex-wrap items-center gap-4">
      <div className="min-w-0 flex-1">
        <p className="font-medium">{ws.has_deck ? "Deck subido" : "Sin deck todavía"}</p>
        <p className="text-muted-foreground">PDF de hasta {MAX_MB} MB. El jurado lo ve. Subir uno nuevo reemplaza el anterior.</p>
      </div>
      <input
        ref={input}
        type="file"
        accept="application/pdf"
        className="hidden"
        onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])}
      />
      {ws.has_deck && (
        <Button variant="outline" onClick={view}>
          <ExternalLink /> Ver
        </Button>
      )}
      <Button variant={ws.has_deck ? "outline" : "default"} onClick={() => input.current?.click()} disabled={busy}>
        <FileUp /> {busy ? "Subiendo…" : ws.has_deck ? "Reemplazar" : "Subir deck"}
      </Button>
    </Panel>
  );
}

/** Spec 006 FR-04: the team chooses what goes to the gallery; the deck and notes stay private until then. */
function GalleryPublish() {
  const my = useApi<MyPitch>("/gallery/pitch");
  const [open, setOpen] = useState(false);
  const p = my.data;
  return (
    <Panel className="flex flex-wrap items-center gap-4">
      <div className="min-w-0 flex-1 space-y-1">
        <Pill tone={p?.published ? "success" : "neutral"}>{p?.published ? "Publicado" : "Sin publicar"}</Pill>
        <p className="text-muted-foreground">{p?.published ? p.pitch_line || "Tu pitch está en la galería." : "Todavía no publicaste tu pitch en la galería."}</p>
      </div>
      <Button onClick={() => setOpen(true)} disabled={!p}>
        {p?.published ? "Editar mi pitch" : "Publicar mi pitch"}
      </Button>
      <PitchDialog open={open} onOpenChange={setOpen} pitch={p} onSaved={my.reload} />
    </Panel>
  );
}

function FromData({ form, launches }: { form: FormState | null; launches: Launch[] }) {
  const f = form?.fields ?? {};
  const last = launches[launches.length - 1];
  return (
    <div className="space-y-3">
      <Panel className="space-y-3">
        <div className="flex items-center gap-2">
          <p className="font-medium">Del producto</p>
          {form && <Pill>Versión {form.version}</Pill>}
        </div>
        <dl className="grid gap-3 sm:grid-cols-2">
          <div>
            <dt className="text-sm text-muted-foreground">Cliente ideal</dt>
            <dd>{f.icp ?? "-"}</dd>
          </div>
          <div>
            <dt className="text-sm text-muted-foreground">Propuesta de valor</dt>
            <dd>{f.value_prop ?? "-"}</dd>
          </div>
          <div>
            <dt className="text-sm text-muted-foreground">Precio</dt>
            <dd className="num">
              {usd(f.price_usd, true)}
              {f.pricing_model && <span className="text-muted-foreground">, {f.pricing_model}</span>}
            </dd>
          </div>
          <div>
            <dt className="text-sm text-muted-foreground">Zonas y canales</dt>
            <dd>
              {(f.zones ?? []).join(", ") || "-"}
              <span className="text-muted-foreground">, {(f.channels ?? []).join(", ") || "-"}</span>
            </dd>
          </div>
        </dl>
      </Panel>
      {last && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Stat tone="accent" label={`Compradores (lanz. ${last.launch_no})`} value={num(last.traction.buyers)} />
          <Stat label="Conversión" value={pct(last.traction.conversion)} />
          <Stat label="CAC" value={usd(last.traction.cac)} />
          <Stat label="PMF" value={last.traction.pmf_pct != null ? pct(last.traction.pmf_pct) : "-"} hint="Muy decepcionados sin el producto" />
        </div>
      )}
      {last && (
        <p className="text-sm text-muted-foreground">
          Estos números son evidencia para el jurado, no son tu puntaje. El jurado decide quién lo hizo mejor.
        </p>
      )}
    </div>
  );
}

export default function Demo() {
  const ws = useApi<Workspace>("/workspace");
  const form = useApi<FormState>("/form");
  const launches = useApi<Launch[]>("/launches");
  return (
    <Load state={ws}>
      {(w) => (
        <div className="space-y-10">
          <div>
            <h1>{w.fields.name || form.data?.fields.name || "Sin nombre"}</h1>
            {w.fields.tagline && <p className="mt-2 text-lg text-muted-foreground">{w.fields.tagline}</p>}
            {w.fields.landing_url && (
              <a href={w.fields.landing_url} target="_blank" rel="noopener noreferrer" className="mt-2 inline-flex items-center gap-1.5 text-foreground underline underline-offset-4 hover:underline">
                {w.fields.landing_url.replace(/^https?:\/\//, "")} <ExternalLink className="size-4" />
              </a>
            )}
          </div>
          <Section title="Deck">
            <Deck ws={w} onSaved={ws.reload} />
          </Section>
          {GALLERY_ENABLED && (
            <Section title="Galería" description="Lo que publicás acá lo ven todos los equipos cuando la organización abra la galería. Lo que no publiques no se muestra.">
              <GalleryPublish key={w.version} />
            </Section>
          )}
          <Section title="Lo que dicen tus datos" description="Se completa solo con tu producto actual y el último lanzamiento.">
            <FromData form={form.data} launches={launches.data ?? []} />
          </Section>
          <Section title="Editar la página" description="Cada guardado queda como versión. El jurado ve la última.">
            <Editor key={w.version} ws={w} onSaved={ws.reload} />
          </Section>
        </div>
      )}
    </Load>
  );
}
