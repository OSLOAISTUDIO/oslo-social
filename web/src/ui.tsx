import { Banner } from '@astryxdesign/core/Banner';
import { Button } from '@astryxdesign/core/Button';
import { Heading } from '@astryxdesign/core/Heading';
import { Spinner } from '@astryxdesign/core/Spinner';
import { StatusDot } from '@astryxdesign/core/StatusDot';
import { Text } from '@astryxdesign/core/Text';
import { useEffect, type ReactNode } from 'react';
import { date } from './format';
import { message, STOPPABLE, useAct, type Job } from './lib';

export function Page({ title, intro, actions, children }: { title: string; intro?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  useEffect(() => { document.title = `${title} · OSLO. Social`; }, [title]);
  return (
    <div className="page">
      <header className="page-head">
        <div>
          <Heading level={1}>{title}</Heading>
          {intro && <Text as="p" display="block" color="secondary">{intro}</Text>}
        </div>
        {actions}
      </header>
      {children}
    </div>
  );
}

/** Bloco separado por uma linha fina: título à esquerda, conteúdo à direita. */
export const Block = ({ title, hint, children }: { title: string; hint?: ReactNode; children: ReactNode }) => (
  <section className="block">
    <div className="block-head">
      <Heading level={2}>{title}</Heading>
      {hint && <Text as="p" display="block" type="supporting" color="secondary">{hint}</Text>}
    </div>
    <div className="block-body">{children}</div>
  </section>
);

export const Fail = ({ error }: { error: unknown }) => (error ? <div role="alert"><Banner status="error" title={message(error)} /></div> : null);
export const Loading = () => <div className="loading"><Spinner aria-label="Carregando" /></div>;

const NAMES: Record<string, string> = {
  research: 'Pesquisando temas', create: 'Criando o post', replace: 'Buscando outro tema', direct: 'Buscando no novo rumo', revise: 'Ajustando o post',
  captions: 'Escrevendo outra legenda', layout: 'Trocando o layout', photo: 'Trocando a foto', own_photo: 'Colocando sua foto', publish: 'Enviando ao Buffer',
  verify: 'Conferindo no Buffer', retry: 'Reenviando', suggest_brand: 'Montando a sugestão', preview_brand: 'Montando a prévia', metrics: 'Lendo resultados', submit: 'Montando o post', writing_guide: 'Preparando o guia de escrita',
};
export const jobName = (j: Job) => NAMES[j.kind] ?? 'Trabalhando';

export function Working({ job }: { job: Job }) {
  const { act, isPending, error } = useAct();
  return (
    <div className="stack">
      <div className="row-between">
        <div className="working" role="status">
          <Spinner size="sm" aria-label="" />
          <Text>{job.status === 'queued' ? `${jobName(job)}: na fila` : job.progress ?? jobName(job)}</Text>
        </div>
        {STOPPABLE.includes(job.kind) && <Button size="sm" label="Parar" isLoading={isPending || job.cancel} onClick={() => act('stop', { job_id: job.id })} />}
      </div>
      <Fail error={error} />
    </div>
  );
}

/** Tarefa que a pessoa parou: guardar por 30 minutos, continuar ou apagar. */
export function Halted({ job }: { job: Job }) {
  const { act, isPending, variables, error } = useAct();
  const kept = !!job.result?.kept;
  const button = (a: string, label: string, variant?: 'primary' | 'ghost') => (
    <Button label={label} variant={variant} isLoading={isPending && variables?.args?.action === a} isDisabled={isPending} onClick={() => act(a, { job_id: job.id })} />
  );
  return (
    <div className="stack" role="status">
      <div className="stack" style={{ gap: 4 }}>
        <Text>{kept ? `Rascunho guardado até ${date(job.expires_at!, true).split(' ').pop()}` : 'Você parou a criação. O que fazer com o rascunho?'}</Text>
        <Text type="supporting" color="secondary">{kept ? 'Depois desse horário ele é apagado.' : 'Sem resposta, ele é apagado em 30 minutos.'}</Text>
      </div>
      <div className="row">
        {kept ? button('resume', 'Continuar', 'primary') : button('keep_draft', 'Manter por 30 minutos', 'primary')}
        {!kept && button('resume', 'Continuar agora')}
        {button('discard_draft', 'Excluir de vez', 'ghost')}
      </div>
      <Fail error={error} />
    </div>
  );
}

export const Status = ({ of: [label, variant] }: { of: readonly [string, 'success' | 'warning' | 'error' | 'accent' | 'neutral'] }) => (
  <span className="status"><StatusDot variant={variant} label="" aria-hidden /><Text type="supporting">{label}</Text></span>
);
