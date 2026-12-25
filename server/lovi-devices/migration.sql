-- LOVI Studio, «Мои устройства»: список компьютеров, общий ключ для связи и поручения тем, кто выключен.
create table public.lovi_devices (
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  id text not null check (id ~ '^[0-9a-f]{8,40}$'),
  name text not null check (char_length(name) between 1 and 40),
  kind text not null default 'pc' check (kind in ('pc', 'lap')),
  os text not null default '' check (char_length(os) <= 12),
  control boolean not null default false,
  seen timestamptz not null default now(),
  primary key (user_id, id)
);
create table public.lovi_links (
  user_id uuid primary key default auth.uid() references auth.users(id) on delete cascade,
  secret text not null default replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '')
);
create table public.lovi_errands (
  id text primary key check (id ~ '^[0-9a-f]{16,40}$'),
  user_id uuid not null default auth.uid(),
  device text not null,
  body text not null check (char_length(body) <= 12000),
  made timestamptz not null default now(),
  foreign key (user_id, device) references public.lovi_devices(user_id, id) on delete cascade
);
create index lovi_errands_device on public.lovi_errands (user_id, device);

alter table public.lovi_devices enable row level security;
alter table public.lovi_links enable row level security;
alter table public.lovi_errands enable row level security;
revoke all on public.lovi_devices, public.lovi_links, public.lovi_errands from anon, authenticated;
grant select, insert, update, delete on public.lovi_devices to authenticated;
grant select, insert on public.lovi_links to authenticated;
grant select, insert, delete on public.lovi_errands to authenticated;

create policy "lovi devices own" on public.lovi_devices for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
create policy "lovi links read own" on public.lovi_links for select to authenticated
  using (user_id = (select auth.uid()));
create policy "lovi links add own" on public.lovi_links for insert to authenticated
  with check (user_id = (select auth.uid()));
create policy "lovi errands own" on public.lovi_errands for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));

-- не больше 12 компьютеров и 40 ждущих поручений на человека
create function public.lovi_devices_cap() returns trigger language plpgsql security invoker set search_path = '' as $$
begin
  if tg_table_name = 'lovi_devices' then
    if (select count(*) from public.lovi_devices d where d.user_id = new.user_id) >= 12
       and not exists (select 1 from public.lovi_devices d where d.user_id = new.user_id and d.id = new.id) then
      raise exception 'too_many_devices';
    end if;
  elsif (select count(*) from public.lovi_errands e where e.user_id = new.user_id) >= 40 then
    raise exception 'too_many_errands';
  end if;
  return new;
end $$;
create trigger lovi_devices_cap before insert on public.lovi_devices for each row execute function public.lovi_devices_cap();
create trigger lovi_errands_cap before insert on public.lovi_errands for each row execute function public.lovi_devices_cap();

-- один запрос на всё: отметиться, узнать остальных и забрать свои поручения
create function public.lovi_hello(p_id text, p_name text, p_kind text, p_os text, p_control boolean)
returns json language plpgsql security invoker set search_path = '' as $$
declare
  me uuid := auth.uid();
  todo json;
begin
  if me is null then raise exception 'signed_out'; end if;
  insert into public.lovi_devices as d (user_id, id, name, kind, os, control) values (me, p_id, p_name, p_kind, p_os, p_control)
    on conflict (user_id, id) do update set name = excluded.name, kind = excluded.kind, os = excluded.os, control = excluded.control, seen = now();
  insert into public.lovi_links (user_id) values (me) on conflict do nothing;
  with gone as (delete from public.lovi_errands e where e.user_id = me and (e.device = p_id or e.made < now() - interval '7 days')
                returning e.id, e.device, e.body, e.made)
  select coalesce(json_agg(json_build_object('id', id, 'body', body) order by made), '[]'::json) into todo
    from gone where device = p_id and made >= now() - interval '7 days';
  return json_build_object(
    'secret', (select l.secret from public.lovi_links l where l.user_id = me),
    'errands', todo,
    'devices', (select json_agg(json_build_object('id', d.id, 'name', d.name, 'kind', d.kind, 'os', d.os, 'control', d.control,
                 'ago', round(extract(epoch from now() - d.seen))) order by d.seen desc) from public.lovi_devices d where d.user_id = me));
end $$;
revoke all on function public.lovi_hello(text, text, text, text, boolean) from public, anon;
grant execute on function public.lovi_hello(text, text, text, text, boolean) to authenticated;
revoke all on function public.lovi_devices_cap() from public, anon, authenticated;
