-- LOVI HotKey: сценарии и сокращения, общие для компьютеров одного LOVI ID. Одна строка на человека.
create table public.lovi_hotkeys (
  user_id uuid primary key default auth.uid() references auth.users(id) on delete cascade,
  rev integer not null default 1,
  body text not null check (char_length(body) <= 200000),
  at timestamptz not null default now()
);
alter table public.lovi_hotkeys enable row level security;
revoke all on public.lovi_hotkeys from anon, authenticated;
grant select, insert, update on public.lovi_hotkeys to authenticated;
create policy "lovi hotkeys own" on public.lovi_hotkeys for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));

-- p_body пуст: отдать набор, если он новее p_rev. Не пуст: записать поверх p_rev; успели раньше нас — вернуть их набор, сольёт клиент
create function public.lovi_keys(p_rev integer, p_body text default null)
returns json language plpgsql security invoker set search_path = '' as $$
declare
  me uuid := auth.uid();
  made integer;
  now_ public.lovi_hotkeys;
begin
  if me is null then raise exception 'signed_out'; end if;
  if p_body is not null then
    insert into public.lovi_hotkeys as h (user_id, body) select me, p_body where p_rev = 0 or exists (select 1 from public.lovi_hotkeys e where e.user_id = me)
      on conflict (user_id) do update set body = excluded.body, rev = h.rev + 1, at = now() where h.rev = p_rev
      returning h.rev into made;
    if made is not null then return json_build_object('rev', made, 'ok', true); end if;
  end if;
  select * into now_ from public.lovi_hotkeys where user_id = me;
  if not found then return json_build_object('rev', 0); end if;
  if now_.rev = p_rev then return json_build_object('rev', now_.rev); end if;
  return json_build_object('rev', now_.rev, 'body', now_.body);
end $$;
revoke all on function public.lovi_keys(integer, text) from public, anon;
grant execute on function public.lovi_keys(integer, text) to authenticated;

-- lovi_hello дополнительно отдаёт номер набора: 'keys', coalesce((select h.rev from public.lovi_hotkeys h where h.user_id = me), 0)
