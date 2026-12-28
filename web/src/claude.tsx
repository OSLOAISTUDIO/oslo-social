import { Button } from '@astryxdesign/core/Button';
import { Code } from '@astryxdesign/core/Code';
import { Text } from '@astryxdesign/core/Text';
import { useState } from 'react';
import { Block, Page } from './ui';

function Copy({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <div className="row-between"><Code>{text}</Code>
      <Button size="sm" label={done ? 'Copiado' : 'Copiar'} aria-label={`${done ? 'Copiado' : 'Copiar'}: ${text}`} onClick={() => navigator.clipboard.writeText(text).then(() => setDone(true))} /></div>
  );
}

export const Claude = () => (
  <Page title="Usar no Claude" intro="Peça posts, aprove e publique conversando com o Claude Code neste computador.">
    <Block title="Instalar" hint="Abra o Claude Code e envie um comando de cada vez.">
      <Copy text="/plugin marketplace add OSLOAISTUDIO/oslo-social" />
      <Copy text="/plugin install oslo-social@oslo-social" />
      <Text as="p" display="block" color="secondary">Depois, reinicie o Claude Code e peça: "o que falta aprovar nos posts?"</Text>
    </Block>
    <Block title="O que ele pode fazer">
      <ul className="lines">
        <li><Text>Ver posts, temas, marca e referências.</Text></li>
        <li><Text>Criar, ajustar, aprovar e publicar quando você pedir.</Text></li>
        <li><Text>Não vê suas chaves nem muda marca e redes.</Text></li>
      </ul>
    </Block>
    <Block title="Onde funciona" hint="O Claude no navegador e no celular não alcança este computador."><Text>No Claude Code, pelo terminal ou pelo aplicativo do Claude, neste mesmo computador.</Text></Block>
  </Page>
);
