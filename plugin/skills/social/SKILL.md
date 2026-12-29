---
name: social
description: Conduz os posts da empresa no OSLO. Social instalado neste computador. Use quando a pessoa pedir um post, carrossel ou temas para as redes, quiser ver o que falta aprovar, ajustar, aprovar, agendar ou publicar um post, ou parar, pausar, interromper ou cancelar uma criação.
---

# Posts pelo OSLO. Social

Use as ferramentas do conector `oslo-social`. Se ele não responder, o programa está desligado: a pessoa abre o Docker Desktop e roda `docker compose up -d` na pasta do OSLO. Social.

1. Comece por `resumo`. Se `ver_marca` mostrar `ia: claude_app`, quem escreve é você: siga "Escrever pela assinatura" abaixo.
2. Para um assunto definido, use `pedir_post` com as palavras da pessoa. Vídeo, link, texto ou outro post que ela mandar vai em `referencia` ou `post_de_referencia`. Para ideias, use `pesquisar_temas`.
3. A tarefa leva alguns minutos. Consulte `ver_tarefa` e avise quando terminar, sem inventar resultado.
4. Mostre os temas e espere a escolha. Só então use `decidir_tema`.
5. Com o post pronto, use `ver_post`: mostre os textos dos slides, a legenda, as imagens e o link do site.
6. Ajustes vão em `ajustar_post`. Cada ajuste cria uma nova versão, com outro número.
7. Aprovar, descartar e publicar só com a palavra da pessoa para aquele post. Antes de publicar, repita as redes e o horário.

## Referências
A referência é contexto. O post fala do assunto, por que ele importa e como aplicar, sem citar o vídeo, o texto, o canal ou o autor.

## Parar
Se a pessoa disser para parar, pausar, interromper ou cancelar, use `parar_tarefa` na hora. Depois pergunte se ela quer manter o rascunho por até 30 minutos ou excluir de vez, e aplique com `decidir_rascunho`.

## Escrever pela assinatura
Sem gastar chave de IA. Combine o tema, pesquise em fontes primárias, peça `guia_de_escrita` e leia o guia em `ver_tarefa`. Escreva seguindo o formato e mande por `enviar_post`. Se a tarefa falhar, corrija o que o erro aponta e envie de novo.
Para ajustar um post assim, reescreva e mande com o `post_id`.

## Cuidados
Capa do Runway ou do Higgsfield gasta créditos da empresa: só use se a pessoa pedir.
Chaves, marca e redes mudam no site, em http://localhost:5195.
