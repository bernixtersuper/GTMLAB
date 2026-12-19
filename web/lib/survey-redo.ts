/**
 * Surveys a fix of the poll engine would answer differently (#190–#193): twin options with identical
 * bars, "no lo necesita" and channels the market doesn't model coming back 0%. The server marks them
 * `recalculable` in `GET /surveys`; sending the same survey again recalculates it once, in its own
 * window, off the cap. The recalculated copy replaces the old one in the list.
 */

type RedoOption = { text: string };
export type RedoSurvey = {
  id: number;
  legacy: boolean;
  wording: string;
  answer_mode?: string;
  options?: RedoOption[];
  recalculable?: boolean;
};

const sameKey = (a: RedoSurvey, b: RedoSurvey) =>
  a.wording === b.wording &&
  a.answer_mode === b.answer_mode &&
  JSON.stringify((a.options ?? []).map((o) => o.text)) === JSON.stringify((b.options ?? []).map((o) => o.text));

/** An older engine computed it and a fix changes its answer. */
export const isRecalculable = (s: RedoSurvey): boolean => !s.legacy && s.recalculable === true;

/** A newer survey with the same question, mode and options already replaced this one. */
export const isReplaced = (s: RedoSurvey, all: RedoSurvey[]): boolean => all.some((x) => x.id > s.id && sameKey(x, s));

/** Shows the "recalcular" button: a fix changes it and it wasn't recalculated yet. */
export const needsRedo = (s: RedoSurvey, all: RedoSurvey[]): boolean => isRecalculable(s) && !isReplaced(s, all);

/** The body that recalculates it: the same survey, sent again. */
export const redoBody = (s: RedoSurvey) => ({
  wording: s.wording,
  answer_mode: s.answer_mode,
  options: (s.options ?? []).map((o) => o.text),
});
