-- Readystart Hub 2.6.0: 작업 내용을 계정에 온라인 저장 (다른 PC 에서 로그인해도 그대로)
-- Supabase 대시보드 > SQL Editor 에 붙여 넣고 Run. 기존 표 · 데이터는 건드리지 않는다 (추가만).
--
-- user_kv   : 회원별 작은 값 (설계사무소 카드 · 일정 · 설정 등, JSON 글자). key 하나에 한 줄.
--             'blob:...' key 는 큰 파일(3D 모델 · 명함 사진 · 프로필 사진)의 버전 표시이고,
--             파일 자체는 Storage 버킷 user-files 의 <회원 id>/... 에 있다.
-- 회원은 자기 것만 읽고 쓸 수 있다 (관리자도 남의 것은 못 봄).

create table if not exists public.user_kv (
  user_id    uuid not null default auth.uid() references auth.users(id) on delete cascade,
  key        text not null check (char_length(key) between 1 and 200),
  value      text not null,
  updated_at timestamptz not null default now(),
  primary key (user_id, key)
);

alter table public.user_kv enable row level security;

drop policy if exists "user_kv own select" on public.user_kv;
drop policy if exists "user_kv own insert" on public.user_kv;
drop policy if exists "user_kv own update" on public.user_kv;
drop policy if exists "user_kv own delete" on public.user_kv;
create policy "user_kv own select" on public.user_kv for select to authenticated using (user_id = auth.uid());
create policy "user_kv own insert" on public.user_kv for insert to authenticated with check (user_id = auth.uid());
create policy "user_kv own update" on public.user_kv for update to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy "user_kv own delete" on public.user_kv for delete to authenticated using (user_id = auth.uid());

grant select, insert, update, delete on public.user_kv to authenticated;

-- 큰 파일 저장소 (비공개, 파일 하나 최대 50MB)
insert into storage.buckets (id, name, public, file_size_limit)
values ('user-files', 'user-files', false, 52428800)
on conflict (id) do nothing;

drop policy if exists "user-files own select" on storage.objects;
drop policy if exists "user-files own insert" on storage.objects;
drop policy if exists "user-files own update" on storage.objects;
drop policy if exists "user-files own delete" on storage.objects;
create policy "user-files own select" on storage.objects for select to authenticated
  using (bucket_id = 'user-files' and (storage.foldername(name))[1] = auth.uid()::text);
create policy "user-files own insert" on storage.objects for insert to authenticated
  with check (bucket_id = 'user-files' and (storage.foldername(name))[1] = auth.uid()::text);
create policy "user-files own update" on storage.objects for update to authenticated
  using (bucket_id = 'user-files' and (storage.foldername(name))[1] = auth.uid()::text)
  with check (bucket_id = 'user-files' and (storage.foldername(name))[1] = auth.uid()::text);
create policy "user-files own delete" on storage.objects for delete to authenticated
  using (bucket_id = 'user-files' and (storage.foldername(name))[1] = auth.uid()::text);
