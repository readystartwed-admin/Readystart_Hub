-- 작업 공유: 관리자가 고른 회원에게 내 작업(Nexus 데이터 사본)을 보여 준다.
-- 사본 파일은 Storage 버킷 work-shares 의 '<내 id>/<앱>.db.gz' 에 올라가고,
-- 공유받은 회원만 내려받을 수 있다 (읽기 전용으로 열림). 공유를 끄면 바로 못 받는다.
-- schema.sql · app_grants.sql 다음에 한 번 실행한다. (여러 번 실행해도 안전)

create table if not exists public.work_shares (
  owner_id uuid not null references public.profiles(id) on delete cascade,
  member_id uuid not null references public.profiles(id) on delete cascade,
  app text not null default 'nexus' check (app ~ '^[a-z0-9_-]{1,32}$'),
  created_at timestamptz not null default now(),
  primary key (owner_id, member_id, app),
  check (owner_id <> member_id)
);
create index if not exists work_shares_member on public.work_shares (member_id, app);

-- 마지막으로 올린 사본 정보 (크기 · 시각)
create table if not exists public.work_snapshots (
  owner_id uuid not null references public.profiles(id) on delete cascade,
  app text not null default 'nexus' check (app ~ '^[a-z0-9_-]{1,32}$'),
  size bigint not null default 0,
  updated_at timestamptz not null default now(),
  primary key (owner_id, app)
);

alter table public.work_shares enable row level security;
alter table public.work_snapshots enable row level security;
revoke all on public.work_shares, public.work_snapshots from anon, authenticated;
grant select on public.work_shares, public.work_snapshots to authenticated;

drop policy if exists "read own shares" on public.work_shares;
create policy "read own shares" on public.work_shares for select to authenticated
  using (owner_id = auth.uid() or member_id = auth.uid());
drop policy if exists "read own snapshot" on public.work_snapshots;
create policy "read own snapshot" on public.work_snapshots for select to authenticated
  using (owner_id = auth.uid());

-- 공유받을 수 있는 회원인지 (사용 중인 계정 + 공유 행 있음)
create or replace function public.can_read_share(p_owner text, p_app text) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from work_shares s join profiles p on p.id = s.member_id
                  where s.owner_id::text = p_owner and s.app = p_app
                    and s.member_id = auth.uid() and p.status = 'active');
$$;

-- 관리자: 내 작업을 회원에게 공유 / 해제
create or replace function public.set_work_share(p_member uuid, p_app text, p_on boolean) returns void
language plpgsql security definer set search_path = public as $$
begin
  perform public._require_admin();
  if p_member = auth.uid() then raise exception '자기 자신에게는 공유할 수 없습니다.'; end if;
  if p_on then
    insert into work_shares (owner_id, member_id, app) values (auth.uid(), p_member, p_app)
    on conflict do nothing;
  else
    delete from work_shares where owner_id = auth.uid() and member_id = p_member and app = p_app;
  end if;
end $$;

-- 사본을 올린 뒤 기록 (본인)
create or replace function public.touch_work_snapshot(p_app text, p_size bigint) returns void
language sql security definer set search_path = public as $$
  insert into work_snapshots (owner_id, app, size, updated_at) values (auth.uid(), p_app, p_size, now())
  on conflict (owner_id, app) do update set size = excluded.size, updated_at = now();
$$;

-- 나에게 공유된 작업 목록 (공유한 사람 이름 · 마지막으로 올린 시각)
create or replace function public.shared_with_me(p_app text)
returns table (owner_id uuid, username text, name text, size bigint, updated_at timestamptz)
language sql stable security definer set search_path = public as $$
  select s.owner_id, o.username, o.name, w.size, w.updated_at
    from work_shares s
    join profiles o on o.id = s.owner_id
    join profiles me on me.id = s.member_id
    left join work_snapshots w on w.owner_id = s.owner_id and w.app = s.app
   where s.member_id = auth.uid() and s.app = p_app and me.status = 'active' and o.status = 'active'
   order by w.updated_at desc nulls last;
$$;

revoke execute on function public.can_read_share(text, text), public.set_work_share(uuid, text, boolean),
  public.touch_work_snapshot(text, bigint), public.shared_with_me(text) from public, anon, authenticated;
grant execute on function public.can_read_share(text, text), public.set_work_share(uuid, text, boolean),
  public.touch_work_snapshot(text, bigint), public.shared_with_me(text) to authenticated;

-- 사본 파일 저장소 (비공개). 한 파일 최대 50MB (Supabase 무료 요금제 한도)
insert into storage.buckets (id, name, public, file_size_limit)
values ('work-shares', 'work-shares', false, 52428800)
on conflict (id) do nothing;

-- 내 폴더에만 올리기 · 고치기 · 지우기, 읽기는 나 또는 공유받은 회원
drop policy if exists "work-shares insert own" on storage.objects;
create policy "work-shares insert own" on storage.objects for insert to authenticated
  with check (bucket_id = 'work-shares' and (storage.foldername(name))[1] = auth.uid()::text);
drop policy if exists "work-shares update own" on storage.objects;
create policy "work-shares update own" on storage.objects for update to authenticated
  using (bucket_id = 'work-shares' and (storage.foldername(name))[1] = auth.uid()::text)
  with check (bucket_id = 'work-shares' and (storage.foldername(name))[1] = auth.uid()::text);
drop policy if exists "work-shares delete own" on storage.objects;
create policy "work-shares delete own" on storage.objects for delete to authenticated
  using (bucket_id = 'work-shares' and (storage.foldername(name))[1] = auth.uid()::text);
drop policy if exists "work-shares read" on storage.objects;
create policy "work-shares read" on storage.objects for select to authenticated
  using (bucket_id = 'work-shares' and (
    (storage.foldername(name))[1] = auth.uid()::text
    or public.can_read_share((storage.foldername(name))[1], split_part(storage.filename(name), '.', 1))));
