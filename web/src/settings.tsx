import { Button } from '@astryxdesign/core/Button';
import { Link } from '@astryxdesign/core/Link';
import { Text } from '@astryxdesign/core/Text';
import { BrandPreview, CompanyForm, ContentForm, Files, Keys, LookForm, PostingForm, SourcesForm, Suggest, VoiceForm } from './forms';
import { date, parse, usd } from './format';
import { PROVIDERS, writerOf, useCall, useCompany, useRows, type Connection } from './lib';
import { Block, Fail, Loading, Page } from './ui';

export function Brand() {
  const { company } = useCompany();
  const fresh = String(company.brand.suggestion ?? '');
  return (
    <Page title="Marca e referências" intro="Tudo que orienta os posts. O que você muda aqui vale para os próximos.">
      <Block title="Fotos e documentos" hint="Material que os posts podem usar.">{['photo', 'document', 'style'].map((k) => <Files key={k} kind={k} />)}</Block>
      <Block title="Fontes da pesquisa" hint="Onde a ferramenta procura assunto."><SourcesForm /></Block>
      <Block title="Conteúdo"><ContentForm key={fresh} /></Block>
      <Block title="Voz"><VoiceForm key={fresh} /></Block>
      <Block title="Visual"><LookForm key={fresh} /></Block>
      <Block title="Prévia"><BrandPreview /></Block>
      <Block title="Logo e fontes">{['logo_dark', 'logo_light', 'font_regular', 'font_medium', 'font_display'].map((k) => <Files key={k} kind={k} />)}</Block>
      <Block title="Empresa"><CompanyForm /></Block>
      <Block title="Sugestão" hint="Preenche campos vazios a partir do seu site."><Suggest /></Block>
    </Page>
  );
}

export const Connections = () => <Page title="Conexões" intro="As contas que a empresa usa para criar e publicar. O consumo é cobrado direto por cada serviço."><Keys /></Page>;
export const Publishing = () => <Page title="Publicação" intro="Onde e quando os posts saem."><div style={{ maxWidth: 680 }}><PostingForm /></div></Page>;

// ---------- créditos ----------

const BILLING: Record<string, string> = { openai: 'https://platform.openai.com/settings/organization/billing/overview', anthropic: 'https://platform.claude.com/settings/billing', runway: 'https://dev.runwayml.com/', higgsfield: 'https://console.higgsfield.ai/', deepseek: 'https://platform.deepseek.com/usage', gemini: 'https://aistudio.google.com/usage', apify: 'https://console.apify.com/billing' };
type Cost = { id: number; usd: number; detail: string | null; created_at: string; kind: string };

export function Credits() {
  const { company } = useCompany();
  const conns = useRows<Connection>('connections');
  const since = new Date(); since.setDate(1); since.setHours(0, 0, 0, 0);
  const costs = useRows<Cost>('costs', { order: 'id', limit: 1000 });
  const call = useCall();
  if (conns.isPending || costs.isPending) return <Loading />;
  const month = (costs.data ?? []).filter((c) => new Date(c.created_at) >= since);
  const spent: Record<string, number> = { openai: 0, anthropic: 0 };
  for (const c of month) {
    const a = parse(c.detail).agents ?? {};
    const claude = (a.reviewer ?? 0) + (a.video ?? 0) + (a.photos ?? 0) + (a.writer ?? 0);
    let rest = c.usd - claude;
    for (const k of ['runway', 'higgsfield', 'deepseek', 'gemini']) { spent[k] = (spent[k] ?? 0) + (a[k] ?? 0); rest -= a[k] ?? 0; }
    spent.anthropic += claude; spent.openai += Math.max(rest, 0);
  }
  const rows = PROVIDERS.filter((p) => !['buffer', 'supabase', 'pexels'].includes(p.id)).map((p) => ({ ...p, c: conns.data?.find((c) => c.provider === p.id) }))
    .filter((p) => p.c || p.id === writerOf(company) || !['deepseek', 'gemini', 'custom'].includes(p.id));
  const n = (v: unknown) => (typeof v === 'number' ? v : null);
  return (
    <Page title="Créditos" intro="Quanto a empresa gastou neste mês e o que ainda há em cada conta, quando o serviço informa.">
      <Fail error={conns.error ?? costs.error ?? call.error} />
      <ul className="lines">
        {rows.map(({ id, name, c }) => {
          const used = n(c?.info.used_usd), limit = n(c?.info.limit_usd), credits = n(c?.info.credits);
          return (
            <li key={id} className="row-between">
              <div className="stack" style={{ gap: 4, flex: '1 1 260px' }}>
                <Text size="lg">{name}</Text>
                {!c ? <Text type="supporting" color="secondary">Não conectada</Text>
                  : id === 'runway' && credits !== null ? <Text>{credits.toLocaleString('pt-BR')} créditos disponíveis</Text>
                  : id === 'deepseek' && c.info.balances?.[0] ? <Text>{c.info.balances.map((b: { currency: string; total: string }) => `${b.currency} ${b.total}`).join(' e ')} disponíveis</Text>
                  : id === 'apify' && limit !== null ? <><Text>{usd(Math.max(limit - (used ?? 0), 0))} disponíveis de {usd(limit)} no mês</Text><div className="bar" aria-hidden><i style={{ width: `${Math.min(((used ?? 0) / (limit || 1)) * 100, 100)}%` }} /></div></>
                  : <Text type="supporting" color="secondary">Este serviço não informa o saldo pela chave. Veja na conta.</Text>}
                {c?.checked_at && (credits !== null || limit !== null || c.info.balances) && <Text type="supporting" color="secondary">Lido em {date(c.checked_at)}</Text>}
              </div>
              <div className="row">
                {id === 'custom' ? c && <Text type="supporting" color="secondary">Gasto não calculado</Text> : id !== 'apify' && c && <Text hasTabularNumbers>{usd(spent[id] ?? 0)} no mês</Text>}
                {BILLING[id] && c && <Link href={BILLING[id]} isExternalLink>Abrir conta</Link>}
              </div>
            </li>
          );
        })}
      </ul>
      <div className="stack" style={{ marginTop: 24, justifyItems: 'start' }}>
        <Text as="p" display="block" type="supporting" color="secondary">Os gastos são uma estimativa feita pelo uso registrado aqui. O valor oficial é o da fatura de cada serviço.</Text>
        <Button label="Atualizar saldos" isLoading={call.isPending} onClick={async () => { for (const r of rows) if (r.c && ['runway', 'apify', 'deepseek'].includes(r.id)) await call.mutateAsync({ fn: 'check_connection', args: { provider: r.id } }).catch(() => {}); }} />
      </div>
    </Page>
  );
}
