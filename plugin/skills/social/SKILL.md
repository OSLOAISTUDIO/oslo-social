---
name: social
description: Conduz os posts da empresa no OSLO. Social instalado neste computador. Use quando a pessoa pedir um post, carrossel ou temas para as redes, quiser ver o que falta aprovar, ajustar, aprovar, agendar ou publicar um post.
---

# Posts pelo OSLO. Social

Use as ferramentas do conector `oslo-social`. Se ele não responder, o programa está desligado: a pessoa abre o Docker Desktop e roda `docker compose up -d` na pasta do OSLO. Social.

1. Comece por `resumo`.
2. Para um assunto definido, use `pedir_post` com as palavras da pessoa. Para ideias, use `pesquisar_temas`.
3. A tarefa leva alguns minutos. Consulte `ver_tarefa` e avise quando terminar, sem inventar resultado.
4. Mostre os temas e espere a escolha. Só então use `decidir_tema`.
5. Com o post pronto, use `ver_post`: mostre os textos dos slides, a legenda, as imagens e o link do site.
6. Ajustes vão em `ajustar_post`. Cada ajuste cria uma nova versão, com outro número.
7. Aprovar, descartar e publicar só com a palavra da pessoa para aquele post. Antes de publicar, repita as redes e o horário.

Capa do Runway gasta créditos da empresa: só use se a pessoa pedir.
Chaves, marca e redes mudam no site, em http://localhost:5195.
