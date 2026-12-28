import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { createContext, useContext, useEffect, useRef } from 'react';

/* eslint-disable @typescript-eslint/no-explicit-any */
export type Json = Record<string, any>;
export type Company = { id: string; name: string; onboarding_step: number; onboarded_at: string | null; brand: Json; sources: Json; posting: Json };
export type Job = { id: number; kind: string; ref: string | null; payload: Json; status: 'queued' | 'running' | 'done' | 'failed'; progress: string | null; result: Json | null; error: string | null; run_after: string; created_at: string; finished_at: string | null };
export type Topic = { id: number; status: string; title: string; payload: string; created_at: string };
export type Post = { id: number; topic_id: number; version: number; status: string; content: string; feedback: string | null; metricool: string | null; created_at: string; published_at: string | null };
export type Asset = { id: string; kind: string; path: string; name: string; size: number; created_at: string };
export type Connection = { provider: string; last4: string; status: 'checking' | 'ok' | 'error'; message: string | null; info: Json; checked_at: string | null };

type Ctx = { company: Company };
export const CompanyContext = createContext<Ctx>(null!);
export const useCompany = () => useContext(CompanyContext);

/** Mensagem para a tela. As do servidor já vêm em português; o resto vira uma frase geral. */
export function message(e: unknown): string {
  if (e instanceof TypeError) return 'O programa não respondeu. Confira se ele está ligado e tente de novo.';
  return (e as { message?: string } | null)?.message || 'Não deu certo. Atualize a página e tente de novo.';
}

/** Pedido ao servidor deste computador. */
export async function api<T = unknown>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`/api/${path}`, init);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw { message: body.message };
  return body as T;
}

export const rpc = <T = unknown>(name: string, args: Json = {}) =>
  api<T>(`call/${name}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(args) });

export function rows<T>(table: string, opts: { order?: string; limit?: number; eq?: Json } = {}) {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(opts.eq ?? {})) for (const x of [v].flat()) q.append(k, String(x));
  if (opts.order) q.set('_order', opts.order);
  if (opts.limit) q.set('_limit', String(opts.limit));
  return api<T[]>(`rows/${table}?${q}`);
}

/** Linhas de uma tabela, da mais nova para a mais antiga em `order`. */
export function useRows<T>(table: string, opts: { order?: string; limit?: number; eq?: Json } = {}) {
  const { company } = useCompany();
  return useQuery({ queryKey: [company.id, table, opts], queryFn: () => rows<T>(table, opts) });
}

export const isActive = (j: Job) => j.status === 'running' || (j.status === 'queued' && new Date(j.run_after).getTime() <= Date.now() + 5000);

export function useJobs() {
  const { company } = useCompany();
  return useQuery({
    queryKey: [company.id, 'jobs'],
    refetchInterval: (q) => ((q.state.data as Job[] | undefined)?.some(isActive) ? 2500 : 20000),
    queryFn: () => rows<Job>('jobs', { order: 'id', limit: 60 }),
  }).data ?? [];
}

/** Uma tarefa mudou de estado: recarrega o que ela pode ter alterado. Montado uma vez, na estrutura do site. */
export function useRefreshOnJobs() {
  const { company } = useCompany();
  const client = useQueryClient();
  const seen = useRef('');
  const print = useJobs().map((j) => `${j.id}${j.status}`).join();
  useEffect(() => {
    if (seen.current && seen.current !== print) {
      client.invalidateQueries({ predicate: (q) => q.queryKey[0] === company.id && q.queryKey[1] !== 'jobs' });
    }
    seen.current = print;
  }, [print, client, company.id]);
}

/** Chama uma função do banco e atualiza a tela. */
export function useCall() {
  const { company } = useCompany();
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ fn, args }: { fn: string; args?: Json }) => rpc(fn, { company: company.id, ...args }),
    onSettled: () => Promise.all([client.invalidateQueries({ queryKey: [company.id] }), client.invalidateQueries({ queryKey: ['companies'] })]),
  });
}

export function useAct() {
  const call = useCall();
  return { ...call, act: (action: string, args: Json = {}) => call.mutate({ fn: 'act', args: { action, args } }) };
}

export function useSave() {
  const call = useCall();
  return { ...call, save: (patch: Json) => call.mutateAsync({ fn: 'save_company', args: { patch } }) };
}

/** Endereço de um arquivo guardado neste computador. */
export const fileUrl = (bucket: 'brand' | 'posts', path: string) => `/api/files/${bucket}/${path}`;

export const PROVIDERS = [
  { id: 'openai', name: 'OpenAI', required: true, use: 'Pesquisa os temas, escreve os textos e faz as ilustrações.', url: 'https://platform.openai.com/api-keys' },
  { id: 'buffer', name: 'Buffer', required: true, use: 'Publica e agenda nas redes. Conecte antes o Instagram e o LinkedIn na sua conta do Buffer.', url: 'https://publish.buffer.com/settings/api' },
  { id: 'supabase', name: 'Supabase', required: true, use: 'Deixa as imagens num endereço público só enquanto o post é publicado, porque o Buffer busca os arquivos pela internet. O plano grátis basta.', url: 'https://supabase.com/dashboard/project/_/settings/api-keys' },
  { id: 'anthropic', name: 'Anthropic', use: 'Revisa cada post antes de ele chegar a você e faz o slide animado. Sem ela, os posts saem sem essa revisão.', url: 'https://platform.claude.com/settings/keys' },
  { id: 'pexels', name: 'Pexels', use: 'Fotos grátis para as capas.', url: 'https://www.pexels.com/api/' },
  { id: 'apify', name: 'Apify', use: 'Traz para a pesquisa o que está em alta no Google, X, Instagram e YouTube.', url: 'https://console.apify.com/settings/integrations' },
  { id: 'runway', name: 'Runway', use: 'Gera fotos e capa em vídeo. Consome créditos do Runway.', url: 'https://dev.runwayml.com/' },
] as { id: string; name: string; required?: boolean; use: string; url: string }[];
