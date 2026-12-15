"use client";

import { X } from "lucide-react";
import { useState } from "react";
import { Chips, Field } from "@/components/kit";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { FIELD_ES, usd } from "@/lib/format";
import type { FormFields } from "@/lib/types";

/** Suggestions only: channels are free text in the form (002 design §2). */
export const CHANNEL_SUGGESTIONS = [
  "Instagram Ads",
  "TikTok orgánico",
  "Influencer nano",
  "Google Search",
  "Eventos universitarios",
  "Referidos",
  "Alianzas con comercios",
  "WhatsApp a comunidades",
];

const LONG = new Set(["problem", "value_prop", "icp"]);
const NUMERIC = new Set(["price_usd", "card_fee_pct", "variable_cost_usd"]);

export const ALL_FIELDS: (keyof FormFields)[] = [
  "name",
  "problem",
  "value_prop",
  "icp",
  "price_usd",
  "pricing_model",
  "card_fee_pct",
  "variable_cost_usd",
  "zones",
  "channels",
];

function ChannelEditor({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  const [draft, setDraft] = useState("");
  const add = () => {
    const v = draft.trim();
    if (v && !value.includes(v)) onChange([...value, v]);
    setDraft("");
  };
  const suggestions = CHANNEL_SUGGESTIONS.filter((c) => !value.includes(c));
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {value.map((c) => (
          <span
            key={c}
            className="inline-flex h-9 items-center gap-1.5 rounded-full border border-primary bg-primary-soft pr-1.5 pl-3.5 text-sm font-medium text-primary"
          >
            {c}
            <button
              type="button"
              aria-label={`Quitar ${c}`}
              onClick={() => onChange(value.filter((x) => x !== c))}
              className="rounded-full p-1 hover:bg-primary/10"
            >
              <X className="size-3.5" />
            </button>
          </span>
        ))}
        {value.length === 0 && <p className="text-muted-foreground">Sin canales todavía.</p>}
      </div>
      <div className="flex gap-2">
        <Input
          value={draft}
          placeholder="Otro canal"
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              add();
            }
          }}
        />
        <Button type="button" variant="outline" onClick={add} disabled={!draft.trim()}>
          Sumar
        </Button>
      </div>
      {suggestions.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {suggestions.map((c) => (
            <button
              key={c}
              type="button"
              onClick={() => onChange([...value, c])}
              className="h-8 rounded-full border border-dashed px-3 text-sm text-muted-foreground hover:bg-muted hover:text-foreground"
            >
              + {c}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/**
 * Edits a subset of form fields. `base` is the current form; `value` holds only the changes.
 * A field equal to `base` is dropped from the changes, so "no change" really sends nothing.
 */
export function FormFieldsEditor({
  fields,
  base,
  value,
  onChange,
  zones,
  expansionCost,
}: {
  fields: string[];
  base: FormFields;
  value: FormFields;
  onChange: (v: FormFields) => void;
  zones: string[];
  expansionCost: number;
}) {
  const get = <K extends keyof FormFields>(k: K): FormFields[K] => (k in value ? value[k] : base[k]);
  const set = (k: keyof FormFields, v: unknown) => {
    const next = { ...value } as Record<string, unknown>;
    if (JSON.stringify(v) === JSON.stringify(base[k])) delete next[k];
    else next[k] = v;
    onChange(next as FormFields);
  };
  const newZones = (get("zones") ?? []).filter((z) => !(base.zones ?? []).includes(z));

  return (
    <div className="space-y-5">
      {fields.map((k) => {
        const key = k as keyof FormFields;
        const id = `f-${k}`;
        const label = FIELD_ES[k] ?? k;
        const changed = key in value;
        const tag = changed ? <span className="ml-2 text-sm font-normal text-primary">cambiado</span> : null;
        if (key === "zones")
          return (
            <Field
              key={k}
              label={label}
              hint={
                newZones.length
                  ? `Sumar ${newZones.join(", ")} cuesta ${usd(expansionCost * newZones.length)} de la caja.`
                  : `Cada zona nueva cuesta ${usd(expansionCost)} de la caja.`
              }
            >
              <Chips options={zones} value={get("zones") ?? []} onChange={(v) => set("zones", v)} />
            </Field>
          );
        if (key === "channels")
          return (
            <Field key={k} label={label}>
              <ChannelEditor value={get("channels") ?? []} onChange={(v) => set("channels", v)} />
            </Field>
          );
        if (NUMERIC.has(k))
          return (
            <div key={k} className="space-y-1.5">
              <label htmlFor={id} className="block font-medium">
                {label}
                {tag}
              </label>
              <Input
                id={id}
                type="number"
                inputMode="decimal"
                min={0}
                step="0.01"
                className="num max-w-48"
                value={(get(key) as number | undefined) ?? ""}
                onChange={(e) => set(key, e.target.value === "" ? undefined : Number(e.target.value))}
              />
            </div>
          );
        return (
          <div key={k} className="space-y-1.5">
            <label htmlFor={id} className="block font-medium">
              {label}
              {tag}
            </label>
            {LONG.has(k) ? (
              <Textarea
                id={id}
                rows={3}
                value={(get(key) as string | undefined) ?? ""}
                onChange={(e) => set(key, e.target.value)}
              />
            ) : (
              <Input
                id={id}
                value={(get(key) as string | undefined) ?? ""}
                onChange={(e) => set(key, e.target.value)}
              />
            )}
          </div>
        );
      })}
    </div>
  );
}

/** One line per changed field, old → new. */
export function FieldDiff({ before, after }: { before: FormFields; after: FormFields }) {
  const keys = ALL_FIELDS.filter((k) => JSON.stringify(before[k]) !== JSON.stringify(after[k]));
  if (!keys.length) return <p className="text-muted-foreground">Sin cambios de campos.</p>;
  const show = (v: unknown) =>
    v == null || v === "" ? "-" : Array.isArray(v) ? v.join(", ") || "-" : String(v);
  return (
    <dl className="space-y-2">
      {keys.map((k) => (
        <div key={k} className="grid gap-x-3 sm:grid-cols-[11rem_1fr]">
          <dt className="text-muted-foreground">{FIELD_ES[k]}</dt>
          <dd>
            <span className="text-muted-foreground line-through decoration-1">{show(before[k])}</span>
            <span className="mx-2 text-muted-foreground">→</span>
            <span>{show(after[k])}</span>
          </dd>
        </div>
      ))}
    </dl>
  );
}
