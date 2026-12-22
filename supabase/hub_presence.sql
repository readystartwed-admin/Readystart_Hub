-- 회원 관리의 '사용 중 / 로그아웃' = 지금 Readystart Hub 를 실행 중인지 (Hub 2.9.32)
-- Hub 는 로그인해 있는 동안 1분마다 hub_beat(true) 를, 닫거나 로그아웃할 때 hub_beat(false) 를 부른다.
-- PC 가 꺼지거나 인터넷이 끊겨 신호가 멈추면 150초 뒤부터 로그아웃으로 본다.
-- schema.sql 다음에 한 번 실행한다. (여러 번 실행해도 안전 · 기존 데이터는 건드리지 않음)

create table if not exists public.hub_presence (
  user_id uuid not null references public.profiles(id) on delete cascade,
  device text not null check (length(device) between 1 and 64),   -- Hub 실행마다 다른 값 (PC 여러 대 구분)
  seen_at timestamptz not null default now(),
  primary key (user_id, device)
);

-- 표는 직접 읽고 쓸 수 없고, 아래 함수로만 쓴다
alter table public.hub_presence enable row level security;
revoke all on public.hub_presence from anon, authenticated;

-- 본인: 실행 중 신호 / 종료 신호
create or replace function public.hub_beat(p_device text, p_on boolean) returns void
language plpgsql security definer set search_path = public as $$
begin
  if auth.uid() is null then
    raise exception '로그인이 필요합니다.';
  end if;
  delete from hub_presence
   where user_id = auth.uid() and (seen_at < now() - interval '1 day' or (not p_on and device = p_device));
  if p_on and exists (select 1 from profiles where id = auth.uid() and status = 'active') then
    insert into hub_presence (user_id, device) values (auth.uid(), p_device)
    on conflict (user_id, device) do update set seen_at = now();
  end if;
end $$;

-- 관리자: 지금 Hub 를 실행 중인 회원 id 목록
create or replace function public.admin_hub_online() returns uuid[]
language plpgsql stable security definer set search_path = public as $$
begin
  perform public._require_admin();
  return coalesce((select array_agg(distinct user_id) from hub_presence
                    where seen_at > now() - interval '150 seconds'), array[]::uuid[]);
end $$;

revoke execute on function public.hub_beat(text, boolean), public.admin_hub_online() from public, anon, authenticated;
grant execute on function public.hub_beat(text, boolean), public.admin_hub_online() to authenticated;
