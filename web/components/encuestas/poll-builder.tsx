"use client";

import { Plus, X } from "lucide-react";
import { useState } from "react";
import { Field } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, post } from "@/lib/api";
import { usd } from "@/lib/format";
import type { Survey, SurveyOptions } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Spec 003 FR-13 (#78): the team writes a question and its own options. */

const MODES = [
  { id: "multiple", label: "Varias opciones", what: "Cada persona marca todas las que le cuadran. Los porcentajes no suman 100." },
  { id: "single", label: "Una sola opción", what: "Cada persona elige una. Los porcentajes suman 100, con un «Ninguna de estas»." },
] as const;

export function Cap({ o }: { o: SurveyOptions }) {
  const left = Math.max(0, o.cap_per_window - o.used);
  return (
    <p className={cn("text-sm", left === 0 ? "text-warning" : "text-muted-foreground")}>
      <span className="num text-foreground">
        {o.used} de {o.cap_per_window}
      </span>{" "}
      encuestas en esta ventana de lanzamiento.
      {left === 0 ? " Llegaste al tope: podés repetir encuestas, las nuevas se habilitan cuando se desbloquee la próxima chance de lanzar." : ""}
      {o.cost_usd > 0 ? ` Cada una cuesta ${usd(o.cost_usd)}.` : ""}
    </p>
  );
}

export function PollBuilder({ o, onDone }: { o: SurveyOptions; onDone: (s: Survey) => void }) {
  const [wording, setWording] = useState("");
  const [mode, setMode] = useState<"single" | "multiple">("multiple");
  const [options, setOptions] = useState<string[]>(["", ""]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const filled = options.map((t) => t.trim()).filter(Boolean);
  const ready = wording.trim().length > 0 && filled.length >= o.options_min && o.vertical != null;
  const meta = MODES.find((m) => m.id === mode)!;

  const setOption = (i: number, v: string) => setOptions((cur) => cur.map((x, k) => (k === i ? v : x)));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!ready) return;
    setBusy(true);
    setError(null);
    try {
      const s = await post<Survey>("/surveys", { wording: wording.trim(), answer_mode: mode, options: filled });
      onDone(s);
    } catch (err) {
      setError(err instanceof ApiError || err instanceof Error ? err.message : "No pudimos hacer la encuesta.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-5">
      <Field label="Tu pregunta" htmlFor="wording" hint="Preguntá por lo que la gente hace hoy, no por lo que haría.">
        <Textarea
          id="wording"
          value={wording}
          onChange={(e) => setWording(e.target.value)}
          maxLength={300}
          rows={3}
          placeholder="¿Qué hacés hoy para practicar inglés?"
        />
      </Field>

      <fieldset className="space-y-2">
        <legend className="mb-1.5 font-medium">Cómo responde cada persona</legend>
        <div className="grid grid-cols-2 gap-2">
          {MODES.map((m) => (
            <button
              key={m.id}
              type="button"
              aria-pressed={mode === m.id}
              onClick={() => setMode(m.id)}
              className={cn(
                "min-h-11 rounded-lg border px-3 py-2 text-left text-sm font-medium transition-colors",
                mode === m.id ? "border-primary bg-primary-soft text-primary" : "bg-surface text-muted-foreground hover:bg-muted hover:text-foreground",
              )}
            >
              {m.label}
            </button>
          ))}
        </div>
        <p className="text-sm text-muted-foreground">{meta.what}</p>
      </fieldset>

      <fieldset className="space-y-2">
        <legend className="mb-1.5 font-medium">
          Tus opciones <span className="num font-normal text-muted-foreground">({o.options_min} a {o.options_max})</span>
        </legend>
        <ul className="space-y-2">
          {options.map((t, i) => (
            <li key={i} className="flex items-center gap-2">
              <Input
                aria-label={`Opción ${i + 1}`}
                value={t}
                onChange={(e) => setOption(i, e.target.value)}
                maxLength={o.option_max_chars}
                placeholder={i === 0 ? "Tomo clases particulares" : i === 1 ? "Lo compraría si existiera" : "Otra opción"}
              />
              {options.length > o.options_min && (
                <button
                  type="button"
                  aria-label={`Sacar la opción ${i + 1}`}
                  onClick={() => setOptions((cur) => cur.filter((_, k) => k !== i))}
                  className="grid size-11 shrink-0 place-items-center rounded-lg border text-muted-foreground hover:bg-muted hover:text-foreground"
                >
                  <X className="size-4" />
                </button>
              )}
            </li>
          ))}
        </ul>
        {options.length < o.options_max && (
          <Button type="button" variant="outline" onClick={() => setOptions((cur) => [...cur, ""])}>
            <Plus className="size-4" /> Sumar una opción
          </Button>
        )}
        <p className="text-sm text-muted-foreground">
          Leemos cada opción y la ubicamos en una categoría: lo que ya hacen, lo que dicen que harían, el precio, el canal, lo que les
          cuesta cambiar. Después te mostramos cómo la leímos.
        </p>
      </fieldset>

      {o.vertical == null && <p className="text-warning">Elegí tu vertical antes de hacer una encuesta.</p>}
      {error && (
        <p className="text-danger" role="alert">
          {error}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" size="lg" disabled={!ready || busy}>
          {busy ? "Preguntando…" : "Hacer la encuesta"}
        </Button>
        <Cap o={o} />
      </div>
    </form>
  );
}
