// Formulários da empresa: os mesmos no onboarding e nas páginas de ajuste.
import { AlertDialog } from '@astryxdesign/core/AlertDialog';
import { Banner } from '@astryxdesign/core/Banner';
import { Button } from '@astryxdesign/core/Button';
import { CheckboxList, CheckboxListItem } from '@astryxdesign/core/CheckboxList';
import { FileInput } from '@astryxdesign/core/FileInput';
import { Heading } from '@astryxdesign/core/Heading';
import { Link } from '@astryxdesign/core/Link';
import { RadioList, RadioListItem } from '@astryxdesign/core/RadioList';
import { Selector } from '@astryxdesign/core/Selector';
import { Switch } from '@astryxdesign/core/Switch';
import { Text } from '@astryxdesign/core/Text';
import { TextArea } from '@astryxdesign/core/TextArea';
import { TextInput } from '@astryxdesign/core/TextInput';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { createContext, useContext, useState, type ReactNode } from 'react';
import { contrast, list } from './format';
import { isActive, api, fileUrl, PROVIDERS, rpc, useAct, useCall, useCompany, useJobs, useRows, useSave, WRITERS, writerOf, type Asset, type Company, type Connection, type Json } from './lib';
import { Block, Fail, Status, Working } from './ui';

/** O onboarding troca o botão Salvar por Continuar. */
export const FormEnd = createContext<null | { label: string; onSaved: () => void; back?: ReactNode }>(null);

function Form({ patch, children, isDisabled }: { patch: () => Json; children: ReactNode; isDisabled?: boolean }) {
  const { save, isPending, error, isSuccess, reset } = useSave();
  const end = useContext(FormEnd);
  return (
    <form className="stack-lg" onChange={() => isSuccess && reset()} onSubmit={async (e) => {
      e.preventDefault();
      if (await save(patch()).then(() => true, () => false)) end?.onSaved();
    }}>
      {children}
      <Fail error={error} />
      <div className={end ? 'setup-actions' : 'row'}>
        {end?.back}
        <Button label={end?.label ?? 'Salvar'} type="submit" variant="primary" isLoading={isPending} isDisabled={isDisabled} />
        {!end && isSuccess && <span role="status"><Text color="secondary">Salvo.</Text></span>}
      </div>
    </form>
  );
}

const Line = (p: { label: string; value: string; onChange: (v: string) => void; description?: string; placeholder?: string; isRequired?: boolean; isOptional?: boolean; type?: 'text' | 'url' }) => <TextInput width="100%" {...p} />;
const Area = (p: { label: string; value: string; onChange: (v: string) => void; description?: string; placeholder?: string; rows?: number; isRequired?: boolean; isOptional?: boolean }) => <TextArea width="100%" rows={3} {...p} />;

/** Estado de um grupo do cadastro (brand.voice, sources...) com um setter por campo. */
function useDraft(initial: Json) {
  const [d, setD] = useState<Json>(initial);
  return { d, setD, set: (k: string) => (v: unknown) => setD((x) => ({ ...x, [k]: v })), s: (k: string): string => d[k] ?? '', l: (k: string): string => (Array.isArray(d[k]) ? d[k].join('\n') : d[k] ?? '') };
}
const lines = (v: unknown): string[] => (Array.isArray(v) ? v : list(String(v ?? '')));

export function CompanyForm() {
  const { company } = useCompany();
  const [name, setName] = useState(company.name);
  const [about, setAbout] = useState<string>(company.brand.about ?? '');
  const i = useDraft(company.brand.identity ?? {});
  return (
    <Form isDisabled={!name.trim()} patch={() => ({ name, brand: { ...company.brand, about, identity: i.d } })}>
      <Line label="Nome" isRequired value={name} onChange={setName} />
      <Line label="Segmento" description="O que a empresa é, em poucas palavras." value={i.s('category')} onChange={i.set('category')} />
      <div className="two">
        <Line label="Site" value={i.s('site')} onChange={i.set('site')} />
        <Line label="Instagram" value={i.s('instagram')} onChange={i.set('instagram')} />
      </div>
      <Line label="Cidade" value={i.s('city')} onChange={i.set('city')} />
      <Area label="Sobre a empresa" rows={6} description="O que vende, para quem e o que faz de diferente. Esse texto orienta todos os posts." value={about} onChange={setAbout} />
    </Form>
  );
}

// ---------- chaves ----------

function KeyRow({ p, c, required }: { p: (typeof PROVIDERS)[number]; c?: Connection; required?: boolean }) {
  const [open, setOpen] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [site, setSite] = useState('');
  const [secret, setSecret] = useState('');
  const [model, setModel] = useState('');
  const isSupabase = p.id === 'supabase', isCustom = p.id === 'custom';
  const address = site.trim().replace(/\/+$/, '');
  const call = useCall();
  const run = (fn: string, args: Json = {}) => call.mutateAsync({ fn, args: { provider: p.id, ...args } }).then(() => { setOpen(false); setSecret(''); }, () => {});
  const status = !c ? (['Sem chave', 'neutral'] as const) : c.status === 'ok' ? (['Conectada', 'success'] as const) : c.status === 'error' ? (['Com problema', 'error'] as const) : (['Conferindo', 'accent'] as const);
  return (
    <li className="stack">
      <div className="row-between">
        <div className="stack" style={{ gap: 4, maxWidth: '52ch' }}>
          <Heading level={3}>{p.name}{required ? '' : ' (opcional)'}</Heading>
          <Text type="supporting" color="secondary">{p.use}</Text>
        </div>
        <div className="row">
          <Status of={status} />
          {c && <Text type="supporting" color="secondary">{isCustom ? c.info.model : `termina em ${c.last4}`}</Text>}
          <Button size="sm" label={c ? 'Alterar' : 'Conectar'} aria-label={`${c ? 'Alterar' : 'Conectar'} ${p.name}`} onClick={() => setOpen(!open)} aria-expanded={open} />
        </div>
      </div>
      {c?.message && <Banner status="error" title={c.message} />}
      {open && (
        <form className="stack" onSubmit={(e) => { e.preventDefault(); run('set_connection', { secret: isSupabase ? `${address} ${secret.trim()}` : isCustom ? `${address} ${model.trim()} ${secret.trim()}` : secret }); }}>
          {isSupabase && <TextInput label="Endereço do projeto" type="url" width="100%" hasAutoFocus value={site} onChange={setSite} placeholder="https://abc.supabase.co" description="No Supabase, em Project Settings, Data API, campo Project URL. Crie um projeto só para isto." />}
          {isCustom && <TextInput label="Endereço da API" type="url" width="100%" hasAutoFocus value={site} onChange={setSite} placeholder="https://openrouter.ai/api/v1" description="O endereço compatível com a OpenAI que o serviço informa. Para um modelo neste computador, use http://host.docker.internal no lugar de http://localhost." />}
          {isCustom && <TextInput label="Nome do modelo" width="100%" value={model} onChange={setModel} description="Exatamente como o serviço escreve." />}
          <TextInput label={c ? `Nova chave ${p.name}` : `Chave ${p.name}`} type="password" autoComplete="off" width="100%" hasAutoFocus={!isSupabase && !isCustom} value={secret} onChange={setSecret}
            description={isSupabase ? 'Use a secret key (sb_secret_...). Fica cifrada neste computador.' : p.id === 'higgsfield' ? 'São duas partes, no formato id:segredo. Fica cifrada neste computador.' : isCustom ? 'Deixe vazio se o serviço não pedir chave.' : 'Fica cifrada neste computador. Depois de salva, a tela só mostra o final.'} />
          <div className="row">
            <Button label="Salvar chave" type="submit" variant="primary" isLoading={call.isPending} isDisabled={isCustom ? !site.trim() || !model.trim() || /\s/.test(model.trim()) : !secret.trim() || (isSupabase && !site.trim())} />
            {c && <Button variant="ghost" label="Testar a atual" isDisabled={c.status === 'checking'} onClick={() => run('check_connection')} />}
            {c && <Button variant="ghost" label="Remover" onClick={() => setRemoving(true)} />}
            {p.url && <Link href={p.url} isExternalLink>Onde pegar a chave</Link>}
          </div>
        </form>
      )}
      <Fail error={call.error} />
      <AlertDialog isOpen={removing} onOpenChange={setRemoving} title={`Remover a chave ${p.name}?`} cancelLabel="Cancelar" actionLabel="Remover"
        description={required ? 'Sem ela, a empresa não consegue criar ou publicar posts.' : 'A ferramenta deixa de usar este serviço nos próximos posts.'} onAction={() => run('delete_connection').then(() => setRemoving(false))} />
    </li>
  );
}

export function Keys() {
  const { company } = useCompany();
  const conns = useRows<Connection>('connections');
  const { save, error } = useSave();
  const [writer, setWriter] = useState(writerOf(company));
  const of = (id: string) => conns.data?.find((c) => c.provider === id);
  const first = (p: (typeof PROVIDERS)[number]) => p.id === writer || !!p.required;
  // as outras IAs só aparecem se forem a escolhida ou já tiverem chave
  const shown = PROVIDERS.filter((p) => first(p) || of(p.id) || !['deepseek', 'gemini', 'custom'].includes(p.id));
  return (
    <div className="stack-lg">
      <RadioList label="Quem escreve os textos" description="Troque quando quiser. As chaves salvas continuam aqui." value={writer} onChange={(text: string) => { setWriter(text); save({ ai: { text } }).catch(() => setWriter(writerOf(company))); }}>
        {WRITERS.map((w) => <RadioListItem key={w.id} value={w.id} label={w.name} description={w.use} />)}
      </RadioList>
      <Fail error={conns.error ?? error} />
      <ul className="lines">{[...shown.filter((p) => p.id === writer), ...shown.filter((p) => p.id !== writer && first(p)), ...shown.filter((p) => !first(p))].map((p) => <KeyRow key={p.id} p={p} c={of(p.id)} required={first(p)} />)}</ul>
    </div>
  );
}

// ---------- arquivos ----------

const KINDS: Record<string, { label: string; accept: string; many?: boolean; hint: string }> = {
  logo_light: { label: 'Logo clara', accept: '.svg,.png', hint: 'Para fundos escuros. SVG ou PNG transparente.' },
  logo_dark: { label: 'Logo escura', accept: '.svg,.png', hint: 'Para fundos claros. SVG ou PNG transparente.' },
  font_regular: { label: 'Fonte regular', accept: '.otf,.ttf,.woff2', hint: 'OTF, TTF ou WOFF2, com licença de uso.' },
  font_medium: { label: 'Fonte média', accept: '.otf,.ttf,.woff2', hint: 'Usada em rótulos e botões.' },
  font_display: { label: 'Fonte de títulos', accept: '.otf,.ttf,.woff2', hint: 'Só se os títulos usarem outra fonte.' },
  photo: { label: 'Fotos', accept: '.jpg,.jpeg,.png,.webp', many: true, hint: 'Entram nas capas. Na vertical, com ao menos 1080 px de largura.' },
  style: { label: 'Estilo das ilustrações', accept: '.jpg,.jpeg,.png,.webp', hint: 'Uma imagem que mostre o traço que você quer.' },
  document: { label: 'Documentos', accept: '.pdf,.txt,.md', many: true, hint: 'Apresentações, estudos e textos que os posts podem usar como base.' },
};
const MB20 = 20 * 1024 * 1024;

export function useUpload(kind: string) {
  const { company } = useCompany();
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (files: File[]) => {
      let id = '';
      for (const f of files) {
        const ext = f.name.split('.').pop()!.toLowerCase();
        if (f.size > MB20) throw { message: `${f.name} passa de 20 MB.` };
        if (!KINDS[kind].accept.split(',').includes(`.${ext}`)) throw { message: `${f.name}: formato não aceito. Use ${KINDS[kind].accept.replaceAll(',', ', ')}.` };
        const path = `${company.id}/${kind}/${crypto.randomUUID()}.${ext}`;
        const file = `files/brand/${path}`;
        await api(file, { method: 'PUT', body: f });
        try { id = await rpc<string>('add_asset', { company: company.id, kind, path, name: f.name, size: f.size }); }
        catch (e) { await api(file, { method: 'DELETE' }); throw e; }
      }
      return id;
    },
    onSettled: () => client.invalidateQueries({ queryKey: [company.id, 'assets'] }),
  });
}

export function Files({ kind }: { kind: string }) {
  const k = KINDS[kind];
  const { company } = useCompany();
  const client = useQueryClient();
  const rows = useRows<Asset>('assets', { order: 'created_at' }).data?.filter((a) => a.kind === kind) ?? [];
  const image = !kind.startsWith('font') && kind !== 'document';
  const up = useUpload(kind);
  const del = useMutation({
    mutationFn: async (a: Asset) => {
      await rpc('delete_asset', { asset: a.id });
      await api(`files/brand/${a.path}`, { method: 'DELETE' });
    },
    onSettled: () => client.invalidateQueries({ queryKey: [company.id, 'assets'] }),
  });
  return (
    <div className="stack">
      <FileInput label={k.label} description={k.hint} accept={k.accept} isMultiple={k.many} value={null} isLoading={up.isPending} width="100%"
        placeholder={rows.length && !k.many ? 'Trocar arquivo' : k.many ? 'Escolher arquivos' : 'Escolher arquivo'} onChange={(f) => { const fs = f ? [f].flat() : []; if (fs.length) up.mutate(fs); }} />
      <Fail error={up.error ?? del.error} />
      {rows.length > 0 && (
        <div className={image ? 'files' : 'stack'}>
          {rows.map((a) => (
            <div key={a.id} className={image ? 'file' : 'row-between'}>
              {image && <img className={kind === 'logo_light' ? 'dark' : kind} src={fileUrl('brand', a.path)} alt={a.name} loading="lazy" />}
              <Text type="supporting" maxLines={1}>{a.name}</Text>
              <Button size="sm" variant="ghost" label="Remover" aria-label={`Remover ${a.name}`} isLoading={del.isPending && del.variables?.id === a.id} onClick={() => del.mutate(a)} />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ---------- marca ----------

const COLORS = [['paper', 'Fundo', '#F7F6F3'], ['surface', 'Fundo de apoio', '#ECEAE5'], ['ink', 'Texto', '#121212'], ['accent', 'Destaque', '#1C1C1C']] as const;
const IG = [['foto-cheia', 'Foto cheia'], ['tipografico', 'Só texto'], ['split', 'Foto e texto']];
const LI = [['infografico-doc', 'Infográfico em PDF'], ['infografico', 'Infográfico em uma imagem'], ['documento', 'PDF em páginas'], ['destaque', 'Imagem com uma frase'], ['texto', 'Post sem imagem']];

/** Sugestão feita a partir do site; preenche o que ainda está vazio e a pessoa confere. */
export function suggested(company: Company, s: Json): Json {
  const b = company.brand;
  const fill = (cur: Json | undefined, add: Json) => ({ ...add, ...Object.fromEntries(Object.entries(cur ?? {}).filter(([, v]) => (Array.isArray(v) ? v.length : v))) });
  return {
    ...b,
    identity: fill(b.identity, { category: s.category }),
    voice: fill(b.voice, { audience: s.audience, tone: s.tone, rules: s.rules }),
    visual: fill(b.visual, { paper: s.paper, ink: s.ink, accent: s.accent, photo_mood: s.photo_mood }),
    research: fill(b.research, { subject: s.subject }),
    pillars: b.pillars?.length ? b.pillars : s.pillars,
  };
}

export function Suggest() {
  const { company } = useCompany();
  const jobs = useJobs().filter((j) => j.kind === 'suggest_brand');
  const { act, isPending, error } = useAct();
  const { save, ...saving } = useSave();
  if (writerOf(company) === 'claude_app') return <Text type="supporting" color="secondary">A sugestão automática precisa de uma IA com chave. Com a assinatura do Claude, preencha os campos abaixo.</Text>;
  const last = jobs[0];
  const site = company.brand.identity?.site;
  const ready = last?.status === 'done' && last.result?.brand && company.brand.suggestion !== last.id;
  return (
    <div className="stack">
      {last && isActive(last) ? <Working job={last} /> : ready ? (
        <Banner status="info" title="A sugestão está pronta" description="Ela preenche só os campos vazios. Você confere e muda o que quiser."
          endContent={<Button label="Preencher" variant="primary" isLoading={saving.isPending} onClick={() => save({ brand: { ...suggested(company, last.result!.brand), suggestion: last.id } })} />} />
      ) : (
        <div className="row">
          <Button label="Sugerir a partir do site" isLoading={isPending} isDisabled={!site && !company.brand.about} onClick={() => act('suggest_brand', { url: site ?? '', text: company.brand.about ?? '' })} />
          <Text type="supporting" color="secondary">Usa a IA que você escolheu para ler seu site e propor cores, tom de voz e pilares.</Text>
        </div>
      )}
      {last?.status === 'failed' && <Banner status="error" title={last.error} />}
      <Fail error={error ?? saving.error} />
    </div>
  );
}

type Model = { name: string; instagram: string; linkedin: string; colors?: Json; notes?: string };
const MAX_MODELS = 5;

/** Marca de antes dos modelos: cada par de layouts escolhidos vira um modelo. */
export function modelsOf(brand: Json): Model[] {
  if (brand.models?.length) return brand.models;
  const ig: string[] = brand.instagram_layouts?.length ? brand.instagram_layouts : IG.map((x) => x[0]);
  const li: string[] = brand.linkedin_layouts?.length ? brand.linkedin_layouts : ['infografico-doc', 'infografico'];
  return Array.from({ length: Math.min(Math.max(ig.length, li.length), MAX_MODELS) }, (_, i) => ({ name: `Modelo ${i + 1}`, instagram: ig[i % ig.length], linkedin: li[i % li.length] }));
}

function Colors({ value, base, onChange }: { value: Json; base?: Json; onChange: (k: string, v: string) => void }) {
  const at = (k: (typeof COLORS)[number]): string => value[k[0]] || base?.[k[0]] || k[2];
  return (
    <>
      <div className="colors">
        {COLORS.map((c) => (
          <label className="color" key={c[0]}>
            <Text type="label">{c[1]}</Text>
            <input type="color" value={at(c)} onChange={(e) => onChange(c[0], e.target.value.toUpperCase())} />
            <Text type="supporting" color="secondary">{at(c)}</Text>
          </label>
        ))}
      </div>
      {contrast(at(COLORS[0]), at(COLORS[2])) < 4.5 && <Banner status="warning" title="O texto pode ficar difícil de ler sobre esse fundo." description="Escolha um texto mais escuro ou um fundo mais claro." />}
    </>
  );
}

function Models({ value, base, onChange }: { value: Model[]; base: Json; onChange: (m: Model[]) => void }) {
  const edit = (i: number, patch: Partial<Model>) => onChange(value.map((m, j) => (j === i ? { ...m, ...patch } : m)));
  const free = () => { let n = value.length + 1; while (value.some((m) => m.name === `Modelo ${n}`)) n++; return `Modelo ${n}`; };
  const pick = (all: string[][]) => all.map(([value, label]) => ({ value, label }));
  return (
    <fieldset style={{ border: 0, padding: 0, margin: 0 }} className="stack">
      <legend style={{ padding: 0, marginBottom: 12 }}><Text type="label">Modelos de post</Text><Text as="p" display="block" type="supporting" color="secondary">Até {MAX_MODELS}. Eles se revezam a cada post, e você pode escolher um ao aprovar o tema.</Text></legend>
      <ul className="lines">
        {value.map((m, i) => (
          <li key={i} className="stack">
            <div className="row" style={{ flexWrap: 'nowrap', alignItems: 'flex-end' }}>
              <TextInput label={`Nome do modelo ${i + 1}`} width="100%" value={m.name} onChange={(name) => edit(i, { name })} />
              {value.length > 1 && <Button style={{ flex: 'none' }} variant="ghost" label="Remover" aria-label={`Remover ${m.name}`} onClick={() => onChange(value.filter((_, j) => j !== i))} />}
            </div>
            <div className="two">
              <Selector label="Capa no Instagram" width="100%" value={m.instagram} onChange={(instagram) => edit(i, { instagram })} options={pick(IG)} />
              <Selector label="Formato no LinkedIn" width="100%" value={m.linkedin} onChange={(linkedin) => edit(i, { linkedin })} options={pick(LI)} />
            </div>
            <Switch label="Cores próprias" description="Desligado, usa as cores da marca." value={!!Object.keys(m.colors ?? {}).length}
              onChange={(on) => edit(i, { colors: on ? Object.fromEntries(COLORS.map((c) => [c[0], base[c[0]] || c[2]])) : {} })} />
            {!!Object.keys(m.colors ?? {}).length && <Colors value={m.colors!} onChange={(k, v) => edit(i, { colors: { ...m.colors, [k]: v } })} />}
            <Area label="Orientação de texto" isOptional rows={2} description="Ex.: abrir com uma pergunta, passo a passo curto." value={m.notes ?? ''} onChange={(notes) => edit(i, { notes })} />
          </li>
        ))}
      </ul>
      {value.length < MAX_MODELS && <div><Button size="sm" label="Adicionar modelo" onClick={() => onChange([...value, { name: free(), instagram: IG[value.length % IG.length][0], linkedin: LI[value.length % LI.length][0] }])} /></div>}
    </fieldset>
  );
}

export function LookForm() {
  const { company } = useCompany();
  const v = useDraft(company.brand.visual ?? {});
  const [models, setModels] = useState(() => modelsOf(company.brand));
  const names = models.map((m) => m.name.trim());
  const repeated = new Set(names).size < names.length;
  return (
    <Form isDisabled={repeated || names.some((n) => !n)} patch={() => ({ brand: { ...company.brand, visual: { ...v.d, photo_avoid: lines(v.d.photo_avoid) }, models: models.map((m, i) => ({ ...m, name: names[i] })) } })}>
      <Colors value={v.d} onChange={(k, c) => v.set(k)(c)} />
      <Line label="Nome da fonte" description="Uma fonte do Google Fonts ou a que você enviou. Vazio usa Inter." value={v.s('font_family')} onChange={v.set('font_family')} />
      <Area label="Como devem ser as fotos" description="Luz, ambiente e assunto." value={v.s('photo_mood')} onChange={v.set('photo_mood')} />
      <Area label="O que evitar nas fotos" description="Um item por linha." value={v.l('photo_avoid')} onChange={v.set('photo_avoid')} />
      <Models value={models} base={v.d} onChange={setModels} />
      {repeated && <Banner status="error" title="Dois modelos têm o mesmo nome. Dê um nome diferente a cada um." />}
    </Form>
  );
}

export function BrandPreview() {
  const last = useJobs().find((j) => j.kind === 'preview_brand');
  const { act, isPending, error } = useAct();
  const files: string[] = last?.result?.files ?? [];
  return (
    <div className="stack">
      {last && isActive(last) ? <Working job={last} /> : <div className="row"><Button label={files.length ? 'Atualizar prévia' : 'Ver prévia'} isLoading={isPending} onClick={() => act('preview_brand')} /><Text type="supporting" color="secondary">Texto de exemplo com a marca salva. Não gasta créditos.</Text></div>}
      {last?.status === 'failed' && <Banner status="error" title={last.error} />}
      <Fail error={error} />
      {files.length > 0 && <div className="reel" tabIndex={0} role="region" aria-label="Prévia da marca" style={{ maxWidth: 420 }}>{files.map((f, i) => <img key={f} className="shot" src={fileUrl('posts', f)} alt={`Exemplo ${i + 1} de ${files.length}`} />)}</div>}
    </div>
  );
}

export function VoiceForm() {
  const { company } = useCompany();
  const v = useDraft(company.brand.voice ?? {});
  const [banned, setBanned] = useState<string>((company.brand.banned ?? []).join('\n'));
  return (
    <Form isDisabled={!v.s('tone').trim()} patch={() => ({ brand: { ...company.brand, voice: { ...v.d, rules: lines(v.d.rules) }, banned: lines(banned) } })}>
      <Area label="Público" description="Quem você quer alcançar e o que essa pessoa procura." value={v.s('audience')} onChange={v.set('audience')} />
      <Area label="Tom de voz" isRequired description="Como a marca fala. Ex.: direto, sem jargão, com exemplos do dia a dia." value={v.s('tone')} onChange={v.set('tone')} />
      <Area label="Regras de texto" description="Uma por linha." rows={4} value={v.l('rules')} onChange={v.set('rules')} />
      <Area label="Palavras proibidas" description="Uma por linha." value={banned} onChange={setBanned} />
    </Form>
  );
}

// ---------- conteúdo ----------

export function ContentForm() {
  const { company } = useCompany();
  const [subject, setSubject] = useState<string>(company.brand.research?.subject ?? '');
  const [pillars, setPillars] = useState<{ name: string; desc: string }[]>(company.brand.pillars?.length ? company.brand.pillars : [{ name: '', desc: '' }]);
  const c = useDraft(company.brand.content ?? {});
  const edit = (i: number, k: 'name' | 'desc') => (v: string) => setPillars(pillars.map((p, j) => (j === i ? { ...p, [k]: v } : p)));
  const filled = pillars.filter((p) => p.name.trim());
  return (
    <Form isDisabled={!subject.trim() || !filled.length} patch={() => ({ brand: { ...company.brand, research: { ...company.brand.research, subject }, pillars: filled, content: c.d } })}>
      <Line label="Tema principal" isRequired description="Orienta a pesquisa. Ex.: gestão financeira para clínicas." value={subject} onChange={setSubject} />
      <fieldset style={{ border: 0, padding: 0, margin: 0 }} className="stack">
        <legend style={{ padding: 0, marginBottom: 12 }}><Text type="label">Pilares de conteúdo</Text><Text as="p" display="block" type="supporting" color="secondary">Os assuntos fixos do seu perfil, de um a quatro. Cada post entra em um deles.</Text></legend>
        {pillars.map((p, i) => (
          <div key={i} className="stack" style={{ gap: 8 }}>
            <Line label={`Pilar ${i + 1}`} value={p.name} onChange={edit(i, 'name')} />
            <div className="row" style={{ flexWrap: 'nowrap', alignItems: 'flex-end' }}>
              <Line label={`O que entra no pilar ${i + 1}`} value={p.desc} onChange={edit(i, 'desc')} />
              {pillars.length > 1 && <Button variant="ghost" label="Remover" aria-label={`Remover pilar ${i + 1}`} onClick={() => setPillars(pillars.filter((_, j) => j !== i))} />}
            </div>
          </div>
        ))}
        {pillars.length < 4 && <div><Button size="sm" label="Adicionar pilar" onClick={() => setPillars([...pillars, { name: '', desc: '' }])} /></div>}
      </fieldset>
      <Area label="Orientações para os slides" isOptional value={c.s('copy')} onChange={c.set('copy')} />
      <Area label="Orientações para as legendas" isOptional value={c.s('captions')} onChange={c.set('captions')} />
    </Form>
  );
}

export function SourcesForm() {
  const { company } = useCompany();
  const s = useDraft(company.sources);
  return (
    <Form patch={() => ({ sources: Object.fromEntries(['sites', 'terms', 'instagram', 'youtube'].map((k) => [k, lines(s.d[k])])) })}>
      <Area label="Sites de referência" description="Um por linha." value={s.l('sites')} onChange={s.set('sites')} />
      <Area label="Termos de pesquisa" description="Um por linha. Entram na busca de notícias e tendências." value={s.l('terms')} onChange={s.set('terms')} />
      <Area label="Perfis do Instagram" description="Um por linha, com ou sem @. Precisa da chave do Apify." value={s.l('instagram')} onChange={s.set('instagram')} />
      <Area label="Canais do YouTube" description="O ID do canal, um por linha. Começa com UC e aparece em Sobre > Compartilhar canal > Copiar ID." value={s.l('youtube')} onChange={s.set('youtube')} />
    </Form>
  );
}

// ---------- redes e agenda ----------

export const DAYS: [string, string][] = [['MON', 'Segunda'], ['TUE', 'Terça'], ['WED', 'Quarta'], ['THU', 'Quinta'], ['FRI', 'Sexta'], ['SAT', 'Sábado'], ['SUN', 'Domingo']];
export const slotsOf = (p: Json): { day: string; time: string }[] => (p.slots?.length ? p.slots : [{ day: 'TUE', time: '10:00' }, { day: 'THU', time: '10:00' }]);
const NETS: [string, string][] = [['instagram', 'Instagram'], ['linkedin', 'LinkedIn']];
const ZONES = ['America/Sao_Paulo', 'America/Manaus', 'America/Cuiaba', 'America/Fortaleza', 'America/Rio_Branco', 'America/Noronha', 'Europe/Lisbon', 'America/New_York'];

export function PostingForm() {
  const { company } = useCompany();
  const p = useDraft({ networks: ['instagram'], timezone: 'America/Sao_Paulo', stories: true, weekly_day: 0, weekly_time: '09:00', per_week: 2, ...company.posting, slots: slotsOf(company.posting) });
  const chans: { id: string; service: string; name: string; ok: boolean }[] = useRows<Connection>('connections').data?.find((c) => c.provider === 'buffer')?.info.channels ?? [];
  const slots = p.d.slots as { day: string; time: string }[];
  const edit = (i: number, patch: Json) => p.set('slots')(slots.map((s, j) => (j === i ? { ...s, ...patch } : s)));
  const channels = p.d.channels ?? {};
  const nets: string[] = p.d.networks;
  const chosen = (net: string) => channels[net] ?? chans.find((c) => c.service === net && c.ok)?.id;
  const byClaude = writerOf(company) === 'claude_app';
  const time = /^([01]\d|2[0-3]):[0-5]\d$/;
  return (
    <Form isDisabled={!nets.length || !slots.length || slots.some((s) => !time.test(s.time)) || (p.d.weekly && !time.test(p.s('weekly_time')))}
      patch={() => ({ posting: { ...p.d, channels: Object.fromEntries(nets.map((n) => [n, chosen(n)])) } })}>
      <CheckboxList label="Onde publicar" isRequired value={nets} onChange={p.set('networks')}>
        {NETS.map(([id, n]) => <CheckboxListItem key={id} value={id} label={n} />)}
      </CheckboxList>
      {NETS.filter(([n]) => nets.includes(n)).map(([n, label]) => {
        const opts = chans.filter((c) => c.service === n);
        return opts.length ? (
          <Selector key={n} label={`Conta do ${label}`} width="100%" value={chosen(n)} onChange={(v) => p.set('channels')({ ...channels, [n]: v })}
            options={opts.map((c) => ({ value: c.id, label: c.ok ? c.name : `${c.name} (reconecte no Buffer)`, disabled: !c.ok }))} />
        ) : <Banner key={n} status="warning" title={`Não há ${label} no seu Buffer.`} description="Conecte a conta no Buffer e teste a chave de novo em Conexões." />;
      })}
      {nets.includes('instagram') && <Switch label="Publicar também nos stories" value={p.d.stories !== false} onChange={p.set('stories')} />}
      <fieldset style={{ border: 0, padding: 0, margin: 0 }} className="stack">
        <legend style={{ padding: 0, marginBottom: 12 }}><Text type="label">Horários de publicação</Text></legend>
        {slots.map((s, i) => (
          <div key={i} className="row">
            <Selector label={`Dia ${i + 1}`} isLabelHidden width={150} value={s.day} onChange={(day) => edit(i, { day })} options={DAYS.map(([value, label]) => ({ value, label }))} />
            <TextInput label={`Hora ${i + 1}`} isLabelHidden width={90} value={s.time} onChange={(t) => edit(i, { time: t })} placeholder="10:00" status={time.test(s.time) ? undefined : { type: 'error' }} />
            {slots.length > 1 && <Button size="sm" variant="ghost" label="Remover" aria-label={`Remover horário ${i + 1}`} onClick={() => p.set('slots')(slots.filter((_, j) => j !== i))} />}
          </div>
        ))}
        {slots.length < 14 && <div><Button size="sm" label="Adicionar horário" onClick={() => p.set('slots')([...slots, { day: 'MON', time: '10:00' }])} /></div>}
      </fieldset>
      <Selector label="Fuso horário" width="100%" value={p.s('timezone')} onChange={p.set('timezone')} options={ZONES.map((z) => ({ value: z, label: z.split('/')[1].replace('_', ' ') }))} />
      <Switch label="Pesquisar temas toda semana" description={byClaude ? 'Com a assinatura do Claude, peça a pesquisa na conversa.' : 'Os temas aparecem em Início para você aprovar. Usa créditos da sua IA.'} isDisabled={byClaude} value={!byClaude && !!p.d.weekly} onChange={p.set('weekly')} />
      {!byClaude && p.d.weekly && (
        <div className="row" style={{ alignItems: 'flex-end' }}>
          <Selector label="Dia" width={150} value={String(p.d.weekly_day)} onChange={(v) => p.set('weekly_day')(Number(v))} options={DAYS.map(([, label], i) => ({ value: String(i), label }))} />
          <TextInput label="Hora" width={90} value={p.s('weekly_time')} onChange={p.set('weekly_time')} status={time.test(p.s('weekly_time')) ? undefined : { type: 'error' }} />
          <Selector label="Temas" width={100} value={String(p.d.per_week)} onChange={(v) => p.set('per_week')(Number(v))} options={['1', '2', '3', '4', '5']} />
        </div>
      )}
      <Switch label="Meu plano do Buffer é pago" description="O plano grátis aceita até 10 publicações na fila por rede. A ferramenta confere esse limite antes de agendar." value={!!p.d.buffer_paid} onChange={p.set('buffer_paid')} />
    </Form>
  );
}

export const FilesBlock = ({ title, hint, kinds }: { title: string; hint?: string; kinds: string[] }) => <Block title={title} hint={hint}>{kinds.map((k) => <Files key={k} kind={k} />)}</Block>;
