/** Formatação localizada. Ausência de dado é "—", nunca zero. */

export const DASH = "—";

export function money(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined) return DASH;
  return value.toLocaleString("pt-BR", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

/** Preço por milhão de tokens: valores muito baixos precisam de mais casas. */
export function pricePerMtok(value: number | null | undefined): string {
  if (value === null || value === undefined) return DASH;
  return money(value, value < 1 ? 3 : 2);
}

export function compactNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) return DASH;
  if (value >= 1_000_000) return `${(value / 1_000_000).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}M`;
  if (value >= 1_000) return `${Math.round(value / 1000)}k`;
  return value.toLocaleString("pt-BR");
}

export function relativeTime(iso: string | null | undefined): string {
  if (!iso) return DASH;
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return DASH;
  const seconds = Math.round((Date.now() - then) / 1000);
  if (seconds < 60) return "agora";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `há ${minutes} min`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `há ${hours} h`;
  const days = Math.round(hours / 24);
  if (days < 30) return `há ${days} d`;
  return new Date(iso).toLocaleDateString("pt-BR");
}

export function absoluteTime(iso: string | null | undefined): string {
  if (!iso) return DASH;
  return new Date(iso).toLocaleString("pt-BR");
}
