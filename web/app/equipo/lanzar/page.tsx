"use client";

import { AlertTriangle, Check, Rocket } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Empty, Failed, Field, Loading, Panel, Section } from "@/components/kit";
import { MarketNav } from "@/components/market-nav";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogConfirmFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { ApiError, post, useApi } from "@/lib/api";
import { num, time, usd } from "@/lib/format";
import { costLines, hasSpend, SHARED_FACTOR, totalPay, warningsKey } from "@/lib/launch";
import { clock, useNow, useTeam } from "@/lib/team";
import type { Alliance, ApproachReply, ChannelBuy, ChannelCatalogue, FormState, Launch, LaunchBudget, LaunchWindow } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * Launch builder (spec 003 FR-17, FR-16, design §2.4, §9): budget per channel, influencer and
 * event picks, optional shared buys with the ally, cost preview against cash, then a
 * confirmation. The engine decides the traction; this page only previews the cost.
 */

type Ally = { id: string; name: string } | null;

const toUsd = (s: string) => {
  const n = Number(s.replace(",", "."));
  return Number.isFinite(n) && n > 0 ? n : 0;
};

function WindowCard({ w }: { w: LaunchWindow }) {
  const now = useNow();
  const ms = w.closes_at && now ? Date.parse(w.closes_at) - now.getTime() : null;
  return (
    <Panel className="grid grid-cols-2 gap-4 sm:grid-cols-3">
      <div>
        <p className="text-sm text-muted-foreground">Próximo lanzamiento</p>
        <p className="num mt-0.5 font-heading text-2xl">
          {w.next_launch_no ?? "-"}
          <span className="text-base text-muted-foreground"> de {w.max_launches}</span>
        </p>
        {w.window_no != null && <p className="mt-0.5 text-sm text-muted-foreground">Ventana {w.window_no} de {w.windows ?? 3}</p>}
      </div>
      <div>
        <p className="text-sm text-muted-foreground">{w.closes_at ? (w.next_opens_at ? `Próxima chance a las ${time(w.closes_at)}` : `Cierran los lanzamientos a las ${time(w.closes_at)}`) : "Cierre"}</p>
        <p className={cn("num mt-0.5 font-heading text-2xl", ms != null && ms < 15 * 60_000 && "text-warning")}>
          {ms == null ? "-" : ms > 0 ? clock(ms) : w.next_opens_at ? "Desbloqueada" : "Cerrada"}
        </p>
      </div>
      <div className="col-span-2 sm:col-span-1">
        <p className="text-sm text-muted-foreground">Caja disponible</p>
        <p className="num mt-0.5 font-heading text-2xl">{usd(w.cash_usd)}</p>
      </div>
    </Panel>
  );
}

/** Why the team can't launch now, in the same words as the server (launches.py `refusal`). */
function closedReason(w: LaunchWindow, now: Date | null): string | null {
  if (w.next_launch_no == null) return `Ya hiciste los ${w.max_launches} lanzamientos. Mirá cómo te fue en Resultados.`;
  if (!w.open || !w.closes_at) return "Ya cerraron los lanzamientos. Mirá cómo te fue en Resultados.";
  if (now && now.getTime() >= Date.parse(w.closes_at))
    return w.next_opens_at
      ? `A las ${time(w.closes_at)} se desbloqueó una chance más de lanzar. Actualizando…`
      : `Los lanzamientos cerraron a las ${time(w.closes_at)}. Mirá cómo te fue en Resultados.`;
  if (w.launched_in_window)
    return w.next_opens_at
      ? `Ya usaste las chances de lanzar que tenés por ahora. La próxima se desbloquea a las ${time(w.next_opens_at)}.`
      : "Ya usaste todas tus chances de lanzar: mirá cómo te fue en Resultados.";
  return null;
}

function ShareToggle({ id, ally, cost, on, onChange }: { id: string; ally: Ally; cost: number; on: boolean; onChange: (v: boolean) => void }) {
  if (!ally) return null;
  return (
    <label htmlFor={`share-${id}`} className="flex items-start gap-2.5 border-t pt-3 text-sm">
      <Checkbox id={`share-${id}`} checked={on} onCheckedChange={(v) => onChange(v === true)} className="mt-0.5" />
      <span>
        Compartir con {ally.name}
        <span className="block text-muted-foreground">
          {on ? `Pagás ${usd(cost * SHARED_FACTOR)} en vez de ${usd(cost)}. Cada equipo recibe su propio alcance.` : `Cada equipo paga la mitad: ${usd(cost * SHARED_FACTOR)}.`}
        </span>
      </span>
    </label>
  );
}

function PickButton({ on, onClick }: { on: boolean; onClick: () => void }) {
  return (
    <Button size="sm" variant={on ? "default" : "outline"} onClick={onClick} aria-pressed={on} className="shrink-0">
      {on ? (
        <>
          <Check /> Elegido
        </>
      ) : (
        "Sumar"
      )}
    </Button>
  );
}

function toggleBuy(list: ChannelBuy[], id: string): ChannelBuy[] {
  return list.some((b) => b.id === id) ? list.filter((b) => b.id !== id) : [...list, { id }];
}

function setShared(list: ChannelBuy[], id: string, ally: Ally, on: boolean): ChannelBuy[] {
  return list.map((b) => (b.id === id ? { id, shared_with: on && ally ? ally.id : null } : b));
}

function Influencers({
  cat,
  zones,
  allZones,
  picked,
  ally,
  deals,
  onChange,
}: {
  cat: ChannelCatalogue;
  zones: string[];
  allZones: string[];
  picked: ChannelBuy[];
  ally: Ally;
  deals: ApproachReply[];
  onChange: (v: ChannelBuy[]) => void;
}) {
  const [interest, setInterest] = useState("all");
  const [zone, setZone] = useState("all");
  const interests = [...new Map(cat.influencers.map((i) => [i.interest, i.interest_label_es])).entries()].sort((a, b) =>
    a[1].localeCompare(b[1], "es"),
  );
  const reaches = (izones: string[] | null, z: string) => izones == null || izones.includes(z);
  const outside = (izones: string[] | null) => izones != null && !izones.some((z) => zones.includes(z));
  const shown = cat.influencers.filter(
    (i) =>
      (interest === "all" || i.interest === interest) &&
      (zone === "all" || (zone === "mine" ? !outside(i.zones) : reaches(i.zones, zone))),
  );

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Interés" htmlFor="f-interest">
          <Select value={interest} onValueChange={setInterest}>
            <SelectTrigger id="f-interest" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Todos los intereses</SelectItem>
              {interests.map(([id, label]) => (
                <SelectItem key={id} value={id}>
                  {label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <Field label="Zona" htmlFor="f-zone">
          <Select value={zone} onValueChange={setZone}>
            <SelectTrigger id="f-zone" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Todas las zonas</SelectItem>
              {zones.length > 0 && <SelectItem value="mine">Donde vendés</SelectItem>}
              {allZones.map((z) => (
                <SelectItem key={z} value={z}>
                  {z}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
      </div>

      {shown.length === 0 && <Empty title="Ningún influencer con ese filtro" />}
      <div className="grid gap-3 md:grid-cols-2">
        {shown.map((i) => {
          const buy = picked.find((b) => b.id === i.id);
          const off = outside(i.zones);
          const deal = deals.find((d) => d.influencer_id === i.id);
          return (
            <Panel key={i.id} className={cn("space-y-3 p-4", buy && "border-section")}>
              <div className="flex items-start gap-3">
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{i.name}</p>
                  <p className="text-sm text-muted-foreground">
                    {i.interest_label_es}, {i.tier === "nano" ? "Nano" : "Micro"}, {num(i.followers)} seguidores
                  </p>
                </div>
                <PickButton on={!!buy} onClick={() => onChange(toggleBuy(picked, i.id))} />
              </div>
              <dl className="grid grid-cols-2 gap-2 text-sm">
                <div>
                  <dt className="text-muted-foreground">Costo</dt>
                  <dd className="num font-medium">
                    {deal ? (
                      <>
                        {usd(deal.price_usd ?? i.cost_usd)} <span className="text-xs font-normal text-success">acuerdo</span> <s className="text-xs font-normal text-muted-foreground">{usd(i.cost_usd)}</s>
                      </>
                    ) : (
                      usd(i.cost_usd)
                    )}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Alcance estimado</dt>
                  <dd className="num font-medium">{num(i.est_reach)} personas</dd>
                </div>
                <div className="col-span-2">
                  <dt className="text-muted-foreground">Comunidad en</dt>
                  <dd>{i.zones == null ? "Todo el país" : i.zones.join(", ")}</dd>
                </div>
              </dl>
              {off && (
                <p className="flex items-start gap-2 text-sm text-warning">
                  <AlertTriangle className="mt-0.5 size-4 shrink-0" />
                  Su comunidad está fuera de tus zonas: no le llega a nadie.
                </p>
              )}
              {buy && (
                <ShareToggle
                  id={i.id}
                  ally={ally}
                  cost={i.cost_usd}
                  on={!!buy.shared_with}
                  onChange={(on) => onChange(setShared(picked, i.id, ally, on))}
                />
              )}
            </Panel>
          );
        })}
      </div>
    </div>
  );
}

function Events({
  cat,
  zones,
  picked,
  ally,
  onChange,
}: {
  cat: ChannelCatalogue;
  zones: string[];
  picked: ChannelBuy[];
  ally: Ally;
  onChange: (v: ChannelBuy[]) => void;
}) {
  return (
    <div className="grid gap-3 md:grid-cols-2">
      {cat.events.map((e) => {
        const buy = picked.find((b) => b.id === e.id);
        const off = !zones.includes(e.zone);
        return (
          <Panel key={e.id} className={cn("space-y-3 p-4", buy && "border-section")}>
            <div className="flex items-start gap-3">
              <div className="min-w-0 flex-1">
                <p className="font-medium">{e.label_es}</p>
                <p className="text-sm text-muted-foreground">
                  {e.zone}, {usd(e.cost_usd)}, {num(e.reach)} personas de 18 a 25
                </p>
              </div>
              <PickButton on={!!buy} onClick={() => onChange(toggleBuy(picked, e.id))} />
            </div>
            {off && (
              <p className="flex items-start gap-2 text-sm text-warning">
                <AlertTriangle className="mt-0.5 size-4 shrink-0" />
                <span>
                  Es en {e.zone}, donde no vendés: no le llega a nadie.{" "}
                  <Link href="/equipo/mercado" className="underline underline-offset-4">
                    Sumá la zona
                  </Link>
                </span>
              </p>
            )}
            {buy && (
              <ShareToggle id={e.id} ally={ally} cost={e.cost_usd} on={!!buy.shared_with} onChange={(on) => onChange(setShared(picked, e.id, ally, on))} />
            )}
          </Panel>
        );
      })}
    </div>
  );
}

function Builder({ w, cat, form, ally, deals, onLaunched }: { w: LaunchWindow; cat: ChannelCatalogue; form: FormState; ally: Ally; deals: ApproachReply[]; onLaunched: () => void }) {
  const router = useRouter();
  const { session, refresh } = useTeam();
  const now = useNow();
  const [ig, setIg] = useState("");
  const [tt, setTt] = useState("");
  // FR-14: an accepted deal is already a channel in this launch (the team can still drop it).
  const [influencers, setInfluencers] = useState<ChannelBuy[]>(() => deals.map((d) => ({ id: d.influencer_id })));
  const dealFactors = Object.fromEntries(deals.map((d) => [d.influencer_id, d.price_factor ?? 1]));
  const [events, setEvents] = useState<ChannelBuy[]>([]);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const budget: LaunchBudget = { instagram_usd: toUsd(ig), tiktok_usd: toUsd(tt), influencers, events };
  const lines = costLines(budget, cat, dealFactors);
  const total = totalPay(lines);
  const zones = form.fields.zones ?? [];
  const closed = closedReason(w, now);
  const expired = !!w.closes_at && !!now && now.getTime() >= Date.parse(w.closes_at);
  // The window ran out while the page was open: ask the server whether the next one has opened.
  useEffect(() => {
    if (expired) onLaunched();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [expired, w.closes_at]);
  // Launches stack: window n allows n in total (plus organizer grants), so unused ones carry over.
  const available =
    w.available ?? (w.window_no != null && w.next_launch_no != null ? Math.min(w.window_no, w.max_launches) - w.launches_done : 0);
  const extra = w.extra_launches ?? 0;
  const noCanvas = form.version === 0;
  const short = total > w.cash_usd;
  const blocked = closed ?? (noCanvas ? "Primero completá el canvas en el Lab." : null);
  const why = blocked ?? (!hasSpend(budget) ? "Poné presupuesto en al menos un canal." : short ? `No te alcanza la caja: tenés ${usd(w.cash_usd)} y esto cuesta ${usd(total)}.` : null);

  async function launch() {
    setBusy(true);
    setError(null);
    try {
      const body: LaunchBudget = {
        ...budget,
        influencers: influencers.map((b) => (b.shared_with ? b : { id: b.id })),
        events: events.map((b) => (b.shared_with ? b : { id: b.id })),
      };
      const l = await post<Launch>("/launches", body);
      try {
        if (l.warnings?.length) sessionStorage.setItem(warningsKey(session?.team_id, l.launch_no), JSON.stringify(l.warnings));
      } catch {
        /* private mode: the warnings show only in the toast */
      }
      toast.success(`Lanzamiento ${l.launch_no} listo: ${num(l.traction.buyers)} compradores.`, {
        description: l.warnings?.length ? l.warnings.join(" ") : undefined,
      });
      await refresh();
      onLaunched();
      router.push("/equipo/metricas");
    } catch (e) {
      setError(e instanceof ApiError || e instanceof Error ? e.message : "No se pudo lanzar.");
      setBusy(false);
    }
  }

  const adInput = (id: "instagram" | "tiktok", value: string, set: (v: string) => void) => {
    const ad = cat.ads.find((a) => a.id === id);
    if (!ad) return null;
    const clicks = Math.floor(toUsd(value) / ad.cpc_usd);
    return (
      <Field label={`${ad.label_es} (USD)`} htmlFor={`ad-${id}`} hint={`USD ${num(ad.cpc_usd)} por clic${clicks ? `, ≈ ${num(clicks)} clics` : ""}`}>
        <Input id={`ad-${id}`} type="number" inputMode="decimal" min={0} step="10" className="num" placeholder="0" value={value} onChange={(e) => set(e.target.value)} />
      </Field>
    );
  };

  // FR-17: with no launch left or the window closed there is nothing to build, so show only the
  // window and the way to Resultados.
  const blockedPanel = blocked && (
    <Panel className="flex items-start gap-3 border-warning/40">
      <AlertTriangle className="mt-0.5 size-5 shrink-0 text-warning" />
      <div>
        <p>{blocked}</p>
        <Link href={noCanvas && !closed ? "/equipo/lab" : "/equipo/metricas"} className="mt-1 inline-block text-sm font-medium hover:underline">
          {noCanvas && !closed ? "Ir al Lab →" : "Ver resultados →"}
        </Link>
      </div>
    </Panel>
  );
  if (closed)
    return (
      <div className="space-y-10">
        <WindowCard w={w} />
        {blockedPanel}
      </div>
    );

  return (
    <div className="space-y-10 pb-28 max-lg:pb-[calc(7rem+env(safe-area-inset-bottom))]">
      <WindowCard w={w} />
      {blockedPanel}
      {extra > 0 && !blocked && (
        <p className="rounded-lg border bg-muted/40 px-4 py-3 text-sm text-muted-foreground">
          La organización te dio {extra === 1 ? "una chance extra" : `${extra} chances extra`} de lanzar por un problema de nuestro
          lado. Podés hacer hasta {w.max_launches} lanzamientos.
        </p>
      )}
      {available > 1 && !blocked && (
        <p className="rounded-lg border bg-muted/40 px-4 py-3 text-sm text-muted-foreground">
          Tenés {available} chances de lanzar disponibles: se te acumularon las que no usaste antes. Este es tu lanzamiento {w.next_launch_no} de {w.max_launches}.
        </p>
      )}

      <Section title="Anuncios" description="Pagás por clic. El simulador elige a quién le llega según tu ICP y tus zonas.">
        <Panel className="grid gap-4 sm:grid-cols-2">
          {adInput("instagram", ig, setIg)}
          {adInput("tiktok", tt, setTt)}
        </Panel>
      </Section>

      <Section title="Influencers" description="Llegan a gente con su mismo interés, en las zonas donde está su comunidad.">
        <Influencers cat={cat} zones={zones} allZones={form.zones} picked={influencers} ally={ally} deals={deals} onChange={setInfluencers} />
      </Section>

      <Section title="Eventos universitarios" description="Costo y alcance fijos, personas de 18 a 25 años de esa zona.">
        <Events cat={cat} zones={zones} picked={events} ally={ally} onChange={setEvents} />
      </Section>

      {/* Sticky cost preview: total vs cash, always in reach on the phone */}
      <div className="fixed inset-x-0 bottom-0 z-20 border-t bg-background/95 max-lg:pb-[env(safe-area-inset-bottom)]">
        <div className="mx-auto flex max-w-6xl items-center gap-3 px-4 py-3 lg:px-6">
          <div className="min-w-0 flex-1 leading-tight">
            <p className={cn("num text-lg font-semibold", short && "text-danger")}>
              {usd(total)} <span className="text-sm font-normal text-muted-foreground">de {usd(w.cash_usd)}</span>
            </p>
            <p className={cn("line-clamp-2 text-sm", why ? (short ? "text-danger" : "text-muted-foreground") : "text-muted-foreground")}>
              {why ?? `Te quedan ${usd(w.cash_usd - total)} en caja`}
            </p>
          </div>
          <Button
            size="lg"
            className="shrink-0"
            disabled={!!why}
            onClick={() => {
              setError(null);
              setConfirm(true);
            }}
          >
            <Rocket />
            Revisar
          </Button>
        </div>
      </div>

      <Dialog open={confirm} onOpenChange={(o) => !busy && setConfirm(o)}>
        <DialogContent className="max-h-[90dvh] gap-5 overflow-y-auto border bg-surface p-6 sm:max-w-lg">
          <DialogHeader>
            <DialogTitle className="text-xl font-semibold">¿Lanzás el lanzamiento {w.next_launch_no}?</DialogTitle>
            <DialogDescription className="text-base">
              Se lanza tu canvas tal como está ahora (versión {form.version}). No se puede deshacer: cuenta como lanzamiento{" "}
              {w.next_launch_no} de {w.max_launches} y el gasto sale de la caja.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-1 rounded-lg border bg-background px-4 py-3 text-sm">
            <p className="font-medium">{form.fields.name || "Tu producto"}</p>
            <p className="text-muted-foreground">
              {form.fields.price_usd != null ? `${usd(form.fields.price_usd, true)}` : "Sin precio"}
              {form.fields.pricing_model ? `, ${form.fields.pricing_model}` : ""}, {zones.length ? zones.join(", ") : "sin zonas"}
            </p>
            {form.fields.icp && <p className="line-clamp-2 text-muted-foreground">ICP: {form.fields.icp}</p>}
          </div>
          <ul className="space-y-2">
            {lines.map((l) => (
              <li key={l.id} className="flex items-baseline justify-between gap-3">
                <span className="min-w-0">
                  {l.label}
                  {l.shared && ally && <span className="block text-sm text-muted-foreground">Compartido con {ally.name}</span>}
                </span>
                <span className="num shrink-0">{usd(l.pay_usd)}</span>
              </li>
            ))}
            <li className="flex items-baseline justify-between gap-3 border-t pt-2 font-semibold">
              <span>Total</span>
              <span className="num">{usd(total)}</span>
            </li>
            <li className="flex items-baseline justify-between gap-3 text-sm text-muted-foreground">
              <span>Caja después del gasto</span>
              <span className="num">{usd(w.cash_usd - total)}</span>
            </li>
          </ul>
          {error && (
            <p className="rounded-lg border border-danger/30 bg-danger-soft px-4 py-3 text-danger" role="alert">
              {error}
            </p>
          )}
          <DialogConfirmFooter
            className="-mx-6 -mb-6 bg-transparent px-6 pb-6"
            onCancel={() => setConfirm(false)}
            onConfirm={launch}
            cancelDisabled={busy}
            confirmDisabled={busy || !!why}
            confirmIcon={<Rocket />}
            confirmLabel={busy ? "Lanzando…" : "Lanzar"}
          />
        </DialogContent>
      </Dialog>
    </div>
  );
}

export default function Lanzar() {
  const win = useApi<LaunchWindow>("/launches/window");
  const cat = useApi<ChannelCatalogue>("/channels");
  const form = useApi<FormState>("/form");
  // FR-16: 404 (or any error) means no alliance; the share toggle only shows with an ally.
  const alliance = useApi<Alliance>("/alliance");
  const deals = useApi<ApproachReply[]>("/influencers/deals"); // FR-14: accepted deals, if any
  const ally = alliance.data?.ally ?? null;

  return (
    <div>
      <MarketNav />
      <div className="mb-8 max-w-3xl">
        <h1 className="text-3xl">Lanzar al mercado</h1>
        <p className="mt-2 text-muted-foreground">
          Repartí el presupuesto entre canales. El simulador corre tu canvas sobre 10.000 personas y te devuelve la tracción.
          Tenés 3 lanzamientos en la noche.
        </p>
      </div>
      {win.error || cat.error || form.error ? (
        <Failed
          message={win.error ?? cat.error ?? form.error ?? ""}
          retry={() => {
            win.reload();
            cat.reload();
            form.reload();
          }}
        />
      ) : win.data && cat.data && form.data && !alliance.loading && !deals.loading ? (
        <Builder w={win.data} cat={cat.data} form={form.data} ally={ally} deals={deals.data ?? []} onLaunched={win.reload} />
      ) : (
        <Loading />
      )}
    </div>
  );
}
