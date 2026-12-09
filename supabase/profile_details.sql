-- 가입 정보 추가: 휴대폰 번호 · 생년월일 · 부서
-- profiles 읽기 규칙(본인 또는 관리자만)을 그대로 따르므로 다른 회원은 볼 수 없다.
-- schema.sql 다음에 한 번 실행한다. (여러 번 실행해도 안전)

alter table public.profiles add column if not exists phone text not null default '';
alter table public.profiles add column if not exists birth_date text not null default '';
alter table public.profiles add column if not exists dept text not null default '';

create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
declare first_user boolean;
begin
  perform pg_advisory_xact_lock(4242);
  select not exists (select 1 from profiles) into first_user;
  insert into profiles (id, username, name, role, status, phone, birth_date, dept)
  values (new.id,
          coalesce(nullif(new.raw_user_meta_data->>'username', ''), split_part(new.email, '@', 1)),
          left(coalesce(new.raw_user_meta_data->>'name', ''), 40),
          case when first_user then 'admin' else 'member' end,
          case when first_user then 'active' else 'pending' end,
          left(coalesce(new.raw_user_meta_data->>'phone', ''), 20),
          left(coalesce(new.raw_user_meta_data->>'birth_date', ''), 10),
          left(coalesce(new.raw_user_meta_data->>'dept', ''), 40));
  return new;
end $$;
revoke execute on function public.handle_new_user() from public, anon, authenticated;
