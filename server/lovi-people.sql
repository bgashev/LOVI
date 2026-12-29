-- Пользователи для LOVI CORE (миграция lovi_core_people). Читает auth.users, поэтому доступна только service_role.
CREATE OR REPLACE FUNCTION public.lovi_people()
 RETURNS jsonb
 LANGUAGE sql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
with t as (select (now() at time zone 'Asia/Almaty')::date as today)
select jsonb_build_object(
  'today', (select today from t),
  'accounts', (select coalesce(jsonb_agg(x order by x.created_at desc), '[]') from (
      select left(u.id::text, 8) as id, u.raw_user_meta_data->>'name' as name, u.email, u.created_at, u.last_sign_in_at,
        u.email_confirmed_at is not null as confirmed,
        coalesce(u.raw_user_meta_data->>'avatar', '0') not in ('0', '') as avatar,
        exists(select 1 from public.lovi_hotkeys h where h.user_id = u.id) as hotkeys,
        (select coalesce(jsonb_agg(jsonb_build_object('name', d.name, 'kind', d.kind, 'os', d.os, 'control', d.control, 'off', d.off, 'seen', d.seen) order by d.seen desc), '[]')
           from public.lovi_devices d where d.user_id = u.id) as devices
      from auth.users u where u.raw_user_meta_data ? 'name'
      order by u.created_at desc limit 500) x),
  'installs', (select coalesce(jsonb_object_agg(left(i.id::text, 8), jsonb_build_object(
      'lang', i.lang,
      'days', (select coalesce(jsonb_agg(d.day order by d.day), '[]') from public.lovi_days d, t where d.install_id = i.id and d.day > t.today - 30),
      'hours', (select coalesce(jsonb_agg((select count(*) from public.lovi_days d where d.install_id = i.id and d.hours & (1 << h) <> 0) order by h), '[]') from generate_series(0, 23) h),
      'events', (select coalesce(jsonb_object_agg(e.event, e.n), '{}') from (select event, sum(n) as n from public.lovi_usage v where v.install_id = i.id group by event) e)
    )), '{}') from (select * from public.lovi_installs order by last_seen desc limit 100) i)
) $function$
;
revoke all on function public.lovi_people() from public, anon, authenticated;
grant execute on function public.lovi_people() to service_role;
