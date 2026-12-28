-- Uma instalação, uma empresa. O site e o worker usam o dono do banco; o motor, que lida com conteúdo da internet,
-- usa o papel `engine`, que só enxerga as próprias tabelas e nunca as chaves.
create extension pgcrypto with schema public;
create schema private;

create table public.companies (
  id uuid primary key default gen_random_uuid(),
  name text not null check (length(trim(name)) between 1 and 120),
  onboarding_step int not null default 0,
  onboarded_at timestamptz,
  brand jsonb not null default '{}',     -- identidade, voz, pilares, visual, regras (formato do motor)
  sources jsonb not null default '{}',   -- perfis, termos e sites que orientam a pesquisa
  posting jsonb not null default '{}',   -- redes, dias, horários, posts por semana, ciclo semanal
  created_at timestamptz not null default now()
);
create unique index companies_one on public.companies ((true));

create table public.connections (
  company_id uuid not null references public.companies on delete cascade,
  provider text not null check (provider in ('openai', 'anthropic', 'buffer', 'supabase', 'apify', 'pexels', 'runway')),
  secret bytea not null,                 -- cifrada com o arquivo cofre.key, que fica fora do banco
  last4 text not null,
  status text not null default 'checking' check (status in ('checking', 'ok', 'error')),
  message text,
  info jsonb not null default '{}',
  checked_at timestamptz,
  primary key (company_id, provider)
);

create table public.assets (
  id uuid primary key default gen_random_uuid(),
  company_id uuid not null references public.companies on delete cascade,
  kind text not null check (kind in ('logo_light', 'logo_dark', 'font_regular', 'font_medium', 'font_display',
                                     'photo', 'style', 'document')),
  path text not null unique,
  name text not null,
  size bigint not null default 0,
  created_at timestamptz not null default now(),
  check (path like company_id::text || '/' || kind || '/%' and path not like '%..%')
);
create index on public.assets (company_id);

create table public.jobs (
  id bigint generated always as identity primary key,
  company_id uuid not null references public.companies on delete cascade,
  kind text not null,
  ref text,                              -- post:ID | topic:ID | conn:X: impede dois pedidos iguais ao mesmo tempo
  payload jsonb not null default '{}',
  status text not null default 'queued' check (status in ('queued', 'running', 'done', 'failed')),
  progress text,
  result jsonb,
  error text,
  attempts int not null default 0,
  run_after timestamptz not null default now(),
  heartbeat timestamptz,
  created_at timestamptz not null default now(),
  finished_at timestamptz
);
create unique index jobs_one_per_ref on public.jobs (company_id, ref) where status in ('queued', 'running') and ref is not null;
-- Uma tarefa pesada por empresa de cada vez (a pasta de trabalho é da empresa)
create unique index jobs_one_running on public.jobs (company_id)
  where status = 'running' and kind <> 'check_connection';
create index jobs_queue on public.jobs (run_after) where status = 'queued';
create index on public.jobs (company_id, id desc);

-- ---------- tabelas do motor (company_id entra sozinho pela sessão) ----------
create function private.engine_company() returns uuid language sql stable
  set search_path = '' as $$ select nullif(current_setting('app.company_id', true), '')::uuid $$;

create table public.weeks (
  id bigint generated always as identity primary key,
  company_id uuid not null default private.engine_company() references public.companies on delete cascade,
  week_start text not null, n_posts int, direction text, status text not null default 'asking',
  unique (company_id, week_start)
);
create table public.topics (
  id bigint generated always as identity primary key,
  company_id uuid not null default private.engine_company() references public.companies on delete cascade,
  week_id bigint, origin text not null default 'weekly', batch text, brief text,
  status text not null, title text not null, payload text not null, created_at text not null
);
create index on public.topics (company_id, id desc);
create table public.posts (
  id bigint generated always as identity primary key,
  company_id uuid not null default private.engine_company() references public.companies on delete cascade,
  topic_id bigint not null, version int not null default 1,
  status text not null,  -- review | changes | superseded | approved | published | failed | discarded
  content text not null, render_dir text, feedback text, photos text,
  metricool text,        -- registro da publicação (nome herdado do motor)
  created_at text not null, published_at text
);
create index on public.posts (company_id, id desc);
create table public.costs (
  id bigint generated always as identity primary key,
  company_id uuid not null default private.engine_company() references public.companies on delete cascade,
  kind text not null, ref text not null, usd double precision not null, detail text, created_at text not null
);
create index on public.costs (company_id, created_at);
create table public.tweets (
  id bigint generated always as identity primary key,
  company_id uuid not null default private.engine_company() references public.companies on delete cascade,
  week_start text not null, post_id bigint, status text not null, text text not null, payload text, buffer text,
  created_at text not null, published_at text
);
create table public.settings (
  company_id uuid not null default private.engine_company() references public.companies on delete cascade,
  key text not null, value text not null, primary key (company_id, key)
);
create table public.metrics (
  company_id uuid not null default private.engine_company() references public.companies on delete cascade,
  post_id bigint primary key, data text not null, updated_at text not null
);

do $$ declare t text; begin
  if not exists (select 1 from pg_roles where rolname = 'engine') then create role engine login; end if;
  grant usage on schema private to engine;
  foreach t in array array['weeks','topics','posts','costs','tweets','settings','metrics'] loop
    execute format('grant select, insert, update on public.%I to engine', t);
  end loop;
end $$;

-- ---------- funções chamadas pelo site e pelo Claude ----------
-- O Claude cria, aprova e publica, mas não mexe em chaves nem na marca.
create function private.site_only() returns void language plpgsql as $$
begin
  if current_setting('app.via', true) = 'mcp' then
    raise exception 'Isso só pode ser feito no site.' using errcode = '42501';
  end if;
end $$;

create function private.add_job(c uuid, k text, r text, p jsonb, after timestamptz default now()) returns bigint
  language plpgsql as $$
declare j bigint;
begin
  if (select count(*) from public.jobs where company_id = c and status in ('queued', 'running')
        and run_after <= now()) >= 20 then
    raise exception 'Há muitas tarefas na fila. Espere alguma terminar.';
  end if;
  insert into public.jobs (company_id, kind, ref, payload, run_after) values (c, k, r, p, after) returning id into j;
  return j;
exception when unique_violation then
  raise exception 'Isso já está em andamento.';
end $$;

create function public.create_company(company_name text) returns uuid language plpgsql as $$
declare c uuid;
begin
  perform private.site_only();
  insert into public.companies (name) values (trim(company_name)) returning id into c;
  return c;
exception when unique_violation then
  raise exception 'Esta instalação já tem uma empresa.';
end $$;

-- Campos ausentes ficam como estão.
create function public.save_company(company uuid, patch jsonb) returns void language plpgsql as $$
begin
  perform private.site_only();
  if length(patch::text) > 200000 then raise exception 'Texto longo demais. Use a área de documentos.'; end if;
  update public.companies set
    name = coalesce(trim(patch->>'name'), name),
    brand = coalesce(patch->'brand', brand),
    sources = coalesce(patch->'sources', sources),
    posting = coalesce(patch->'posting', posting),
    onboarding_step = coalesce((patch->>'onboarding_step')::int, onboarding_step)
  where id = company;
end $$;

create function public.finish_onboarding(company uuid) returns void language plpgsql as $$
declare b jsonb; n int;
begin
  perform private.site_only();
  select brand into b from public.companies where id = company;
  select count(*) into n from public.connections where company_id = company and provider in ('openai', 'buffer', 'supabase') and status = 'ok';
  if n < 3 then raise exception 'Conecte a OpenAI, o Buffer e o Supabase para concluir.'; end if;
  if coalesce(b->'research'->>'subject', '') = '' or coalesce(b->'voice'->>'tone', '') = ''
     or jsonb_array_length(coalesce(b->'pillars', '[]')) < 1 then
    raise exception 'Preencha o tema principal, o tom de voz e ao menos um pilar.';
  end if;
  update public.companies set onboarded_at = coalesce(onboarded_at, now()) where id = company;
end $$;

create function public.set_connection(company uuid, provider text, secret text) returns void language plpgsql as $$
#variable_conflict use_variable
declare k text := trim(secret);
begin
  perform private.site_only();
  if length(k) not between 8 and 4000 then raise exception 'Essa chave não parece completa.'; end if;
  insert into public.connections as x (company_id, provider, secret, last4)
    values (company, provider, pgp_sym_encrypt(k, current_setting('app.key')), right(k, 4))
    on conflict on constraint connections_pkey do update
      set secret = excluded.secret, last4 = excluded.last4, status = 'checking', message = null, info = '{}';
  delete from public.jobs j where j.company_id = company and j.ref = 'conn:' || provider and j.status = 'queued';
  -- uma checagem já rodando usa a chave antiga: esta entra sem ref e roda depois
  perform private.add_job(company, 'check_connection',
    case when exists (select 1 from public.jobs j where j.company_id = company and j.ref = 'conn:' || provider
                      and j.status = 'running') then null else 'conn:' || provider end,
    jsonb_build_object('provider', provider));
end $$;

create function public.check_connection(company uuid, provider text) returns void language plpgsql as $$
#variable_conflict use_variable
begin
  perform private.site_only();
  if not exists (select 1 from public.connections x where x.company_id = company and x.provider = provider) then
    raise exception 'Essa conexão não existe.';
  end if;
  perform private.add_job(company, 'check_connection', 'conn:' || provider, jsonb_build_object('provider', provider));
end $$;

create function public.delete_connection(company uuid, provider text) returns void language plpgsql as $$
#variable_conflict use_variable
begin
  perform private.site_only();
  delete from public.connections x where x.company_id = company and x.provider = provider;
end $$;

create function public.add_asset(company uuid, kind text, path text, name text, size bigint) returns uuid
  language plpgsql as $$
#variable_conflict use_variable
declare a uuid;
begin
  perform private.site_only();
  if (select count(*) from public.assets x where x.company_id = company) >= 200 then
    raise exception 'Limite de 200 arquivos por empresa.';
  end if;
  if kind not in ('photo', 'document') then
    delete from public.assets x where x.company_id = company and x.kind = kind;
  end if;
  insert into public.assets (company_id, kind, path, name, size) values (company, kind, path, name, size)
    returning id into a;
  return a;
end $$;

create function public.delete_asset(asset uuid) returns text language plpgsql as $$
declare a public.assets;
begin
  perform private.site_only();
  delete from public.assets where id = asset returning * into a;
  return a.path;
end $$;

-- Toda ação da trilha passa aqui: confere o estado atual e cria a tarefa na mesma transação.
create function public.act(company uuid, action text, args jsonb default '{}') returns bigint language plpgsql as $$
declare
  t public.topics; p public.posts; txt text := left(trim(coalesce(args->>'text', '')), 20000); w timestamptz;
begin
  if action in ('suggest_brand', 'preview_brand') then
    perform private.site_only();
    return private.add_job(company, action, action, args);
  end if;
  if (select onboarded_at from public.companies where id = company) is null then
    raise exception 'Conclua a configuração inicial antes de criar posts.';
  end if;

  if action = 'request' then
    if txt = '' then raise exception 'Escreva o tema ou cole um link.'; end if;
    return private.add_job(company, 'research', null, jsonb_build_object('request', txt, 'slots', 1));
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
        'media', case when args->>'media' = 'runway' then 'runway' else 'free' end));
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
    if action in ('revise', 'captions', 'layout', 'photo', 'own_photo', 'approve_post') and p.status <> 'review'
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
