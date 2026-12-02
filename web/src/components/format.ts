/** Formatação localizada. Ausência de dado é "—", nunca zero: as duas coisas
 *  significam o contrário uma da outra num painel de custo. */

export const DASH = '—'

export function usd(value: number | string | null | undefined, digits = 2): string {
  if (value === null || value === undefined || value === '') return DASH
  const n = typeof value === 'string' ? Number(value) : value
  if (!Number.isFinite(n)) return DASH
  return n.toLocaleString('pt-BR', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
}

/** Preço por milhão de tokens: valores muito baixos precisam de mais casas. */
export function pricePerMtok(value: number | null | undefined): string {
  if (value === null || value === undefined) return DASH
  return `${usd(value, value < 1 ? 3 : 2)}/Mtok`
}

export function tokens(value: number | null | undefined): string {
  if (value === null || value === undefined) return DASH
  if (value >= 1_000_000) {
    return `${(value / 1_000_000).toLocaleString('pt-BR', { maximumFractionDigits: 1 })}M`
  }
  if (value >= 1000) return `${Math.round(value / 1000)}k`
  return value.toLocaleString('pt-BR')
}

export function dateTime(iso: string | null | undefined): string {
  if (!iso) return DASH
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? DASH : d.toLocaleString('pt-BR')
}

export function relative(iso: string | null | undefined): string {
  if (!iso) return DASH
  const then = new Date(iso).getTime()
  if (Number.isNaN(then)) return DASH
  const seconds = Math.round((Date.now() - then) / 1000)
  if (seconds < 60) return 'agora'
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return `há ${minutes} min`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `há ${hours} h`
  const days = Math.round(hours / 24)
  if (days < 30) return `há ${days} d`
  return new Date(iso).toLocaleDateString('pt-BR')
}

export function plural(count: number, singular: string, pluralForm?: string): string {
  return `${count} ${count === 1 ? singular : (pluralForm ?? `${singular}s`)}`
}
