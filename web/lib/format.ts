const usdFmt = new Intl.NumberFormat("es-AR", {
  style: "currency",
  currency: "USD",
  currencyDisplay: "code",
  maximumFractionDigits: 0,
});
const usdCents = new Intl.NumberFormat("es-AR", {
  style: "currency",
  currency: "USD",
  currencyDisplay: "code",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const numFmt = new Intl.NumberFormat("es-AR", { maximumFractionDigits: 1 });

export const usd = (n: number | null | undefined, cents = false) =>
  n == null ? "—" : (cents ? usdCents : usdFmt).format(n).replace(/USD\s*/, "USD ");

export const num = (n: number | null | undefined) => (n == null ? "—" : numFmt.format(n));

export const pct = (n: number | null | undefined) => (n == null ? "—" : `${numFmt.format(n)}%`);

export const time = (iso: string) =>
  new Date(iso).toLocaleTimeString("es-AR", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone: "America/Argentina/Buenos_Aires",
  });

export const dateTime = (iso: string) =>
  new Date(iso).toLocaleString("es-AR", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone: "America/Argentina/Buenos_Aires",
  });

export function timeLeft(minutes: number | null): string {
  if (minutes == null) return "Sin plazo";
  if (minutes < 0) return "Vencido";
  if (minutes < 60) return `Quedan ${minutes} min`;
  const h = Math.floor(minutes / 60);
  if (h < 48) return `Quedan ${h} h ${minutes % 60} min`;
  return `Quedan ${Math.floor(h / 24)} días`;
}

export const CATEGORY_ES: Record<string, string> = {
  mercado: "Mercado",
  precio: "Precio",
  finanzas: "Finanzas",
  expansion: "Expansión",
  regulacion: "Regulación",
  canales: "Canales",
  producto: "Producto",
  inversores: "Inversores",
  otro: "Otro",
};

export const CASH_ES: Record<string, string> = {
  initial: "Caja inicial",
  launch: "Lanzamientos",
  influencer: "Influencers",
  interviews: "Entrevistas",
  expansion: "Expansión",
  revenue: "Ingresos",
  other: "Otros",
  adjustment: "Ajuste de la organización",
};

export const FIELD_ES: Record<string, string> = {
  name: "Nombre",
  problem: "Problema",
  value_prop: "Propuesta de valor",
  icp: "Cliente ideal (ICP)",
  price_usd: "Precio (USD)",
  pricing_model: "Modelo de precio",
  card_fee_pct: "Comisión de tarjeta (%)",
  variable_cost_usd: "Costo variable por venta (USD)",
  zones: "Zonas",
  channels: "Canales",
};

export const KIND_ES: Record<string, string> = {
  icp: "Cliente ideal",
  channel: "Canal",
  price: "Precio",
  pivot: "Pivot",
  hypothesis_dropped: "Hipótesis descartada",
  hypothesis: "Hipótesis",
  case: "Caso",
  expansion: "Expansión",
  product: "Producto",
  other: "Otra",
};

/** Who sends a case (FR-33). Cases fired before templates had a sender fall back by category. */
const FALLBACK_SENDER: Record<string, { name_es: string; role_es: string }> = {
  mercado: { name_es: "Tu equipo comercial", role_es: "Mercado" },
  finanzas: { name_es: "Lucas, tu contador", role_es: "Finanzas" },
  regulacion: { name_es: "Asesoría legal", role_es: "Regulación" },
  expansion: { name_es: "Operaciones", role_es: "Expansión" },
  inversores: { name_es: "Un inversor", role_es: "Inversores" },
};
export const senderOf = (c: { sender: { name_es: string; role_es: string } | null; category: string }) =>
  c.sender ?? FALLBACK_SENDER[c.category] ?? { name_es: "Organización", role_es: "Staff del evento" };
