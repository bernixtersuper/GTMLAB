// Pure helpers for the jury score sheet. No imports at runtime so `npm test` can load this file.
import type { MyScores, Rubric } from "./jury.ts";

export const MAX_SCORE = 5;

/** Σ weight × score over the scored criteria, and the maximum it can reach (FR-04). Same formula as the server's `aggregate`. */
export function weightedTotal(rubric: Rubric, sheet: MyScores | null | undefined): { total: number; max: number } {
  let total = 0;
  let max = 0;
  for (const c of rubric.criteria) {
    const w = rubric.weights[c.id] ?? 1;
    max += w * MAX_SCORE;
    const s = sheet?.[c.id]?.score;
    if (s != null) total += w * s;
  }
  return { total, max };
}

/** Whether step `n` is inside the filled range: every step up to and including the shown score. */
export const isFilled = (n: number, shown: number | null | undefined): boolean => shown != null && n <= shown;

/** The score an arrow/Home/End key moves to, or null when the key does not move the selection. */
export function keyScore(key: string, current: number | null | undefined): number | null {
  switch (key) {
    case "ArrowRight":
    case "ArrowUp":
      return Math.min(MAX_SCORE, (current ?? 0) + 1);
    case "ArrowLeft":
    case "ArrowDown":
      return Math.max(1, (current ?? 2) - 1);
    case "Home":
      return 1;
    case "End":
      return MAX_SCORE;
    default:
      return null;
  }
}
