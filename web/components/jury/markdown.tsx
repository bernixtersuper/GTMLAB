"use client";

import { Fragment, type ReactNode } from "react";
import { citeLabel } from "@/lib/jury";
import { cn } from "@/lib/utils";

/**
 * Light markdown for agent answers: paragraphs, headings, bullet and numbered lists, bold, italics,
 * inline code, links and citation chips (`[d:<id>]`, `[c:<id>]`, `[decision:<id>]`).
 * No HTML is ever injected: everything becomes React text nodes.
 */

const INLINE =
  /(\*\*[^*\n]+\*\*|`[^`\n]+`|\[(?:d|c|l|s|decision|submission|case|launch|retro|ruling):[A-Za-z0-9-]+\]|\[[^\]\n]+\]\(https?:\/\/[^)\s]+\)|(?<![*\w])\*[^*\s][^*\n]*\*(?!\w)|(?<![_\w])_[^_\s][^_\n]*_(?![_\w]))/g;

export function CiteChip({ code, onClick }: { code: string; onClick?: (ref: string) => void }) {
  const { label, ref } = citeLabel(code);
  return (
    <button
      type="button"
      onClick={() => onClick?.(ref)}
      title={`${label} ${ref}`}
      className="mx-0.5 inline-flex h-6 translate-y-[-1px] items-center gap-1.5 rounded-md border bg-surface-2 px-1.5 align-middle font-mono text-sm leading-none text-muted-foreground transition-colors hover:border-input hover:text-foreground"
    >
      <span>{label}</span>
      <span className="text-faint">{ref.slice(0, 6)}</span>
    </button>
  );
}

function inline(text: string, onCite?: (ref: string) => void): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let k = 0;
  for (const m of text.matchAll(INLINE)) {
    const t = m[0];
    const at = m.index ?? 0;
    if (at > last) out.push(text.slice(last, at));
    last = at + t.length;
    const key = k++;
    if (t.startsWith("**")) out.push(<strong key={key} className="font-semibold text-foreground">{inline(t.slice(2, -2), onCite)}</strong>);
    else if (t.startsWith("`"))
      out.push(
        <code key={key} className="rounded bg-surface-2 px-1 py-0.5 font-mono text-[0.875em]">
          {t.slice(1, -1)}
        </code>,
      );
    else if (t.startsWith("[") && t.includes("](")) {
      const [, label, href] = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(t) ?? [];
      out.push(
        <a key={key} href={href} target="_blank" rel="noreferrer noopener" className="underline underline-offset-4 hover:text-foreground">
          {label}
        </a>,
      );
    } else if (t.startsWith("[")) out.push(<CiteChip key={key} code={t.slice(1, -1)} onClick={onCite} />);
    else out.push(<em key={key}>{t.slice(1, -1)}</em>);
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

function lines(text: string, onCite?: (ref: string) => void) {
  return text.split("\n").map((l, i, a) => (
    <Fragment key={i}>
      {inline(l, onCite)}
      {i < a.length - 1 && <br />}
    </Fragment>
  ));
}

type Block =
  | { t: "p"; text: string }
  | { t: "h"; level: number; text: string }
  | { t: "ul" | "ol"; items: string[] }
  | { t: "pre"; text: string }
  | { t: "hr" };

function blocks(src: string): Block[] {
  const out: Block[] = [];
  const rows = src.replace(/\r\n?/g, "\n").split("\n");
  let para: string[] = [];
  const flush = () => {
    if (para.length) out.push({ t: "p", text: para.join("\n") });
    para = [];
  };
  for (let i = 0; i < rows.length; i++) {
    const line = rows[i];
    if (line.trimStart().startsWith("```")) {
      flush();
      const code: string[] = [];
      i++;
      while (i < rows.length && !rows[i].trimStart().startsWith("```")) code.push(rows[i++]);
      out.push({ t: "pre", text: code.join("\n") });
      continue;
    }
    if (!line.trim()) {
      flush();
      continue;
    }
    const h = /^(#{1,4})\s+(.*)$/.exec(line);
    if (h) {
      flush();
      out.push({ t: "h", level: h[1].length, text: h[2] });
      continue;
    }
    if (/^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      flush();
      out.push({ t: "hr" });
      continue;
    }
    const ul = /^\s*[-*•]\s+(.*)$/.exec(line);
    const ol = /^\s*\d+[.)]\s+(.*)$/.exec(line);
    if (ul || ol) {
      flush();
      const t = ul ? "ul" : "ol";
      const prev = out[out.length - 1];
      const item = (ul ?? ol)![1];
      if (prev && prev.t === t) prev.items.push(item);
      else out.push({ t, items: [item] });
      continue;
    }
    // A continuation line of a list item (indented) joins that item
    const prev = out[out.length - 1];
    if (!para.length && prev && (prev.t === "ul" || prev.t === "ol") && /^\s{2,}/.test(line)) {
      prev.items[prev.items.length - 1] += `\n${line.trim()}`;
      continue;
    }
    para.push(line);
  }
  flush();
  return out;
}

export function Markdown({ text, onCite, className }: { text: string; onCite?: (ref: string) => void; className?: string }) {
  return (
    <div className={cn("space-y-3 leading-relaxed text-foreground/90", className)}>
      {blocks(text).map((b, i) => {
        switch (b.t) {
          case "h":
            return (
              <p key={i} className={cn("font-heading font-semibold text-foreground", b.level <= 2 ? "pt-1 text-lg" : "text-base")}>
                {inline(b.text, onCite)}
              </p>
            );
          case "ul":
            return (
              <ul key={i} className="list-disc space-y-1.5 pl-5 marker:text-faint">
                {b.items.map((it, j) => (
                  <li key={j} className="pl-1">{lines(it, onCite)}</li>
                ))}
              </ul>
            );
          case "ol":
            return (
              <ol key={i} className="list-decimal space-y-1.5 pl-5 marker:font-mono marker:text-faint">
                {b.items.map((it, j) => (
                  <li key={j} className="pl-1">{lines(it, onCite)}</li>
                ))}
              </ol>
            );
          case "pre":
            return (
              <pre key={i} className="overflow-x-auto rounded-lg border bg-surface-2 p-3 font-mono text-sm">
                {b.text}
              </pre>
            );
          case "hr":
            return <hr key={i} className="border-border" />;
          default:
            return <p key={i}>{lines(b.text, onCite)}</p>;
        }
      })}
    </div>
  );
}
