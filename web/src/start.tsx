import { Button } from '@astryxdesign/core/Button';
import { Heading } from '@astryxdesign/core/Heading';
import { Text } from '@astryxdesign/core/Text';
import { TextInput } from '@astryxdesign/core/TextInput';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState, type ReactNode } from 'react';
import { rpc } from './lib';
import { Fail } from './ui';

/** Mural de posts ao lado do formulário. Só ilustra: fica fora da leitura de tela. */
const Wall = () => (
  <div className="wall" aria-hidden="true">
    <div>
      <div className="art art-sky">
        <svg viewBox="0 0 100 70" fill="none" stroke="currentColor" strokeWidth=".6"><path d="M65 1h34v42H65z" /><path d="M36 8h38v47H36z" fill="#C6D8E7" /><path d="M0 16h43v54H0z" fill="#275279" stroke="none" /></svg>
        <p>Carrossel, stories e LinkedIn.</p>
      </div>
      <div className="art art-ink"><p className="big">Do pedido ao post no ar.</p></div>
      <div className="art art-deep art-dot" />
    </div>
    <div>
      <div className="art art-paper art-o" />
      <div className="art art-white">
        <svg viewBox="0 0 100 66" fill="none" stroke="#275279" strokeWidth="9"><path d="M3 30l29 28L97 4" /></svg>
        <p>Nada sai sem a sua aprovação.</p>
      </div>
      <div className="art art-ink">
        <div className="chips"><i /><i /><i /></div>
        <p>Com as suas cores, fontes e logo.</p>
      </div>
    </div>
  </div>
);

function Frame({ title, intro, children }: { title: string; intro?: string; children: ReactNode }) {
  useEffect(() => { document.title = `${title} · OSLO. Social`; }, [title]);
  return (
    <div className="auth">
      <Wall />
      <div className="auth-side">
        <img className="logo" src="/oslo-logo-dark.svg" alt="OSLO." />
        <main>
          <div className="stack" style={{ gap: 8 }}>
            <Heading level={1}>{title}</Heading>
            {intro && <Text as="p" display="block" color="secondary">{intro}</Text>}
          </div>
          {children}
        </main>
      </div>
    </div>
  );
}

/** Primeira vez: falta só o nome da empresa. */
export function Start() {
  const [name, setName] = useState('');
  const client = useQueryClient();
  const go = useMutation({ mutationFn: () => rpc('create_company', { company_name: name }), onSuccess: () => client.invalidateQueries() });
  return (
    <Frame title="Qual é a sua empresa?" intro="A marca, as chaves e os posts ficam guardados neste computador.">
      <form className="stack" onSubmit={(e) => { e.preventDefault(); go.mutate(); }}>
        <TextInput label="Nome da empresa" autoComplete="organization" width="100%" size="lg" value={name} onChange={setName} />
        <Fail error={go.error} />
        <Button label="Começar" type="submit" variant="primary" size="lg" width="100%" isDisabled={!name.trim()} isLoading={go.isPending} />
      </form>
    </Frame>
  );
}
