// Funções puras, testadas em format.test.ts
type Json = Record<string, any>;

export const parse = (s: string | null | undefined): Json => { try { return JSON.parse(s || '{}') ?? {}; } catch { return {}; } };

/** Caminho gravado pelo motor (.../<empresa>/data/runs/x/feed/a.png) → arquivo guardado (<empresa>/runs/x/feed/a-1080.jpg). */
export function fileKey(path: string, companyId: string, width: number | null = 1080): string {
  const rel = path.split(`/${companyId}/data/`)[1] ?? '';
  return `${companyId}/${rel.replace(/\.png$/, width ? `-${width}.jpg` : '.jpg')}`;
}

export type Pieces = { instagram: string[]; stories: string[]; linkedin: string[]; video: { index: number; key: string } | null };
export function pieces(content: Json, companyId: string): Pieces {
  const r = content._render ?? {};
  const all = (l: string[] | undefined, w: number | null = 1080) => (l ?? []).map((p) => fileKey(p, companyId, w));
  const own = r.linkedin?.format && r.linkedin.format !== 'text';
  return {
    instagram: all(r.feed), stories: all(r.story), linkedin: own ? all(r.linkedin.images, null) : [],
    video: r.cover_video?.mp4 ? { index: r.cover_video.index ?? 0, key: fileKey(r.cover_video.mp4, companyId) } : null,
  };
}

export const STATUS: Record<string, [string, 'success' | 'warning' | 'error' | 'accent' | 'neutral']> = {
  review: ['Para aprovar', 'accent'], approved: ['Aprovado', 'warning'], published: ['Enviado ao Buffer', 'success'],
  failed: ['Falhou', 'error'], discarded: ['Descartado', 'neutral'], changes: ['Versão anterior', 'neutral'], superseded: ['Versão anterior', 'neutral'],
};

export function postStatus(p: { status: string; metricool: string | null }) {
  const m = parse(p.metricool);
  if (p.status === 'published' && m.verified) return ['Publicado', 'success'] as const;
  if (p.status === 'published' && m.when && !m.now && new Date(m.when).getTime() > Date.now()) return ['Agendado', 'success'] as const;
  return STATUS[p.status] ?? [p.status, 'neutral'] as const;
}

/** Só a versão mais nova de cada tema. */
export function latest<T extends { id: number; topic_id: number }>(posts: T[]): T[] {
  const best = new Map<number, T>();
  for (const p of posts) if ((best.get(p.topic_id)?.id ?? 0) < p.id) best.set(p.topic_id, p);
  return [...best.values()].sort((a, b) => b.id - a.id);
}

export const date = (s: string | null, time = true, timeZone?: string) => s
  ? new Date(s).toLocaleString('pt-BR', { day: '2-digit', month: 'short', timeZone, ...(time ? { hour: '2-digit', minute: '2-digit' } : {}) }) : '';
export const usd = (n: number) => n.toLocaleString('pt-BR', { style: 'currency', currency: 'USD' });
export const list = (s: string) => s.split('\n').map((x) => x.trim()).filter(Boolean);

/** Horário digitado no relógio da empresa → instante, qualquer que seja o fuso do navegador. */
export function zoned(local: string, timeZone: string): string {
  const asUtc = new Date(`${local.slice(0, 16)}:00Z`).getTime();
  const offset = (t: number) => {
    const p = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
      .formatToParts(t).map((x) => [x.type, x.value]));
    return Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute) - t;
  };
  return new Date(asUtc - offset(asUtc - offset(asUtc))).toISOString();
}

export function contrast(a: string, b: string): number {
  const lum = (h: string) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)).reduce((s, c, i) => s + c * [0.2126, 0.7152, 0.0722][i], 0);
  const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m);
  return (x + 0.05) / (y + 0.05);
}
