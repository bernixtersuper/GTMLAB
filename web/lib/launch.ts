"use client";

import { useSyncExternalStore } from "react";
import type { ChannelCatalogue, LaunchBudget } from "@/lib/types";

/**
 * Launch builder arithmetic (spec 003 design §2.4). Preview only: the server charges the real
 * amounts. Ads cost what you type; influencers and events cost their list price, half when the
 * buy is shared with the team's ally (FR-16). An accepted influencer deal (FR-14) scales the list price.
 */

export const SHARED_FACTOR = 0.5;

export type CostLine = { id: string; label: string; list_usd: number; pay_usd: number; shared: boolean };

const cents = (n: number) => Math.round(n * 100) / 100;

export function costLines(b: LaunchBudget, cat: ChannelCatalogue, dealFactors: Record<string, number> = {}): CostLine[] {
  const lines: CostLine[] = [];
  for (const ad of cat.ads) {
    const usd = ad.id === "instagram" ? b.instagram_usd : ad.id === "tiktok" ? b.tiktok_usd : 0;
    if (usd > 0) lines.push({ id: ad.id, label: ad.label_es, list_usd: cents(usd), pay_usd: cents(usd), shared: false });
  }
  for (const buy of b.influencers) {
    const i = cat.influencers.find((x) => x.id === buy.id);
    if (!i) continue;
    const shared = !!buy.shared_with;
    lines.push({ id: i.id, label: i.name, list_usd: i.cost_usd, pay_usd: cents(i.cost_usd * (dealFactors[i.id] ?? 1) * (shared ? SHARED_FACTOR : 1)), shared });
  }
  for (const buy of b.events) {
    const e = cat.events.find((x) => x.id === buy.id);
    if (!e) continue;
    const shared = !!buy.shared_with;
    lines.push({ id: e.id, label: e.label_es, list_usd: e.cost_usd, pay_usd: cents(e.cost_usd * (shared ? SHARED_FACTOR : 1)), shared });
  }
  return lines;
}

export const totalPay = (lines: CostLine[]) => cents(lines.reduce((s, l) => s + l.pay_usd, 0));

/** Same rule as the server's `check_budget`: at least one ad budget, influencer or event. */
export const hasSpend = (b: LaunchBudget) => b.instagram_usd > 0 || b.tiktok_usd > 0 || b.influencers.length > 0 || b.events.length > 0;

/** The "Boca a boca" row of `by_channel` (engine/launch.py WORD_OF_MOUTH_LABEL): no spend, so no CAC. */
export const WORD_OF_MOUTH = "Boca a boca";

/** Warnings of the launch just run: only the `POST` response has them, so they ride in sessionStorage. */
export const warningsKey = (teamId: string | null | undefined, launchNo: number) => `gtmlab.launch-warnings.${teamId ?? "-"}.${launchNo}`;


const noop = () => () => {};

/** The stored warnings of launch `launchNo`, or none. Null on the server render. */
export function useLaunchWarnings(teamId: string | null | undefined, launchNo: number): string[] {
  const raw = useSyncExternalStore(
    noop,
    () => {
      try {
        return sessionStorage.getItem(warningsKey(teamId, launchNo));
      } catch {
        return null;
      }
    },
    () => null,
  );
  if (!raw) return [];
  try {
    const v: unknown = JSON.parse(raw);
    return Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}
