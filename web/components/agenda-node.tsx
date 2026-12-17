import { Check } from "lucide-react";
import type { AgendaState } from "@/lib/agenda";
import { cn } from "@/lib/utils";

/**
 * A station on the night's line, in the hub route's language: done is filled and checked, now is
 * tinted and highlighted, next is outlined and emphasised, later is plain. `size` follows the
 * item's tier. Nothing moves, so reduced motion needs no special case.
 */
export function StationNode({ state, size = "md" }: { state: AgendaState; size?: "sm" | "md" | "lg" }) {
  return (
    <span
      aria-hidden
      className={cn(
        "flex shrink-0 items-center justify-center rounded-full border-2",
        size === "lg" ? "size-6" : size === "md" ? "size-5" : "size-3",
        state === "done" && "border-faint bg-faint text-background",
        state === "now" && "border-brand bg-brand/25",
        state === "next" && "border-foreground bg-background",
        state === "later" && "border-border bg-background",
      )}
    >
      {state === "done" && size !== "sm" && <Check className={size === "lg" ? "size-3.5" : "size-3"} strokeWidth={3} />}
    </span>
  );
}
