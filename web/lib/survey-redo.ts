/**
 * Surveys hit by the twin-options bug (#190, #191). Before the fix, options with the same category,
 * interest and channel got the same answer from every persona, so their bars came out identical.
 * Sending the same survey again recalculates it in its own window, off the cap. Results computed
 * after the fix carry `twin_rates`.
 */

type RedoOption = { text: string; category: string; interest: string | null; channel: string | null };
export type RedoSurvey = {
  id: number;
  legacy: boolean;
  wording: string;
  answer_mode?: string;
  options?: RedoOption[];
  twin_rates?: unknown;
};

const sameKey = (a: RedoSurvey, b: RedoSurvey) =>
  a.wording === b.wording &&
  a.answer_mode === b.answer_mode &&
  JSON.stringify((a.options ?? []).map((o) => o.text)) === JSON.stringify((b.options ?? []).map((o) => o.text));

/** Stored before the fix, with at least two options the engine couldn't tell apart. */
export function hasTwinBug(s: RedoSurvey): boolean {
  if (s.legacy || s.twin_rates !== undefined) return false;
  const seen = new Set<string>();
  for (const o of s.options ?? []) {
    const k = `${o.category}|${o.interest ?? ""}|${o.channel ?? ""}`;
    if (seen.has(k)) return true;
    seen.add(k);
  }
  return false;
}

/** A newer survey with the same question, mode and options already replaced this one. */
export const isReplaced = (s: RedoSurvey, all: RedoSurvey[]): boolean => all.some((x) => x.id > s.id && sameKey(x, s));

/** Shows the "recalcular" button: hit by the bug and not recalculated yet. */
export const needsRedo = (s: RedoSurvey, all: RedoSurvey[]): boolean => hasTwinBug(s) && !isReplaced(s, all);

/** The body that recalculates it: the same survey, sent again. */
export const redoBody = (s: RedoSurvey) => ({
  wording: s.wording,
  answer_mode: s.answer_mode,
  options: (s.options ?? []).map((o) => o.text),
});
