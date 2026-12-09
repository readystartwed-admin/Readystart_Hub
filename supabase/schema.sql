-- Nexus 온라인 회원 DB (Supabase)
-- 회원 정보: public.profiles  (로그인/비밀번호는 Supabase Auth 가 암호화 저장)
-- 일반 회원은 자기 정보만 읽을 수 있고, 모든 변경은 관리자 확인 함수(RPC)로만 가능하다.

create extension if not exists pgcrypto with schema extensions;

create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  username text not null unique,
  name text not null default '',
  role text not null default 'member' check (role in ('admin', 'member')),
  status text not null default 'pending' check (status in ('pending', 'active', 'suspended')),
  note text not null default '',
  created_at timestamptz not null default now(),
  last_login timestamptz
);
create unique index if not exists profiles_username_lower on public.profiles (lower(username));

alter table public.profiles enable row level security;
revoke all on public.profiles from anon, authenticated;
grant select on public.profiles to authenticated;

create or replace function public.is_admin() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from profiles where id = auth.uid() and role = 'admin' and status = 'active');
$$;

drop policy if exists "read own or admin" on public.profiles;
create policy "read own or admin" on public.profiles for select to authenticated
  using (id = auth.uid() or public.is_admin());

-- 가입 시 프로필 생성: 첫 번째 계정은 관리자(사용 중), 이후는 회원(승인 대기)
create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
declare first_user boolean;
begin
  perform pg_advisory_xact_lock(4242);
  select not exists (select 1 from profiles) into first_user;
  insert into profiles (id, username, name, role, status)
  values (new.id,
          coalesce(nullif(new.raw_user_meta_data->>'username', ''), split_part(new.email, '@', 1)),
          coalesce(new.raw_user_meta_data->>'name', ''),
          case when first_user then 'admin' else 'member' end,
          case when first_user then 'active' else 'pending' end);
  return new;
end $$;
drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function public.handle_new_user();

-- 로그인 전 확인용 (계정이 하나라도 있는지, 아이디 사용 가능 여부)
create or replace function public.has_any_user() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from profiles);
$$;
create or replace function public.username_taken(p_username text) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from profiles where lower(username) = lower(p_username));
$$;

-- 로그인 시각 기록 (본인)
create or replace function public.touch_login() returns void
language sql security definer set search_path = public as $$
  update profiles set last_login = now() where id = auth.uid();
$$;

-- 관리자 전용 -----------------------------------------------------------
create or replace function public._require_admin() returns void
language plpgsql stable security definer set search_path = public as $$
begin
  if not public.is_admin() then raise exception '관리자만 사용할 수 있습니다.'; end if;
end $$;

create or replace function public._guard_last_admin(p_id uuid) returns void
language plpgsql stable security definer set search_path = public as $$
begin
  if exists (select 1 from profiles where id = p_id and role = 'admin' and status = 'active')
     and (select count(*) from profiles where role = 'admin' and status = 'active') <= 1 then
    raise exception '마지막 관리자 계정은 변경/정지/삭제할 수 없습니다.';
  end if;
end $$;

create or replace function public.admin_set_status(p_id uuid, p_status text) returns void
language plpgsql security definer set search_path = public as $$
begin
  perform public._require_admin();
  if p_status not in ('pending', 'active', 'suspended') then raise exception '잘못된 상태입니다.'; end if;
  if p_status <> 'active' then
    if p_id = auth.uid() then raise exception '자기 계정은 정지할 수 없습니다.'; end if;
    perform public._guard_last_admin(p_id);
  end if;
  update profiles set status = p_status where id = p_id;
end $$;

create or replace function public.admin_set_role(p_id uuid, p_role text) returns void
language plpgsql security definer set search_path = public as $$
begin
  perform public._require_admin();
  if p_role not in ('admin', 'member') then raise exception '잘못된 권한입니다.'; end if;
  if p_role <> 'admin' then
    if p_id = auth.uid() then raise exception '자기 계정의 관리자 권한은 해제할 수 없습니다.'; end if;
    perform public._guard_last_admin(p_id);
  end if;
  update profiles set role = p_role where id = p_id;
end $$;

create or replace function public.admin_set_profile(p_id uuid, p_name text, p_note text) returns void
language plpgsql security definer set search_path = public as $$
begin
  perform public._require_admin();
  update profiles set name = coalesce(p_name, name), note = coalesce(p_note, note) where id = p_id;
end $$;

create or replace function public.admin_reset_password(p_id uuid, p_password text) returns void
language plpgsql security definer set search_path = public, extensions as $$
begin
  perform public._require_admin();
  if length(coalesce(p_password, '')) < 6 then raise exception '비밀번호는 6자 이상이어야 합니다.'; end if;
  update auth.users set encrypted_password = extensions.crypt(p_password, extensions.gen_salt('bf')),
                        updated_at = now()
   where id = p_id;
end $$;

create or replace function public.admin_delete_user(p_id uuid) returns void
language plpgsql security definer set search_path = public as $$
begin
  perform public._require_admin();
  if p_id = auth.uid() then raise exception '자기 계정은 삭제할 수 없습니다.'; end if;
  perform public._guard_last_admin(p_id);
  delete from auth.users where id = p_id;
end $$;

-- 실행 권한: 기본 PUBLIC 실행 권한을 없애고 필요한 것만 허용
revoke execute on function public.is_admin(), public.handle_new_user(), public.has_any_user(),
  public.username_taken(text), public.touch_login(), public._require_admin(), public._guard_last_admin(uuid),
  public.admin_set_status(uuid, text), public.admin_set_role(uuid, text), public.admin_set_profile(uuid, text, text),
  public.admin_reset_password(uuid, text), public.admin_delete_user(uuid) from public, anon, authenticated;
grant execute on function public.has_any_user(), public.username_taken(text) to anon, authenticated;
grant execute on function public.is_admin(), public.touch_login(), public.admin_set_status(uuid, text),
  public.admin_set_role(uuid, text), public.admin_set_profile(uuid, text, text),
  public.admin_reset_password(uuid, text), public.admin_delete_user(uuid) to authenticated;
