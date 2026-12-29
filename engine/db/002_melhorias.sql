-- Versão 1.1: escolha da IA, Higgsfield, modelos de post, pedido por referência, parar a criação e escrita pelo Claude.
alter table public.companies add column ai jsonb not null default '{}';  -- {"text": provedor dos textos}; vazio = openai

alter table public.connections drop constraint connections_provider_check;
alter table public.connections add constraint connections_provider_check check (provider in
  ('openai', 'deepseek', 'gemini', 'custom', 'anthropic', 'buffer', 'supabase', 'apify', 'pexels', 'runway', 'higgsfield'));

alter table public.jobs drop constraint jobs_status_check;
alter table public.jobs add constraint jobs_status_check check (status in ('queued', 'running', 'done', 'failed', 'canceled'));
alter table public.jobs add column cancel boolean not null default false,  -- a pessoa pediu para parar
  add column draft jsonb,               -- o que já foi escrito: a tarefa retoma daqui
  add column expires_at timestamptz;    -- tarefa parada some nesta hora, com o que ela criou

-- Tira do banco a tarefa parada e o que ela estava criando. Trocar ou redirecionar um tema devolve o tema original.
create function private.drop_draft(job bigint) returns void language plpgsql as $$
declare j public.jobs;
begin
  delete from public.jobs where id = job and status = 'canceled' returning * into j;
  if j.kind in ('create', 'submit') and j.payload ? 'topic_id' then
    delete from public.topics t where t.id = (j.payload->>'topic_id')::bigint and t.company_id = j.company_id
      and not exists (select 1 from public.posts p where p.topic_id = t.id);
  elsif j.kind in ('replace', 'direct') then
    update public.topics set status = 'proposed' where id = (j.payload->>'topic_id')::bigint and company_id = j.company_id;
  end if;
end $$;

-- Campos ausentes ficam como estão.
create or replace function public.save_company(company uuid, patch jsonb) returns void language plpgsql as $$
begin
  perform private.site_only();
  if length(patch::text) > 200000 then raise exception 'Texto longo demais. Use a área de documentos.'; end if;
  if jsonb_array_length(coalesce(patch->'brand'->'models', '[]')) > 5 then raise exception 'Cadastre até 5 modelos de post.'; end if;
  if patch ? 'ai' and coalesce(patch->'ai'->>'text', '') not in ('openai', 'deepseek', 'gemini', 'anthropic', 'custom', 'claude_app') then
    raise exception 'Escolha uma das IAs da lista.';
  end if;
  update public.companies set
    name = coalesce(trim(patch->>'name'), name),
    brand = coalesce(patch->'brand', brand),
    sources = coalesce(patch->'sources', sources),
    posting = coalesce(patch->'posting', posting),
    ai = coalesce(patch->'ai', ai),
    onboarding_step = coalesce((patch->>'onboarding_step')::int, onboarding_step)
  where id = company;
end $$;

create or replace function public.finish_onboarding(company uuid) returns void language plpgsql as $$
declare b jsonb; ia text;
begin
  perform private.site_only();
  select brand, coalesce(ai->>'text', 'openai') into b, ia from public.companies where id = company;
  if ia <> 'claude_app' and not exists (select 1 from public.connections where company_id = company and provider = ia and status = 'ok') then
    raise exception 'Conecte a IA que você escolheu para concluir.';
  end if;
  if (select count(*) from public.connections where company_id = company and provider in ('buffer', 'supabase') and status = 'ok') < 2 then
    raise exception 'Conecte o Buffer e o Supabase para concluir.';
  end if;
  if coalesce(b->'research'->>'subject', '') = '' or coalesce(b->'voice'->>'tone', '') = ''
     or jsonb_array_length(coalesce(b->'pillars', '[]')) < 1 then
    raise exception 'Preencha o tema principal, o tom de voz e ao menos um pilar.';
  end if;
  update public.companies set onboarded_at = coalesce(onboarded_at, now()) where id = company;
end $$;

-- Toda ação da trilha passa aqui: confere o estado atual e cria a tarefa na mesma transação.
create or replace function public.act(company uuid, action text, args jsonb default '{}') returns bigint language plpgsql as $$
declare
  t public.topics; p public.posts; j public.jobs; material text; n bigint; txt text := left(trim(coalesce(args->>'text', '')), 20000); w timestamptz;
begin
  if action in ('suggest_brand', 'preview_brand') then
    perform private.site_only();
    return private.add_job(company, action, action, args);
  end if;

  if action in ('stop', 'keep_draft', 'resume', 'discard_draft') then
    select * into j from public.jobs where id = (args->>'job_id')::bigint and company_id = company for update;
    if j.id is null then raise exception 'Tarefa não encontrada.'; end if;
    if action = 'stop' then
      if j.kind not in ('research', 'replace', 'direct', 'create', 'revise', 'captions', 'layout', 'photo', 'own_photo', 'submit') then
        raise exception 'Esta tarefa não pode ser parada.';
      elsif j.status = 'queued' then
        update public.jobs set status = 'canceled', finished_at = now(), expires_at = now() + interval '30 minutes' where id = j.id;
      elsif j.status = 'running' then
        update public.jobs set cancel = true, progress = 'Parando' where id = j.id;
      else raise exception 'Esta tarefa já terminou.'; end if;
      return null;
    end if;
    if j.status <> 'canceled' or j.expires_at < now() then raise exception 'Este rascunho não existe mais.'; end if;
    if action = 'keep_draft' then
      update public.jobs set result = '{"kept": true}', expires_at = now() + interval '30 minutes' where id = j.id;
      return null;
    elsif action = 'discard_draft' then
      perform private.drop_draft(j.id);
      return null;
    end if;
    if j.payload ? 'post_id' and not exists (select 1 from public.posts x where x.id = (j.payload->>'post_id')::bigint and x.status = 'review') then
      raise exception 'Este post já mudou de etapa. Exclua o rascunho.';
    end if;
    delete from public.jobs where id = j.id;
    n := private.add_job(company, j.kind, j.ref, j.payload);
    update public.jobs set draft = j.draft where id = n;
    return n;
  end if;

  if (select onboarded_at from public.companies where id = company) is null then
    raise exception 'Conclua a configuração inicial antes de criar posts.';
  end if;

  if action in ('request', 'research', 'approve_topic', 'replace_topic', 'direct_topic', 'revise', 'captions')
     and (select ai->>'text' from public.companies where id = company) = 'claude_app' then
    raise exception 'A sua IA é a assinatura do Claude. Peça isso na conversa do Claude, ou escolha outra IA em Conexões.';
  end if;

  if action = 'request' then
    material := left(trim(coalesce(args->>'reference', '')), 300000);
    if args ? 'ref_post' then
      select * into p from public.posts where id = (args->>'ref_post')::bigint and company_id = company;
      if p.id is null then raise exception 'Post não encontrado.'; end if;
      material := concat_ws(E'\n\n', nullif(material, ''), 'Outro post desta empresa:' || E'\n' || (select string_agg(concat_ws('. ', s->>'title', s->>'lead', s->>'body',
        (select string_agg(concat_ws(': ', i->>'title', i->>'text'), '. ') from jsonb_array_elements(case jsonb_typeof(s->'items') when 'array' then s->'items' else '[]' end) i)), E'\n')
        from jsonb_array_elements(p.content::jsonb->'slides') s) || E'\n' || coalesce(p.content::jsonb->>'caption_instagram', ''));
    end if;
    if txt = '' and material = '' then raise exception 'Escreva o tema ou mande uma referência.'; end if;
    -- o mesmo separador de agent/research.py (REF_MARK)
    if material <> '' then txt := txt || E'\n\nReferência enviada:\n' || material; end if;
    return private.add_job(company, 'research', null, jsonb_build_object('request', txt, 'slots', 1));
  elsif action = 'writing_guide' then
    return private.add_job(company, 'writing_guide', 'writing_guide', jsonb_build_object('model', args->>'model'));
  elsif action = 'submit' and not args ? 'post_id' then
    if coalesce(args->'topic'->>'title', '') = '' or jsonb_typeof(args->'content') is distinct from 'object' then
      raise exception 'Faltam o tema e o conteúdo do post.';
    end if;
    insert into public.topics (company_id, origin, status, title, payload, created_at)
      values (company, 'claude', 'approved', args->'topic'->>'title', (args->'topic')::text, to_char(now() at time zone 'utc', 'YYYY-MM-DD"T"HH24:MI:SS"+00:00"')) returning * into t;
    return private.add_job(company, 'submit', 'topic:' || t.id, jsonb_build_object('topic_id', t.id, 'content', args->'content',
      'linkedin', args->'linkedin', 'model', args->>'model', 'media', coalesce(args->>'media', 'free')));
  elsif action = 'research' then
    return private.add_job(company, 'research', 'research', jsonb_build_object('direction', nullif(txt, ''),
      'slots', least(greatest(coalesce((args->>'slots')::int, 1), 1), 5)));
  end if;

  if args ? 'topic_id' then
    select * into t from public.topics where id = (args->>'topic_id')::bigint and company_id = company for update;
    if t.id is null or t.status <> 'proposed' then raise exception 'Este tema já foi decidido.'; end if;
    if action = 'approve_topic' then
      update public.topics set status = 'approved' where id = t.id;
      return private.add_job(company, 'create', 'topic:' || t.id, jsonb_build_object('topic_id', t.id,
        'model', nullif(args->>'model', ''),
        'media', case when args->>'media' in ('runway', 'higgsfield') then args->>'media' else 'free' end));
    elsif action = 'replace_topic' then
      update public.topics set status = 'rejected' where id = t.id;
      return private.add_job(company, 'replace', 'topic:' || t.id, jsonb_build_object('topic_id', t.id));
    elsif action = 'direct_topic' then
      if txt = '' then raise exception 'Escreva o direcionamento.'; end if;
      update public.topics set status = 'rejected' where id = t.id;
      return private.add_job(company, 'direct', 'topic:' || t.id, jsonb_build_object('topic_id', t.id, 'text', txt));
    elsif action = 'discard_topic' then
      update public.topics set status = 'rejected' where id = t.id; return null;
    end if;
  elsif args ? 'post_id' then
    select * into p from public.posts where id = (args->>'post_id')::bigint and company_id = company for update;
    if p.id is null then raise exception 'Post não encontrado.'; end if;
    if exists (select 1 from public.jobs where company_id = company and ref = 'post:' || p.id
               and status in ('queued', 'running') and kind <> 'verify') then
      raise exception 'Espere a tarefa em andamento terminar.';
    end if;
    if action in ('revise', 'submit', 'captions', 'layout', 'photo', 'own_photo', 'approve_post') and p.status <> 'review'
       or action in ('publish', 'reopen') and p.status <> 'approved'
       or action in ('retry', 'verify') and p.status not in ('published', 'failed') then
      raise exception 'Este post já mudou de etapa. Atualize a página.';
    end if;
    if action = 'approve_post' then update public.posts set status = 'approved' where id = p.id; return null;
    elsif action = 'reopen' then update public.posts set status = 'review' where id = p.id; return null;
    elsif action = 'discard_post' then
      if p.status not in ('review', 'approved') then raise exception 'Este post não pode ser descartado.'; end if;
      update public.posts set status = 'discarded' where id = p.id; return null;
    elsif action = 'revise' then
      if txt = '' then raise exception 'Escreva o que deve mudar.'; end if;
      return private.add_job(company, 'revise', 'post:' || p.id, jsonb_build_object('post_id', p.id, 'text', txt));
    elsif action = 'submit' then
      if jsonb_typeof(args->'content') is distinct from 'object' then raise exception 'Falta o conteúdo do post.'; end if;
      return private.add_job(company, 'submit', 'post:' || p.id, jsonb_build_object('post_id', p.id, 'content', args->'content', 'linkedin', args->'linkedin'));
    elsif action = 'captions' then
      return private.add_job(company, 'captions', 'post:' || p.id, jsonb_build_object('post_id', p.id, 'text', nullif(txt, '')));
    elsif action in ('layout', 'photo', 'verify', 'retry') then
      -- uma conferência agendada para depois dá lugar ao pedido de agora
      delete from public.jobs where company_id = company and ref = 'post:' || p.id and status = 'queued' and kind = 'verify';
      return private.add_job(company, action, 'post:' || p.id, jsonb_build_object('post_id', p.id));
    elsif action = 'own_photo' then
      if not exists (select 1 from public.assets a where a.company_id = company and a.kind = 'photo'
                     and a.id = (args->>'asset_id')::uuid) then raise exception 'Foto não encontrada.'; end if;
      return private.add_job(company, 'own_photo', 'post:' || p.id,
        jsonb_build_object('post_id', p.id, 'asset_id', args->>'asset_id'));
    elsif action = 'publish' then
      if args->>'mode' = 'at' then
        w := (args->>'when')::timestamptz;
        if w is null or w < now() + interval '5 minutes' then raise exception 'Escolha um horário no futuro.'; end if;
      elsif coalesce(args->>'mode', '') not in ('now', 'slot') then raise exception 'Escolha quando publicar.'; end if;
      return private.add_job(company, 'publish', 'post:' || p.id,
        jsonb_build_object('post_id', p.id, 'mode', args->>'mode', 'when', w));
    end if;
  end if;
  raise exception 'Ação desconhecida.';
end $$;
