import { Sparkles } from "lucide-react";
import { cn } from "@/lib/utils";

/** Label on every AI output in the jury app: it suggests, the juror rules (ADR-0004, 005 FR-06). */
export const AI_SUGGESTION_ES = "Sugerencia de la IA: vos decidís";

export function AiNote({ className }: { className?: string }) {
  return (
    <p className={cn("inline-flex items-center gap-1.5 rounded-full border bg-surface-2 px-2.5 py-1 text-sm text-muted-foreground", className)}>
      <Sparkles className="size-3.5 shrink-0" aria-hidden />
      {AI_SUGGESTION_ES}
    </p>
  );
}
