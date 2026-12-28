# OSLO. Social

Peça um post e receba o carrossel pronto para aprovar. O OSLO. Social pesquisa o tema, escreve, desenha na identidade da sua marca e publica no Instagram e no LinkedIn depois do seu ok.

Ele roda no seu computador. É gratuito, com código aberto e licença MIT.

![Um post esperando aprovação](docs/post.png)

*In English: a free, open source tool that researches, writes, designs and publishes Instagram and LinkedIn posts after you approve them. It runs on your own computer with Docker. The interface and this guide are in Portuguese.*

## O que você vai precisar

**Um computador** com Windows 10 ou 11, macOS ou Linux, de preferência com 8 GB de memória.

**Três contas**, para criar e publicar:

| Conta | Para que serve | Custo |
|---|---|---|
| [OpenAI](https://platform.openai.com) | Pesquisa, textos e ilustrações | Paga por uso, direto a ela |
| [Buffer](https://buffer.com) | Publica e agenda nas redes | Tem plano grátis |
| [Supabase](https://supabase.com) | Mostra as imagens ao Buffer durante a publicação | Tem plano grátis |

**Quatro opcionais**, que você pode ligar depois: Anthropic (revisa cada post e faz o slide animado), Pexels (fotos grátis), Apify (assuntos em alta) e Runway (fotos e capa em vídeo).

## Instalação

### 1. Instale o Docker Desktop

O Docker traz tudo de que o OSLO. Social precisa, sem mexer no resto do computador.

1. Baixe em [docker.com/products/docker-desktop](https://www.docker.com/products/docker-desktop/) e instale.
2. Abra o Docker Desktop e espere ele avisar que está rodando.

O Docker Desktop é gratuito para uso pessoal e para empresas pequenas. Confira [as regras dele](https://www.docker.com/pricing/) se a sua empresa for maior. No Linux, o Docker Engine com o plugin Compose também serve.

### 2. Baixe o OSLO. Social

[Baixe o ZIP](https://github.com/OSLOAISTUDIO/oslo-social/archive/refs/heads/main.zip) e extraia numa pasta que você não vá apagar, como Documentos.

Se você usa Git:

```bash
git clone https://github.com/OSLOAISTUDIO/oslo-social.git
```

### 3. Ligue

Abra o terminal dentro da pasta que você extraiu:

- **Windows:** abra a pasta, clique na barra de endereço, digite `powershell` e aperte Enter.
- **Mac:** abra o app Terminal, digite `cd ` (com um espaço no fim), arraste a pasta para a janela e aperte Enter.

Cole este comando:

```bash
docker compose up -d --build
```

A primeira vez baixa os componentes e pode levar vários minutos. As próximas são rápidas.

### 4. Abra no navegador

Entre em **[http://localhost:5195](http://localhost:5195)**. Digite o nome da empresa e siga as oito etapas da tela. A segunda pede as chaves, e a próxima parte mostra onde pegar cada uma.

## Onde pegar as chaves

Uma chave é um código que deixa o OSLO. Social usar a sua conta. Cole cada uma só na tela **Chaves** do programa. Não mande por e-mail nem por mensagem.

### OpenAI

1. Entre em [platform.openai.com](https://platform.openai.com) e coloque crédito em **Billing**. A assinatura do ChatGPT não vale aqui: são contas separadas.
2. Abra [API keys](https://platform.openai.com/api-keys), clique em **Create new secret key** e copie.

Defina também um limite de gasto mensal na página de cobrança da OpenAI.

### Buffer

1. Crie a conta em [buffer.com](https://buffer.com) e conecte o Instagram (perfil profissional) e o LinkedIn.
2. Abra [as configurações de API](https://publish.buffer.com/settings/api), crie uma chave e copie.

### Supabase

O Buffer busca as imagens pela internet e não enxerga o seu computador. Por isso, na hora de publicar, o OSLO. Social coloca as peças daquele post num endereço público da sua conta do Supabase. Quando confirma que o post saiu, ele apaga essas cópias.

1. Crie a conta em [supabase.com](https://supabase.com) e um projeto **só para isto**. A chave do próximo passo dá acesso ao projeto inteiro.
2. Em **Project Settings → API Keys**, copie a **secret key**, que começa com `sb_secret_`.
3. Em **Project Settings → Data API**, copie o **Project URL**, no formato `https://abc.supabase.co`.
4. No OSLO. Social, cole os dois. Ele cria a pasta das imagens sozinho.

## Como usar

1. **Peça.** Em *Criar*, escreva um tema, cole um link ou deixe a pesquisa propor assuntos.
2. **Escolha o tema.** Cada proposta vem com as fontes para você conferir.
3. **Revise.** Peça ajustes em texto, troque o layout, a foto ou a legenda. As versões anteriores ficam guardadas.
4. **Aprove e publique** na hora, no próximo horário livre ou na data que você escolher.

Depois que o post chega ao Buffer, o agendamento fica com ele, e você pode desligar o computador. A pesquisa e a criação só andam com o computador ligado.

## Usar pelo Claude Code

Com o OSLO. Social ligado, envie estes comandos no Claude Code, um de cada vez:

```
/plugin marketplace add OSLOAISTUDIO/oslo-social
/plugin install oslo-social@oslo-social
```

Reinicie o Claude Code e peça: *"faça um post sobre..."* ou *"o que falta aprovar?"*. O Claude não vê as suas chaves nem muda a marca. Ele também não alcança o programa pelo navegador ou pelo celular, só neste computador.

## Segurança

- **Não tem login porque só o seu computador abre.** O programa atende em `127.0.0.1` e recusa pedidos vindos de outros sites. Quem usa a sua sessão neste computador consegue abrir. Não publique a porta 5195 na internet nem na rede.
- **As chaves ficam cifradas no banco local.** O arquivo que as abre fica em outro lugar, no mesmo computador. Quem tiver acesso total à máquina consegue chegar às duas partes, então mantenha a senha e a criptografia de disco ligadas.
- **O que sai do computador:** o que os serviços que você conectou precisam para trabalhar. Os pedidos, a marca e os documentos usados num post vão para a OpenAI (e para a Anthropic, se você ligar). As peças publicadas passam pelo Supabase e pelo Buffer.
- **A OSLO. não recebe nada.** Este código não envia dados para nós.

**Instalou num servidor da empresa?** Mantenha a porta fechada e abra a partir do seu computador por um túnel, trocando `usuario@servidor`:

```bash
ssh -L 5195:localhost:5195 usuario@servidor
```

Com o túnel aberto, entre em `http://localhost:5195` normalmente.

## Dia a dia

Todos os comandos rodam no terminal, dentro da pasta do OSLO. Social.

**Desligar**, sem perder nada:

```bash
docker compose down
```

**Ligar de novo:**

```bash
docker compose up -d
```

**Atualizar:** baixe a versão nova por cima da pasta (ou `git pull`) e rode:

```bash
docker compose up -d --build
```

**Fazer uma cópia de segurança.** São duas partes, o banco e os arquivos:

```bash
docker compose exec banco pg_dump -U postgres -Fc -f /tmp/banco.dump postgres
```

```bash
docker compose cp banco:/tmp/banco.dump ./banco.dump
```

```bash
docker compose cp app:/data ./copia-arquivos
```

A pasta `copia-arquivos` inclui o `cofre.key`, que abre as chaves guardadas no banco. Guarde as duas partes em lugares diferentes.

**Restaurar** numa instalação nova. Ligue como no passo 3, espere a página abrir e pare o app:

```bash
docker compose stop app
```

Traga o banco:

```bash
docker compose cp ./banco.dump banco:/tmp/banco.dump
```

```bash
docker compose exec banco pg_restore -U postgres -d postgres --clean --if-exists /tmp/banco.dump
```

Depois os arquivos, e ligue de novo:

```bash
docker compose run --rm --no-deps -u root -v ./copia-arquivos:/copia app sh -c "cp -a /copia/. /data/ && chown -R social /data"
```

```bash
docker compose up -d
```

**Apagar tudo.** Remove a marca, as chaves e os posts deste computador, sem volta:

```bash
docker compose down --volumes
```

## Se algo não funcionar

| O que aparece | O que fazer |
|---|---|
| `Cannot connect to the Docker daemon` | Abra o Docker Desktop e espere ele terminar de ligar. |
| `port is already allocated` | Outro programa usa a porta 5195. Feche-o e ligue de novo. |
| A página não abre | Espere um minuto e atualize. Se continuar, veja os registros com o comando abaixo. |
| "A OpenAI recusou a chave" | Confira se copiou a chave inteira e se há crédito em Billing. |
| "Não há Instagram nem LinkedIn ativo nesse Buffer" | Conecte as redes dentro do Buffer e clique em *Testar a atual*. |
| O Supabase parou de responder | O plano grátis pausa projetos sem uso. Reative no painel do Supabase. |

Para ver os registros:

```bash
docker compose logs app --tail 100
```

Não resolveu? [Abra uma issue](https://github.com/OSLOAISTUDIO/oslo-social/issues) com o que apareceu na tela. Antes de colar os registros, apague dados da empresa.

## Para quem programa

| Pasta | O que tem |
|---|---|
| `web/` | A tela, em React e Vite |
| `engine/app/` | O servidor local, a preparação do banco e a porta do Claude (MCP) |
| `engine/worker/` | A fila, a agenda, as chaves e os arquivos |
| `engine/agent/` | Pesquisa, texto, desenho das peças e publicação |
| `engine/db/` | O banco. Mudanças entram num arquivo novo, numerado |
| `plugin/` | O plugin do Claude Code |

Para rodar sem Docker, com serviços simulados e sem gastar créditos, você precisa de Python 3.12, Node 24 e Postgres 17 ou mais novo (`initdb` e `pg_ctl` no PATH):

```bash
cd web && npm ci && npm run build
```

```bash
cd engine && python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/playwright install chromium
```

```bash
cd engine && .venv/bin/python -m tests.dev_server
```

Cada arquivo `engine/tests/test_*.py` roda sozinho, como `python -m tests.test_db`. O `test_site` usa o `dev_server` recém-aberto.

## Licença

[MIT](LICENSE). Você pode usar, mudar e distribuir, inclusive em trabalho comercial, mantendo o aviso de licença.

Feito pela [OSLO.](https://oslostudio.com.br), em Curitiba.
