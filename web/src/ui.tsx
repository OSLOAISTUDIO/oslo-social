import { Banner } from '@astryxdesign/core/Banner';
import { Heading } from '@astryxdesign/core/Heading';
import { Spinner } from '@astryxdesign/core/Spinner';
import { StatusDot } from '@astryxdesign/core/StatusDot';
import { Text } from '@astryxdesign/core/Text';
import { useEffect, type ReactNode } from 'react';
import { message, type Job } from './lib';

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
  verify: 'Conferindo no Buffer', retry: 'Reenviando', suggest_brand: 'Montando a sugestão', preview_brand: 'Montando a prévia', metrics: 'Lendo resultados',
};
export const jobName = (j: Job) => NAMES[j.kind] ?? 'Trabalhando';

export const Working = ({ job }: { job: Job }) => (
  <div className="working" role="status">
    <Spinner size="sm" aria-label="" />
    <Text>{job.status === 'queued' ? `${jobName(job)}: na fila` : job.progress ?? jobName(job)}</Text>
  </div>
);

export const Status = ({ of: [label, variant] }: { of: readonly [string, 'success' | 'warning' | 'error' | 'accent' | 'neutral'] }) => (
  <span className="status"><StatusDot variant={variant} label="" aria-hidden /><Text type="supporting">{label}</Text></span>
);
