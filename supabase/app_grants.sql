-- 앱별 사용 권한 (Readystart Hub 한 번 로그인 → 승인된 앱만 바로 사용)
-- 관리자는 모든 앱을 쓸 수 있고, 회원은 관리자가 앱마다 허용해 줘야 한다.
-- schema.sql 다음에 한 번 실행한다. (여러 번 실행해도 안전)

create table if not exists public.app_grants (
  user_id uuid not null references public.profiles(id) on delete cascade,
  app text not null check (app ~ '^[a-z0-9_-]{1,32}$'),
  granted_by uuid references public.profiles(id) on delete set null,
  granted_at timestamptz not null default now(),
  primary key (user_id, app)
);

alter table public.app_grants enable row level security;
revoke all on public.app_grants from anon, authenticated;
grant select on public.app_grants to authenticated;

drop policy if exists "read own or admin" on public.app_grants;
create policy "read own or admin" on public.app_grants for select to authenticated
  using (user_id = auth.uid() or public.is_admin());

-- 이 계정이 쓸 수 있는 앱 목록. 관리자는 '*' (모든 앱)
create or replace function public.my_apps() returns text[]
language sql stable security definer set search_path = public as $$
  select case
    when public.is_admin() then array['*']
    else coalesce((select array_agg(g.app order by g.app) from app_grants g
                    join profiles p on p.id = g.user_id
                   where g.user_id = auth.uid() and p.status = 'active'), array[]::text[])
  end;
$$;

-- 관리자: 회원에게 앱 사용 허용 / 해제
create or replace function public.admin_set_app_grant(p_id uuid, p_app text, p_on boolean) returns void
language plpgsql security definer set search_path = public as $$
begin
  perform public._require_admin();
  if p_on then
    insert into app_grants (user_id, app, granted_by) values (p_id, p_app, auth.uid())
    on conflict (user_id, app) do nothing;
  else
    delete from app_grants where user_id = p_id and app = p_app;
  end if;
end $$;

revoke execute on function public.my_apps(), public.admin_set_app_grant(uuid, text, boolean)
  from public, anon, authenticated;
grant execute on function public.my_apps(), public.admin_set_app_grant(uuid, text, boolean) to authenticated;

-- 이미 사용 중인 회원은 지금처럼 Nexus 를 계속 쓸 수 있게 허용해 둔다
insert into public.app_grants (user_id, app)
select id, 'nexus' from public.profiles where status = 'active' and role <> 'admin'
on conflict do nothing;
