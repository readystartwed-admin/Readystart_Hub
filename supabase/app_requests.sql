-- 앱 사용 승인 요청 (Readystart Hub 2.4.0)
-- 회원이 '승인 필요' 앱에서 [승인 요청] 을 누르면 여기에 기록되고,
-- 관리자는 회원 관리 탭에서 요청을 보고 앱별로 승인(=app_grants 추가) 또는 거절한다.
-- app_grants.sql 다음에 한 번 실행한다. (여러 번 실행해도 안전 · 기존 데이터는 지우지 않음)

create table if not exists public.app_requests (
  user_id uuid not null references public.profiles(id) on delete cascade,
  app text not null check (app ~ '^[a-z0-9_-]{1,32}$'),
  requested_at timestamptz not null default now(),
  primary key (user_id, app)
);

alter table public.app_requests enable row level security;
revoke all on public.app_requests from anon, authenticated;
grant select on public.app_requests to authenticated;

drop policy if exists "read own or admin" on public.app_requests;
create policy "read own or admin" on public.app_requests for select to authenticated
  using (user_id = auth.uid() or public.is_admin());

-- 회원: 앱 사용 승인 요청 (이미 허용된 앱이면 아무것도 안 함)
create or replace function public.request_app(p_app text) returns void
language plpgsql security definer set search_path = public as $$
begin
  if auth.uid() is null then
    raise exception '로그인이 필요합니다.';
  end if;
  if not exists (select 1 from profiles where id = auth.uid() and status = 'active') then
    raise exception '승인된 계정만 앱 사용을 요청할 수 있습니다.';
  end if;
  if exists (select 1 from app_grants where user_id = auth.uid() and app = p_app) then
    return;
  end if;
  insert into app_requests (user_id, app) values (auth.uid(), p_app)
  on conflict (user_id, app) do update set requested_at = now();
end $$;

-- 관리자: 요청 거절 (요청만 지움)
create or replace function public.admin_dismiss_app_request(p_id uuid, p_app text) returns void
language plpgsql security definer set search_path = public as $$
begin
  perform public._require_admin();
  delete from app_requests where user_id = p_id and app = p_app;
end $$;

-- 관리자: 앱 사용 허용 / 해제 (허용하면 그 앱의 요청은 처리된 것으로 지움)
create or replace function public.admin_set_app_grant(p_id uuid, p_app text, p_on boolean) returns void
language plpgsql security definer set search_path = public as $$
begin
  perform public._require_admin();
  if p_on then
    insert into app_grants (user_id, app, granted_by) values (p_id, p_app, auth.uid())
    on conflict (user_id, app) do nothing;
    delete from app_requests where user_id = p_id and app = p_app;
  else
    delete from app_grants where user_id = p_id and app = p_app;
  end if;
end $$;

revoke execute on function public.request_app(text), public.admin_dismiss_app_request(uuid, text)
  from public, anon, authenticated;
grant execute on function public.request_app(text), public.admin_dismiss_app_request(uuid, text) to authenticated;
