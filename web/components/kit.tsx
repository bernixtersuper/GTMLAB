"use client";

import { cn } from "@/lib/utils";

/** Small, shared pieces for the team tabs. Kept in one file on purpose: they're tiny. */

export function Section({
  title,
  description,
  action,
  children,
  className,
}: {
  title: string;
  description?: React.ReactNode;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("space-y-4", className)}>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0 border-l-2 border-section pl-3">
          <h3>{title}</h3>
          {description && <p className="mt-1 text-muted-foreground">{description}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

export function Panel({ className, ...props }: React.ComponentProps<"div">) {
  return <div className={cn("rounded-xl border bg-surface p-5", className)} {...props} />;
}

export function Stat({
  label,
  value,
  hint,
  tone,
}: {
  label: string;
  value: React.ReactNode;
  hint?: React.ReactNode;
  tone?: "accent" | "success" | "warning" | "danger";
}) {
  return (
    <div className="rounded-xl border bg-surface px-4 py-3">
      <p className="text-sm text-muted-foreground">{label}</p>
      <p
        className={cn(
          "num mt-0.5 font-heading text-[1.75rem] leading-tight",
          !tone && "text-foreground",
          tone === "accent" && "text-section",
          tone === "success" && "text-success",
          tone === "warning" && "text-warning",
          tone === "danger" && "text-danger",
        )}
      >
        {value}
      </p>
      {hint && <p className="mt-0.5 text-sm text-muted-foreground">{hint}</p>}
    </div>
  );
}

type Tone = "neutral" | "accent" | "success" | "warning" | "danger";

export function Pill({ tone = "neutral", children }: { tone?: Tone; children: React.ReactNode }) {
  return (
    <span
      className={cn(
        "inline-flex h-6 shrink-0 items-center rounded-full px-2.5 text-sm font-medium whitespace-nowrap",
        tone === "neutral" && "bg-muted text-muted-foreground",
        tone === "accent" && "bg-surface-2 text-section",
        tone === "success" && "bg-success-soft text-success",
        tone === "warning" && "bg-warning-soft text-warning",
        tone === "danger" && "bg-danger-soft text-danger",
      )}
    >
      {children}
    </span>
  );
}

export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed px-5 py-8 text-center">
      <p className="font-medium">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-prose text-muted-foreground">{children}</div>}
    </div>
  );
}

/** For features that wait on the engine (A-01, design §7). Says so plainly. */
export function NotYet({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed bg-muted/40 px-5 py-5">
      <div className="flex flex-wrap items-center gap-2">
        <p className="font-medium">{title}</p>
        <Pill>Próximamente</Pill>
      </div>
      <p className="mt-1 text-muted-foreground">{children}</p>
    </div>
  );
}

export function Loading() {
  return <p className="py-10 text-center text-muted-foreground">Cargando…</p>;
}

export function Failed({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div className="rounded-xl border border-danger/30 bg-danger-soft px-5 py-4 text-danger">
      <p>{message}</p>
      {retry && (
        <button onClick={retry} className="mt-2 font-medium underline underline-offset-4">
          Reintentar
        </button>
      )}
    </div>
  );
}

/** Renders a loading/error state, or the children once data is in. */
export function Load<T>({
  state,
  children,
}: {
  state: { data: T | null; error: string | null; loading: boolean; reload: () => void };
  children: (data: T) => React.ReactNode;
}) {
  if (state.data == null) {
    if (state.error) return <Failed message={state.error} retry={state.reload} />;
    return <Loading />;
  }
  return <>{children(state.data)}</>;
}

export function Field({
  label,
  hint,
  htmlFor,
  children,
}: {
  label: string;
  hint?: string;
  htmlFor?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block font-medium">
        {label}
      </label>
      {children}
      {hint && <p className="text-sm text-muted-foreground">{hint}</p>}
    </div>
  );
}

/** Toggle chips for multi-select lists (zones, channels, evidence). */
export function Chips({
  options,
  value,
  onChange,
  render = (o) => o,
}: {
  options: string[];
  value: string[];
  onChange: (v: string[]) => void;
  render?: (o: string) => React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {options.map((o) => {
        const on = value.includes(o);
        return (
          <button
            key={o}
            type="button"
            aria-pressed={on}
            onClick={() => onChange(on ? value.filter((x) => x !== o) : [...value, o])}
            className={cn(
              "h-9 rounded-full border px-3.5 text-sm font-medium transition-colors",
              on
                ? "border-section bg-surface-2 text-foreground"
                : "bg-surface text-muted-foreground hover:bg-muted hover:text-foreground",
            )}
          >
            {render(o)}
          </button>
        );
      })}
    </div>
  );
}
