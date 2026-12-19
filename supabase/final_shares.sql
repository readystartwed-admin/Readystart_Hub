-- 최종본 공유 (Nexus 0.29.6~): '최종본으로 지정' 한 문서는 Nexus 를 쓸 수 있는 모든 회원과
-- 같은 계정의 다른 PC 에 자동으로 보인다 (사용자 결정 12-19, Hub 에서 대상을 고르지 않음).
-- PC 마다 사본 하나: Storage 버킷 work-shares 의 '<내 id>/nexus.d.<PC id>.db.gz' (+ 첨부 'nexus.d.<PC id>.f.<sha>.<n>').
-- work_shares.sql 다음에 한 번 실행한다. (여러 번 실행해도 안전)

create table if not exists public.final_snapshots (
  owner_id uuid not null references public.profiles(id) on delete cascade,
  device text not null check (device ~ '^[a-z0-9]{8,40}$'),
  app text not null default 'nexus' check (app ~ '^[a-z0-9_-]{1,32}$'),
  device_name text not null default '',
  size bigint not null default 0,
  finals integer not null default 0,
  updated_at timestamptz not null default now(),
  primary key (owner_id, device, app)
);

alter table public.final_snapshots enable row level security;
revoke all on public.final_snapshots from anon, authenticated;   -- 읽기 · 쓰기는 아래 함수로만

-- 이 앱을 쓸 수 있는 회원인지 (사용 중 + 관리자 또는 앱 권한)
create or replace function public.can_use_app(p_user uuid, p_app text) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from profiles p where p.id = p_user and p.status = 'active'
                  and (p.role = 'admin' or exists (select 1 from app_grants g where g.user_id = p.id and g.app = p_app)));
$$;

-- 그 사람의 최종본을 내가 볼 수 있는지: 나 자신(다른 PC) 또는 둘 다 이 앱을 쓸 수 있는 회원
create or replace function public.can_see_finals(p_owner uuid, p_app text) returns boolean
language sql stable security definer set search_path = public as $$
  select auth.uid() is not null and public.can_use_app(auth.uid(), p_app) and public.can_use_app(p_owner, p_app);
$$;

-- 내 PC 의 사본을 올린 뒤 기록 (최종본이 0개면 행을 지움)
create or replace function public.touch_final_snapshot(p_app text, p_device text, p_device_name text,
                                                       p_size bigint, p_finals integer) returns void
language plpgsql security definer set search_path = public as $$
begin
  if p_finals <= 0 then
    delete from final_snapshots where owner_id = auth.uid() and device = p_device and app = p_app;
    return;
  end if;
  insert into final_snapshots (owner_id, device, app, device_name, size, finals, updated_at)
  values (auth.uid(), p_device, p_app, left(coalesce(p_device_name, ''), 64), p_size, p_finals, now())
  on conflict (owner_id, device, app) do update
    set device_name = excluded.device_name, size = excluded.size, finals = excluded.finals, updated_at = now();
end $$;

-- 내가 볼 수 있는 최종본 사본 목록 (나의 다른 PC 포함, 최근 순)
create or replace function public.final_sources(p_app text)
returns table (owner_id uuid, device text, username text, name text, device_name text,
               size bigint, finals integer, updated_at timestamptz, mine boolean)
language sql stable security definer set search_path = public as $$
  select f.owner_id, f.device, o.username, o.name, f.device_name, f.size, f.finals, f.updated_at,
         f.owner_id = auth.uid()
    from final_snapshots f join profiles o on o.id = f.owner_id
   where f.app = p_app and f.finals > 0 and public.can_see_finals(f.owner_id, p_app)
   order by f.updated_at desc;
$$;

revoke execute on function public.can_use_app(uuid, text), public.can_see_finals(uuid, text),
  public.touch_final_snapshot(text, text, text, bigint, integer), public.final_sources(text)
  from public, anon, authenticated;
grant execute on function public.can_see_finals(uuid, text),
  public.touch_final_snapshot(text, text, text, bigint, integer), public.final_sources(text) to authenticated;

-- Storage 읽기 규칙(work_shares.sql 의 'work-shares read')이 부르는 함수에 '최종본은 모든 Nexus 회원' 을 더한다.
-- 예전 방식(Hub 에서 고른 회원) 도 그대로 둔다.
create or replace function public.can_read_share(p_owner text, p_app text) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from work_shares s join profiles p on p.id = s.member_id
                  where s.owner_id::text = p_owner and s.app = p_app
                    and s.member_id = auth.uid() and p.status = 'active')
      or (p_owner ~ '^[0-9a-f-]{36}$' and public.can_see_finals(p_owner::uuid, p_app));
$$;
