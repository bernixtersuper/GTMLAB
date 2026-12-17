"use client";

import { Plus, X } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

/**
 * Canvas primitives (FR-29 rev 3, design §9.5b): text you edit where it sits, no boxes.
 * Each one saves on blur, only if the value changed, so a save is a finished thought.
 */

/** Borderless, auto-growing text. Enter saves single-line text; Shift+Enter adds a line. */
export function EditableText({
  value,
  placeholder,
  onSave,
  className,
  singleLine = false,
  ariaLabel,
}: {
  value: string;
  placeholder: string;
  onSave: (v: string) => Promise<void> | void;
  className?: string;
  singleLine?: boolean;
  ariaLabel: string;
}) {
  const [draft, setDraft] = useState(value);
  const [focused, setFocused] = useState(false);
  const ref = useRef<HTMLTextAreaElement>(null);
  const shown = focused ? draft : value;

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "0px";
    el.style.height = `${el.scrollHeight}px`;
  }, [shown]);

  async function commit() {
    setFocused(false);
    const v = draft.trim();
    if (v !== value.trim()) await onSave(v);
  }

  return (
    <textarea
      ref={ref}
      rows={1}
      aria-label={ariaLabel}
      value={shown}
      placeholder={placeholder}
      onFocus={() => {
        setDraft(value);
        setFocused(true);
      }}
      onChange={(e) => setDraft(singleLine ? e.target.value.replace(/\n/g, "") : e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          setDraft(value);
          e.currentTarget.blur();
        }
        if (e.key === "Enter" && (singleLine || e.metaKey || e.ctrlKey)) {
          e.preventDefault();
          e.currentTarget.blur();
        }
      }}
      className={cn(
        "block w-full resize-none overflow-hidden rounded-md bg-transparent px-2 py-1 -mx-2 outline-none",
        "placeholder:text-faint hover:bg-white/[0.03] focus:bg-white/[0.04]",
        className,
      )}
    />
  );
}

/** A value inside a sentence: "Cobramos [USD 12] por clase". Click to edit in place. */
export function InlineValue({
  value,
  display,
  placeholder,
  onSave,
  type = "text",
  ariaLabel,
  width = "6ch",
}: {
  value: string;
  display?: string;
  placeholder: string;
  onSave: (v: string) => Promise<void> | void;
  type?: "text" | "number";
  ariaLabel: string;
  width?: string;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value);
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (editing) ref.current?.select();
  }, [editing]);

  async function commit() {
    setEditing(false);
    if (draft.trim() !== value.trim()) await onSave(draft.trim());
  }

  if (editing)
    return (
      <input
        ref={ref}
        aria-label={ariaLabel}
        type={type}
        inputMode={type === "number" ? "decimal" : undefined}
        step="any"
        min={0}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === "Enter") e.currentTarget.blur();
          if (e.key === "Escape") {
            setDraft(value);
            setEditing(false);
          }
        }}
        style={{ width: `max(${width}, ${draft.length + 2}ch)` }}
        className={cn(
          "inline-block rounded-md border border-input bg-surface-2 px-1.5 py-0 align-baseline outline-none focus:border-faint",
          type === "number" && "num",
        )}
      />
    );
  return (
    <button
      type="button"
      aria-label={ariaLabel}
      onClick={() => {
        setDraft(value);
        setEditing(true);
      }}
      className={cn(
        "rounded-md px-1 align-baseline transition-colors hover:bg-white/[0.06]",
        value ? "border-b border-dashed border-faint text-foreground" : "border-b border-dashed border-faint text-faint",
        type === "number" && "num",
      )}
    >
      {value ? (display ?? value) : placeholder}
    </button>
  );
}

/** Words inside a sentence that can be removed, plus an inline "+" to add. */
export function InlineList({
  values,
  options,
  addLabel,
  onChange,
  hint,
  free = false,
}: {
  values: string[];
  /** Suggestions (or the only allowed values when `free` is false). */
  options: string[];
  addLabel: string;
  onChange: (v: string[]) => Promise<void> | void;
  hint?: string;
  free?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const box = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);
  const left = options.filter((o) => !values.includes(o));
  const add = (v: string) => {
    const t = v.trim();
    if (t && !values.includes(t)) onChange([...values, t]);
    setDraft("");
    setOpen(false);
  };

  return (
    <>
      {values.map((v, i) => (
        <span key={v} className="group/tag inline-flex items-baseline">
          <span className="border-b border-dashed border-faint px-1">{v}</span>
          <button
            type="button"
            aria-label={`Quitar ${v}`}
            onClick={() => onChange(values.filter((x) => x !== v))}
            className="ml-0.5 self-center rounded p-0.5 text-faint opacity-0 transition-opacity group-hover/tag:opacity-100 hover:text-foreground focus:opacity-100 pointer-coarse:-my-3 pointer-coarse:opacity-100"
          >
            <X className="size-3" />
          </button>
          {i < values.length - 2 ? ", " : i === values.length - 2 ? " y " : " "}
        </span>
      ))}
      <span ref={box} className="relative inline-block align-baseline">
        <button
          type="button"
          onClick={() => setOpen(!open)}
          className="inline-flex items-center gap-0.5 rounded-md px-1 text-faint transition-colors hover:bg-white/[0.06] hover:text-foreground"
        >
          <Plus className="size-3.5" /> {addLabel}
        </button>
        {open && (
          <span className="absolute top-full left-0 z-20 mt-1 block w-64 rounded-lg border border-input bg-popover p-1.5 text-base shadow-none">
            {free && (
              <input
                autoFocus
                value={draft}
                placeholder="Escribí y Enter"
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") add(draft);
                  if (e.key === "Escape") setOpen(false);
                }}
                className="mb-1 block w-full rounded-md border border-input bg-surface-2 px-2 py-1 outline-none"
              />
            )}
            {left.map((o) => (
              <button
                key={o}
                type="button"
                onClick={() => add(o)}
                className="block w-full rounded-md px-2 py-1.5 text-left hover:bg-white/[0.06]"
              >
                {o}
              </button>
            ))}
            {hint && <span className="block px-2 pt-1 pb-0.5 text-sm text-muted-foreground">{hint}</span>}
          </span>
        )}
      </span>
    </>
  );
}
