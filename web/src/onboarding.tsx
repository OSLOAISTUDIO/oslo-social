import { Button } from '@astryxdesign/core/Button';
import { Heading } from '@astryxdesign/core/Heading';
import { Step, Stepper } from '@astryxdesign/core/Stepper';
import { Text } from '@astryxdesign/core/Text';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { BrandPreview, CompanyForm, ContentForm, Files, FormEnd, Keys, LookForm, PostingForm, SourcesForm, Suggest, VoiceForm } from './forms';
import { useCall, useCompany, useRows, useSave, writerOf, type Connection } from './lib';
import { Block, Fail, Status } from './ui';

function Summary({ go }: { go: (step: number) => void }) {
  const { company } = useCompany();
  const conns = useRows<Connection>('connections').data ?? [];
  const call = useCall();
  const ok = (p: string) => conns.some((c) => c.provider === p && c.status === 'ok');
  const b = company.brand;
  const items: [string, boolean, number, boolean?][] = [
    ['IA dos textos', writerOf(company) === 'claude_app' || ok(writerOf(company)), 1], ['Buffer conectado', ok('buffer'), 1], ['Supabase conectado', ok('supabase'), 1], ['Tom de voz', !!b.voice?.tone, 3],
    ['Tema principal e pilares', !!b.research?.subject && !!b.pillars?.length, 5], ['Redes e horários', !!company.posting.networks?.length, 6],
    ['Ilustrações (OpenAI)', ok('openai'), 1, true], ['Revisor (Anthropic)', ok('anthropic'), 1, true], ['Fotos grátis (Pexels)', ok('pexels'), 1, true],
  ];
  return (
    <>
      <ul className="lines">
        {items.map(([name, done, step, optional]) => (
          <li key={name} className="row-between">
            <Text>{name}{optional ? ' (opcional)' : ''}</Text>
            <div className="row"><Status of={done ? ['Pronto', 'success'] : [optional ? 'Desligado' : 'Falta', optional ? 'neutral' : 'error']} />
              {!done && <Button size="sm" variant="ghost" label="Resolver" aria-label={`Resolver: ${name}`} onClick={() => go(step)} />}</div>
          </li>
        ))}
      </ul>
      <Block title="Prévia"><BrandPreview /></Block>
      <Fail error={call.error} />
      <div className="setup-actions">
        <Button label="Voltar" variant="ghost" onClick={() => go(6)} />
        <Button label="Começar a usar" variant="primary" isLoading={call.isPending} isDisabled={items.some(([, done, , optional]) => !done && !optional)} onClick={() => call.mutate({ fn: 'finish_onboarding' })} />
      </div>
    </>
  );
}

export function Onboarding() {
  const { company } = useCompany();
  const { save, isPending, error } = useSave();
  const [step, setStep] = useState(Math.min(company.onboarding_step, 7));
  const title = useRef<HTMLHeadingElement>(null);
  const first = useRef(true);
  useEffect(() => {
    document.title = 'Configuração · OSLO. Social';
    if (first.current) { first.current = false; return; }
    scrollTo(0, 0);
    title.current?.focus({ preventScroll: true });
  }, [step]);
  const next = async () => {
    if (step + 1 > company.onboarding_step) await save({ onboarding_step: step + 1 });
    setStep(step + 1);
  };
  const back = step > 0 ? <Button label="Voltar" variant="ghost" onClick={() => setStep(step - 1)} /> : <span />;
  const nextRow = <><Fail error={error} /><div className="setup-actions">{back}<Button label="Continuar" variant="primary" isLoading={isPending} onClick={() => next().catch(() => {})} /></div></>;
  // sugestão aplicada: os formulários começam de novo com os valores dela
  const fresh = String(company.brand.suggestion ?? '');
  const end = (label = 'Continuar', onSaved: () => void = () => { next().catch(() => {}); }) => ({ label, onSaved, back });
  const steps: [string, string, ReactNode][] = [
    ['Empresa', 'O básico sobre quem vai aparecer nos posts.', <FormEnd value={end()}><CompanyForm /></FormEnd>],
    ['Chaves', 'A chave é um código que deixa a ferramenta usar a sua conta em cada serviço, e o uso é cobrado nessa conta. Escolha a IA dos textos e conecte também o Buffer e o Supabase. As outras podem ficar para depois.', <><Keys />{nextRow}</>],
    ['Marca', 'Como os posts devem parecer.', <>
      <Suggest />
      <Block title="Logo e fontes">{['logo_dark', 'logo_light', 'font_regular'].map((k) => <Files key={k} kind={k} />)}</Block>
      <Block title="Cores, fotos e modelos"><FormEnd value={end()}><LookForm key={fresh} /></FormEnd></Block></>],
    ['Voz', 'Como a marca fala e com quem.', <FormEnd value={end()}><VoiceForm key={fresh} /></FormEnd>],
    ['Referências', 'O material que serve de base para os posts. Você pode adicionar mais a qualquer momento.', <>
      <Block title="Arquivos">{['photo', 'document', 'style'].map((k) => <Files key={k} kind={k} />)}</Block>
      <Block title="Fontes da pesquisa"><FormEnd value={end()}><SourcesForm /></FormEnd></Block></>],
    ['Conteúdo', 'Sobre o que a empresa publica.', <FormEnd value={end()}><ContentForm key={fresh} /></FormEnd>],
    ['Redes', 'Onde e quando publicar.', <FormEnd value={end()}><PostingForm /></FormEnd>],
    ['Resumo', 'Confira e comece.', <Summary go={setStep} />],
  ];
  return (
    <div className="setup">
      <header className="setup-top"><img className="logo" src="/oslo-logo-dark.svg" alt="OSLO." /></header>
      <div className="setup-body">
        <SetupSteps names={steps.map((s) => s[0])} step={step} reached={company.onboarding_step} onStep={setStep} />
        <main className="setup-form">
          <header><Heading level={1} ref={title} tabIndex={-1} style={{ outline: 'none' }}>{steps[step][0]}</Heading><Text color="secondary">{steps[step][1]}</Text></header>
          {steps[step][2]}
        </main>
      </div>
    </div>
  );
}

function SetupSteps({ names, step, reached, onStep }: { names: string[]; step: number; reached: number; onStep: (n: number) => void }) {
  const [wide, setWide] = useState(() => matchMedia('(min-width: 901px)').matches);
  useEffect(() => { const m = matchMedia('(min-width: 901px)'); const f = () => setWide(m.matches); m.addEventListener('change', f); return () => m.removeEventListener('change', f); }, []);
  return (
    <Stepper label="Etapas da configuração" orientation={wide ? 'vertical' : 'horizontal'} density="compact" activeStep={step} onStepClick={onStep}>
      {names.map((n, i) => <Step key={n} step={i} label={n} isDisabled={i > reached} />)}
    </Stepper>
  );
}
