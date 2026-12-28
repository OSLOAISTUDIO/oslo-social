import { AlertDialog } from '@astryxdesign/core/AlertDialog';
import { Banner } from '@astryxdesign/core/Banner';
import { Button } from '@astryxdesign/core/Button';
import { DateTimeInput, type ISODateTimeString } from '@astryxdesign/core/DateTimeInput';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { Heading } from '@astryxdesign/core/Heading';
import { Link } from '@astryxdesign/core/Link';
import { RadioList, RadioListItem } from '@astryxdesign/core/RadioList';
import { Selector } from '@astryxdesign/core/Selector';
import { SegmentedControl, SegmentedControlItem } from '@astryxdesign/core/SegmentedControl';
import { Tab, TabList } from '@astryxdesign/core/TabList';
import { Text } from '@astryxdesign/core/Text';
import { TextArea } from '@astryxdesign/core/TextArea';
import { TextInput } from '@astryxdesign/core/TextInput';
import { Link as RouteLink, useNavigate, useParams } from '@tanstack/react-router';
import { useEffect, useState } from 'react';
import { DAYS, slotsOf, useUpload } from './forms';
import { date, latest, parse, pieces, postStatus, usd, zoned } from './format';
import { fileUrl, isActive, isHalted, writerOf, useAct, useCompany, useJobs, useRows, type Asset, type Connection, type Job, type Json, type Post, type Topic } from './lib';
import { Fail, Halted, Loading, Page, Status, Working } from './ui';
import { FileInput } from '@astryxdesign/core/FileInput';

const usePosts = () => useRows<Post>('posts', { order: 'id', limit: 500 });

function PostGrid({ posts }: { posts: Post[] }) {
  const { company } = useCompany();
  const covers = posts.map((p) => pieces(parse(p.content), company.id).instagram[0]);
  return (
    <div className="posts">
      {posts.map((p, i) => {
        const title = parse(p.content).slides?.[0]?.title?.replace(/\n/g, ' ') ?? 'Post';
        return (
          <RouteLink key={p.id} className="post-link" to="/posts/$id" params={{ id: String(p.id) }}>
            {covers[i] ? <img className="shot" src={fileUrl('posts', covers[i])} alt="" loading="lazy" /> : <span className="shot" />}
            <Text maxLines={2} hasTruncateTooltip={false}>{title}</Text>
            <span className="row-between"><Status of={postStatus(p)} /><Text type="supporting" color="secondary">{date(p.created_at, false)}</Text></span>
          </RouteLink>
        );
      })}
    </div>
  );
}

const TABS: [string, string, string[]][] = [['todos', 'Todos', []], ['aprovar', 'Para aprovar', ['review']], ['aprovados', 'Aprovados', ['approved']], ['enviados', 'Enviados', ['published', 'failed']], ['descartados', 'Descartados', ['discarded']]];

export function Posts() {
  const posts = usePosts();
  const [tab, setTab] = useState('todos');
  if (posts.isPending) return <Loading />;
  const all = latest(posts.data ?? []);
  const of = (t: string) => { const s = TABS.find((x) => x[0] === t)![2]; return s.length ? all.filter((p) => s.includes(p.status)) : all.filter((p) => p.status !== 'discarded'); };
  const shown = of(tab);
  return (
    <Page title="Posts" actions={<Button label="Criar post" variant="primary" href="/criar" />}>
      <Fail error={posts.error} />
      <div style={{ marginBottom: 32 }}><TabList value={tab} onChange={setTab} hasDivider>{TABS.map(([v, l]) => <Tab key={v} value={v} label={`${l} ${of(v).length}`} />)}</TabList></div>
      {shown.length ? <PostGrid posts={shown} /> : <EmptyState title="Nenhum post nesta lista" description="Peça um post sobre um tema, um link ou um texto." actions={<Button label="Criar post" href="/criar" />} />}
    </Page>
  );
}

// ---------- temas ----------

const PAID: Record<string, string> = { runway: 'Runway', higgsfield: 'Higgsfield' };
const titleOf = (p: Post): string => parse(p.content).slides?.[0]?.title?.replace(/\n/g, ' ') ?? 'Post';
const POSTED = ['approve_topic', 'replace_topic', 'direct_topic', 'discard_topic'];
function TopicRow({ t, error }: { t: Topic; error?: string | null }) {
  const p = parse(t.payload);
  const { company } = useCompany();
  const conns = useRows<Connection>('connections').data;
  const [model, setModel] = useState('');
  const { act, isPending, variables, error: failed } = useAct();
  const [text, setText] = useState('');
  const [open, setOpen] = useState(false);
  const paid = Object.keys(PAID).filter((k) => conns?.some((c) => c.provider === k && c.status === 'ok'));
  const models: { name: string }[] = company.brand.models ?? [];
  const doing = (a: string) => isPending && variables?.args?.action === a;
  const go = (a: string, args: Json = {}) => act(a, { topic_id: t.id, ...args });
  return (
    <li className="stack">
      <div className="stack" style={{ gap: 6, maxWidth: '70ch' }}>
        <Heading level={3}>{t.title}</Heading>
        <Text as="p" display="block">{p.synopsis}</Text>
        {p.why_now && <Text as="p" display="block" color="secondary">{p.why_now}</Text>}
        <div className="row">
          {(p.sources ?? []).slice(0, 4).map((s: Json) => /^https?:/.test(s.url) && <Link key={s.url} href={s.url} isExternalLink type="supporting" color="secondary">{s.name}</Link>)}
        </div>
      </div>
      {error && <Banner status="error" title={error} />}
      {models.length > 1 && <Selector label="Modelo do post" width={280} value={model || 'auto'} onChange={(v) => setModel(v === 'auto' ? '' : v)} options={[{ value: 'auto', label: 'O próximo do revezamento' }, ...models.map((m) => ({ value: m.name, label: m.name }))]} />}
      <div className="row">
        <Button label={paid.length ? 'Criar com fotos grátis' : 'Criar post'} aria-label={`Criar post: ${t.title}`} variant="primary" isLoading={doing(POSTED[0])} onClick={() => go('approve_topic', { media: 'free', model })} />
        {paid.map((k) => <Button key={k} label={`Criar com ${PAID[k]}`} tooltip={`Gera fotos e capa em vídeo. Consome créditos do ${PAID[k]}.`} onClick={() => go('approve_topic', { media: k, model })} />)}
        <Button label="Outro tema" isLoading={doing(POSTED[1])} onClick={() => go('replace_topic')} />
        <Button label="Mudar o rumo" variant="ghost" aria-expanded={open} onClick={() => setOpen(!open)} />
        <Button label="Descartar" variant="ghost" isLoading={doing(POSTED[3])} onClick={() => go('discard_topic')} />
      </div>
      {open && (
        <form className="stack" onSubmit={(e) => { e.preventDefault(); go('direct_topic', { text }); }}>
          <TextArea label="Novo rumo" description="Ex.: falar de custo, com exemplo de empresa pequena." width="100%" value={text} onChange={setText} hasAutoFocus />
          <div><Button label="Buscar nesse rumo" type="submit" variant="primary" isLoading={doing(POSTED[2])} isDisabled={!text.trim()} /></div>
        </form>
      )}
      <Fail error={failed} />
    </li>
  );
}

const PERSONAL = ['check_connection', 'writing_guide', 'suggest_brand', 'preview_brand', 'metrics'];

export function Home() {
  const topics = useRows<Topic>('topics', { eq: { status: 'proposed' }, order: 'id' });
  const posts = usePosts();
  const jobs = useJobs().filter((j) => !PERSONAL.includes(j.kind));
  if (topics.isPending || posts.isPending) return <Loading />;
  const mine = latest(posts.data ?? []);
  const by = (...s: string[]) => mine.filter((p) => s.includes(p.status));
  const running = jobs.filter(isActive), halted = jobs.filter(isHalted);
  // última pesquisa falhou e nada veio depois: mostra o motivo
  const lastResearch = jobs.find((j) => ['research', 'replace', 'direct'].includes(j.kind));
  const review = by('review'), approved = by('approved'), failed = by('failed');
  const empty = !topics.data?.length && !review.length && !approved.length && !failed.length && !running.length && !halted.length;
  const failedJob = (t: Topic) => jobs.find((j) => j.ref === `topic:${t.id}`)?.error;
  return (
    <Page title="Início" actions={!empty && <Button label="Criar post" variant="primary" href="/criar" />}>
      <Fail error={topics.error ?? posts.error} />
      <div className="stack-lg" style={{ gap: 56 }}>
        {running.length > 0 && <ul className="lines">{running.map((j) => <li key={j.id}><Working job={j} /></li>)}</ul>}
        {halted.length > 0 && <ul className="lines">{halted.map((j) => <li key={j.id}><Halted job={j} /></li>)}</ul>}
        {lastResearch?.status === 'failed' && <Banner status="error" title={lastResearch.error} />}
        {!!topics.data?.length && <section className="stack"><Heading level={2}>Temas para decidir</Heading><ul className="lines">{topics.data.map((t) => <TopicRow key={t.id} t={t} error={failedJob(t)} />)}</ul></section>}
        {([['Posts para aprovar', review], ['Aprovados, falta publicar', approved], ['Com falha na publicação', failed]] as [string, Post[]][]).map(([h, l]) => l.length > 0 && <section key={h} className="stack-lg"><Heading level={2}>{h}</Heading><PostGrid posts={l} /></section>)}
        {empty && <EmptyState title="Nada esperando por você" description="Peça um post sobre um tema, cole um link ou deixe a ferramenta pesquisar." actions={<Button label="Criar post" variant="primary" href="/criar" />} />}
      </div>
    </Page>
  );
}

// ---------- criar ----------

export function Create() {
  const { act, isPending, error } = useAct();
  const [mode, setMode] = useState('request');
  const [text, setText] = useState('');
  const [kind, setKind] = useState('link');
  const [reference, setReference] = useState('');
  const [refPost, setRefPost] = useState('');
  const { company } = useCompany();
  const posts = latest(usePosts().data ?? []);
  const [slots, setSlots] = useState('2');
  const navigate = useNavigate();
  const jobs = useJobs().filter((j) => j.kind === 'research' && isActive(j));
  const [sent, setSent] = useState(false);
  useEffect(() => { if (sent && !isPending) { if (error) setSent(false); else navigate({ to: '/' }); } }, [sent, isPending, error, navigate]);
  const asking = mode === 'reference' ? { text, ...(kind === 'post' ? { ref_post: Number(refPost) } : { reference }) } : { text };
  const missing = mode === 'request' ? !text.trim() : mode === 'reference' && !(kind === 'post' ? refPost : reference.trim());
  if (writerOf(company) === 'claude_app') return (
    <Page title="Criar post">
      <EmptyState title="Peça na conversa do Claude" description="Os textos saem da sua assinatura do Claude. Abra o Claude Code, diga o tema ou mande a referência, e o post aparece aqui para você aprovar." actions={<Button label="Como usar no Claude" variant="primary" href="/claude" />} />
    </Page>
  );
  return (
    <Page title="Criar post" intro="Primeiro vem o tema, com as fontes. Você aprova e o carrossel é criado para as redes escolhidas em Publicação.">
      <form className="stack-lg" style={{ maxWidth: 680 }} onSubmit={(e) => { e.preventDefault(); setSent(true); if (mode !== 'research') act('request', asking); else act('research', { text, slots: Number(slots) }); }}>
        <RadioList label="De onde parte o post" value={mode} onChange={(v: string) => setMode(v)}>
          <RadioListItem value="request" label="De um tema meu" description="Você escreve a ideia, com ou sem link." />
          <RadioListItem value="reference" label="De uma referência" description="Um vídeo, um texto ou outro post. Serve só de contexto: o post fala do assunto, sem citar o material." />
          <RadioListItem value="research" label="De uma pesquisa" description="A ferramenta busca assuntos recentes ligados ao seu tema principal." />
        </RadioList>
        {mode === 'reference' ? (
          <>
            <SegmentedControl label="Tipo de referência" value={kind} onChange={(v) => { setKind(v); setReference(''); }}>
              <SegmentedControlItem value="link" label="Vídeo ou link" /><SegmentedControlItem value="text" label="Texto" /><SegmentedControlItem value="post" label="Post meu" />
            </SegmentedControl>
            {kind === 'link' && <TextInput label="Endereço" isRequired width="100%" value={reference} onChange={setReference} placeholder="https://" description="Vídeo do YouTube, artigo ou post de outra pessoa. Vídeo longo é resumido antes de virar post." />}
            {kind === 'text' && <TextArea label="Texto de referência" isRequired rows={8} width="100%" value={reference} onChange={setReference} />}
            {kind === 'post' && (posts.length ? <Selector label="Post" width="100%" value={refPost} onChange={setRefPost} placeholder="Escolha um post" options={posts.map((p) => ({ value: String(p.id), label: titleOf(p) }))} /> : <Text color="secondary">Você ainda não tem posts.</Text>)}
            <TextArea label="O que você quer do post" isOptional width="100%" value={text} onChange={setText} description="Ex.: foco em como aplicar isso numa clínica." />
          </>
        ) : mode === 'request' ? (
          <TextArea label="Tema, link ou texto" isRequired rows={8} width="100%" value={text} onChange={setText} description="Com link ou texto, o post usa só esse material como base." />
        ) : (
          <>
            <TextArea label="Foco da pesquisa" isOptional width="100%" value={text} onChange={setText} description="Ex.: novidades que afetam pequenas empresas." />
            <div className="stack" style={{ gap: 8 }}><Text type="label">Quantos temas</Text><SegmentedControl label="Quantos temas" value={slots} onChange={setSlots}>{['1', '2', '3', '4', '5'].map((n) => <SegmentedControlItem key={n} value={n} label={n} />)}</SegmentedControl></div>
          </>
        )}
        {mode === 'research' && jobs.some((j) => j.ref === 'research') && <Banner status="info" title="Já há uma pesquisa em andamento. Espere ela terminar." />}
        <Fail error={error} />
        <div><Button label={mode === 'research' ? 'Pesquisar' : 'Buscar o tema'} type="submit" variant="primary" size="lg" isLoading={isPending} isDisabled={missing} /></div>
      </form>
    </Page>
  );
}

// ---------- um post ----------

function Preview({ content }: { content: Json }) {
  const { company } = useCompany();
  const p = pieces(content, company.id);
  const [view, setView] = useState<'instagram' | 'stories' | 'linkedin'>('instagram');
  const li = p.linkedin.length ? p.linkedin : [];
  const files = view === 'linkedin' ? li : p[view];
  const name = { instagram: 'Instagram', stories: 'Stories', linkedin: 'LinkedIn' };
  const nets: string[] = company.posting.networks ?? ['instagram'];
  const views = (['instagram', ...(company.posting.stories === false ? [] : ['stories']), ...(nets.includes('linkedin') ? ['linkedin'] : [])] as (keyof typeof name)[]);
  return (
    <div className="stack">
      {views.length > 1 && <SegmentedControl label="Rede" value={view} onChange={(v) => setView(v as typeof view)}>{views.map((v) => <SegmentedControlItem key={v} value={v} label={name[v]} />)}</SegmentedControl>}
      {files.length ? (
        <>
          <div key={view} className={`reel ${view}`} tabIndex={0} role="region" aria-label={`Imagens do ${name[view]}, role para o lado`}>
            {files.map((f, i) => (view === 'instagram' && p.video?.index === i
              ? <video key={f} className="shot" src={fileUrl('posts', p.video.key)} poster={fileUrl('posts', f)} controls muted loop playsInline aria-label="Capa em vídeo" />
              : <img key={f} className="shot" src={fileUrl('posts', f)} alt={slideAlt(content, view, i)} />))}
          </div>
          <Text type="supporting" color="secondary">{files.length} {files.length === 1 ? 'imagem' : 'imagens, role para o lado'}</Text>
        </>
      ) : <Text color="secondary">No LinkedIn, este post sai só com o texto.</Text>}
    </div>
  );
}

const slideAlt = (c: Json, view: string, i: number) => { const s = view === 'linkedin' ? null : c.slides?.[i]; return s ? `Slide ${i + 1}: ${[s.title, s.lead, s.body].filter(Boolean).join(' ')}`.replace(/\n/g, ' ') : `Página ${i + 1}`; };

function Review({ post, content, busy }: { post: Post; content: Json; busy: boolean }) {
  const { act, isPending, variables, error } = useAct();
  const [open, setOpen] = useState<'' | 'revise' | 'captions' | 'photo'>('');
  const [text, setText] = useState('');
  const [discard, setDiscard] = useState(false);
  const photos = useRows<Asset>('assets', { order: 'created_at' }).data?.filter((a) => a.kind === 'photo') ?? [];
  const [photo, setPhoto] = useState('');
  const up = useUpload('photo');
  const go = (a: string, args: Json = {}) => act(a, { post_id: post.id, ...args });
  const doing = (a: string) => isPending && variables?.args?.action === a;
  const toggle = (o: typeof open) => () => { setOpen(open === o ? '' : o); setText(''); };
  const paid = PAID[content._media];
  return (
    <section>
      <div className="row"><Button label="Aprovar" variant="primary" size="lg" isLoading={doing('approve_post')} isDisabled={busy} onClick={() => go('approve_post')} />
        <Button label="Pedir ajustes" size="lg" isDisabled={busy} aria-expanded={open === 'revise'} onClick={toggle('revise')} /></div>
      <Text type="supporting" color="secondary">Depois de aprovar, você escolhe quando publicar.</Text>
      <div className="row">
        <Button size="sm" variant="ghost" label="Outra legenda" isDisabled={busy} aria-expanded={open === 'captions'} onClick={toggle('captions')} />
        <Button size="sm" variant="ghost" label="Trocar layout" isDisabled={busy} isLoading={doing('layout')} tooltip={paid ? `O novo layout usa foto grátis e tira a capa do ${paid}.` : undefined} onClick={() => go('layout')} />
        <Button size="sm" variant="ghost" label="Outra foto" isDisabled={busy} isLoading={doing('photo')} onClick={() => go('photo')} />
        <Button size="sm" variant="ghost" label="Usar foto minha" isDisabled={busy} aria-expanded={open === 'photo'} onClick={toggle('photo')} />
        <Button size="sm" variant="ghost" label="Descartar" isDisabled={busy} onClick={() => setDiscard(true)} />
      </div>
      {(open === 'revise' || open === 'captions') && (
        <form className="stack" onSubmit={(e) => { e.preventDefault(); go(open, { text }); setOpen(''); }}>
          <TextArea label={open === 'revise' ? 'O que mudar' : 'Como quer a legenda'} hasAutoFocus width="100%" rows={4} value={text} onChange={setText} isOptional={open === 'captions'}
            description={open === 'revise' ? `Texto, slides, dados ou foto. Para mexer só no LinkedIn, comece com "no LinkedIn".${paid ? ` Pedir outra foto gasta créditos do ${paid}.` : ''}` : 'Ex.: mais curta, abrir com o dado de custo.'} />
          <div><Button type="submit" variant="primary" label={open === 'revise' ? 'Criar nova versão' : 'Escrever legenda'} isDisabled={open === 'revise' && !text.trim()} /></div>
        </form>
      )}
      {open === 'photo' && (
        <div className="stack">
          <FileInput label="Enviar foto" description="JPG, PNG ou WebP, na vertical, com ao menos 1080 px de largura." accept=".jpg,.jpeg,.png,.webp" value={null} isLoading={up.isPending} width="100%" placeholder="Escolher arquivo"
            onChange={(f) => { if (f) up.mutate([f].flat(), { onSuccess: setPhoto }); }} />
          <Fail error={up.error} />
          {photos.length > 0 && <div className="row">{photos.map((a) => <button key={a.id} type="button" className="thumb" aria-pressed={photo === a.id} aria-label={a.name} onClick={() => setPhoto(a.id)}><img src={fileUrl('brand', a.path)} alt="" /></button>)}</div>}
          <div><Button label="Usar na capa" variant="primary" isDisabled={!photo} onClick={() => { go('own_photo', { asset_id: photo }); setOpen(''); }} /></div>
        </div>
      )}
      <Fail error={error} />
      <AlertDialog isOpen={discard} onOpenChange={setDiscard} title="Descartar este post?" description="Ele vai para Descartados e não pode mais ser aprovado nem publicado." cancelLabel="Cancelar" actionLabel="Descartar" onAction={() => { go('discard_post'); setDiscard(false); }} />
    </section>
  );
}

function Publish({ post, busy }: { post: Post; busy: boolean }) {
  const { company } = useCompany();
  const { act, isPending, error } = useAct();
  const [mode, setMode] = useState('slot');
  const [when, setWhen] = useState<ISODateTimeString | undefined>();
  const [confirm, setConfirm] = useState(false);
  const zone = company.posting.timezone ?? 'America/Sao_Paulo';
  const slots = slotsOf(company.posting).map((s) => `${DAYS.find((d) => d[0] === s.day)?.[1].toLowerCase()} às ${s.time}`).join(', ');
  const nets = (company.posting.networks ?? ['instagram']).flatMap((n: string) => (n === 'linkedin' ? 'LinkedIn' : company.posting.stories === false ? 'Instagram' : ['Instagram', 'stories'])).join(', ').replace(/, ([^,]*)$/, ' e $1');
  const go = () => act('publish', { post_id: post.id, mode, ...(mode === 'at' ? { when: zoned(when!, zone) } : {}) });
  return (
    <section>
      <Heading level={2}>Publicar</Heading>
      <Text color="secondary">Pelo Buffer: {nets}.</Text>
      <RadioList label="Quando" value={mode} onChange={(v: string) => setMode(v)}>
        <RadioListItem value="slot" label="No próximo horário livre" description={`Seus horários: ${slots}.`} />
        <RadioListItem value="at" label="Em uma data" />
        <RadioListItem value="now" label="Agora" />
      </RadioList>
      {mode === 'at' && <DateTimeInput label="Data e hora" description={`Horário de ${zone.split('/')[1].replace('_', ' ')}.`} value={when} onChange={setWhen} hourFormat="24h" weekStartsOn="mon" />}
      <Fail error={error} />
      <div className="row">
        <Button label={mode === 'now' ? 'Publicar agora' : 'Agendar'} variant="primary" size="lg" isLoading={isPending} isDisabled={busy || (mode === 'at' && !when)} onClick={() => (mode === 'now' ? setConfirm(true) : go())} />
        <Button label="Voltar para revisão" variant="ghost" isDisabled={busy} onClick={() => act('reopen', { post_id: post.id })} />
      </div>
      <AlertDialog isOpen={confirm} onOpenChange={setConfirm} title="Publicar agora?" description={`O post sai em instantes: ${nets}.`} cancelLabel="Cancelar" actionLabel="Publicar" actionVariant="primary" onAction={() => { setConfirm(false); go(); }} />
    </section>
  );
}

const SENT: Record<string, readonly [string, 'success' | 'warning' | 'error' | 'accent' | 'neutral']> = { sent: ['Publicado', 'success'], error: ['Falhou', 'error'], scheduled: ['Agendado', 'accent'], sending: ['Enviando', 'accent'] };
function Sent({ post, busy }: { post: Post; busy: boolean }) {
  const { company } = useCompany();
  const m = parse(post.metricool);
  const { act, isPending, variables, error } = useAct();
  const doing = (a: string) => isPending && variables?.args?.action === a;
  return (
    <section>
      <Heading level={2}>Publicação</Heading>
      <Text color="secondary">{m.now ? 'Enviado para sair na hora' : `Agendado para ${date(m.when, true, company.posting.timezone)}`}</Text>
      <ul className="lines">
        {(m.posts ?? []).map((x: Json) => (
          <li key={x.label} className="stack" style={{ gap: 4 }}>
            <div className="row-between"><Text>{x.label}</Text><div className="row">{x.link && /^https:/.test(x.link) && <Link href={x.link} isExternalLink>Abrir</Link>}<Status of={x.error ? SENT.error : SENT[x.status] ?? ['No Buffer', 'accent']} /></div></div>
            {x.error && <Text type="supporting" color="secondary">{x.error}</Text>}
          </li>
        ))}
      </ul>
      {post.status === 'failed' && <Banner status="warning" title="Parte do post não saiu." description="Reenviar manda só o que falhou. Antes, confira no Buffer se o item já não está lá." />}
      <Fail error={error} />
      <div className="row">
        {post.status === 'failed' && <Button label="Reenviar o que falhou" variant="primary" isDisabled={busy} isLoading={doing('retry')} onClick={() => act('retry', { post_id: post.id })} />}
        <Button label="Conferir agora" isDisabled={busy} isLoading={doing('verify')} onClick={() => act('verify', { post_id: post.id })} />
      </div>
    </section>
  );
}

export function PostPage() {
  const { id } = useParams({ strict: false }) as { id: string };
  const { company } = useCompany();
  const posts = usePosts();
  const topics = useRows<Topic>('topics', { order: 'id', limit: 500 });
  const costs = useRows<{ ref: string; kind: string; usd: number }>('costs', { eq: { kind: 'post' }, limit: 1000 });
  const jobs = useJobs();
  const navigate = useNavigate();
  const post = posts.data?.find((p) => p.id === Number(id));
  const versions = (posts.data ?? []).filter((p) => p.topic_id === post?.topic_id).sort((a, b) => b.id - a.id);
  const refs = versions.map((v) => `post:${v.id}`);
  const job: Job | undefined = jobs.find((j) => j.ref && refs.includes(j.ref) && !(j.status === 'queued' && !isActive(j)));
  // a tarefa criou uma versão nova: vai para ela
  const next = job?.status === 'done' && job.ref === `post:${id}` && job.result?.post_id && job.result.post_id !== Number(id) ? String(job.result.post_id) : null;
  const known = !!next && versions.some((v) => String(v.id) === next);
  useEffect(() => { if (next && known && versions[0]?.id === Number(next) && post && ['changes', 'superseded'].includes(post.status) && Date.now() - new Date(job!.finished_at!).getTime() < 15_000) navigate({ to: '/posts/$id', params: { id: next }, replace: true }); }, [next, known]); // eslint-disable-line react-hooks/exhaustive-deps
  if (posts.isPending) return <Loading />;
  if (!post) return <Page title="Post não encontrado"><Button label="Ver todos os posts" href="/posts" /></Page>;
  const content = parse(post.content);
  const topic = parse(topics.data?.find((t) => t.id === post.topic_id)?.payload);
  const busy = !!job && isActive(job);
  const old = versions[0].id !== post.id;
  const note = post.status === 'review' && content._layout_note;
  const cost = (costs.data ?? []).filter((c) => versions.some((v) => String(v.id) === c.ref)).reduce((s, c) => s + c.usd, 0);
  const nets: string[] = company.posting.networks ?? ['instagram'];
  return (
    <Page title={content.slides?.[0]?.title?.replace(/\n/g, ' ') ?? 'Post'} intro={<Status of={postStatus(post)} />}>
      <div className="review">
        <Preview content={content} />
        <div className="decide">
          {(busy || job?.status === 'failed' || (job && isHalted(job)) || old || note) && (
            <section>
              {busy && <Working job={job!} />}
              {job && isHalted(job) && <Halted job={job} />}
              {!busy && job?.status === 'failed' && <Banner status="error" title={job.error} />}
              {old && <Banner status="info" title="Esta é uma versão anterior." endContent={<Button size="sm" label="Ver a atual" href={`/posts/${versions[0].id}`} />} />}
              {note && <Banner status="info" title={note} />}
            </section>
          )}
          {!old && post.status === 'review' && <Review post={post} content={content} busy={busy} />}
          {!old && post.status === 'approved' && <Publish post={post} busy={busy} />}
          {['published', 'failed'].includes(post.status) && <Sent post={post} busy={busy} />}
          {nets.includes('instagram') && <section><Heading level={2}>Legenda do Instagram</Heading><Text as="p" display="block" className="pre">{content.caption_instagram}</Text></section>}
          {nets.includes('linkedin') && <section><Heading level={2}>Legenda do LinkedIn</Heading><Text as="p" display="block" className="pre">{content.caption_linkedin}</Text></section>}
          {!!topic.sources?.length && <section><Heading level={2}>Fontes</Heading><Text type="supporting" color="secondary">Para você conferir. Não aparecem no post.</Text><ul className="lines">{topic.sources.map((s: Json) => <li key={s.url}>{/^https?:/.test(s.url) ? <Link href={s.url} isExternalLink>{s.name}</Link> : <Text>{s.name}</Text>}</li>)}</ul></section>}
          <section>
            <Text type="supporting" color="secondary">Versão {post.version}, {date(post.created_at)}{cost > 0 ? `. Custo estimado das versões: ${usd(cost)}` : ''}</Text>
            {versions.length > 1 && <div className="row">{versions.map((v) => <Link key={v.id} href={`/posts/${v.id}`} type="supporting" hasUnderline={v.id === post.id}>Versão {v.version}</Link>)}</div>}
            {post.feedback && <Text type="supporting" color="secondary">Ajuste pedido: {post.feedback}</Text>}
          </section>
        </div>
      </div>
    </Page>
  );
}
