"""온라인 회원 DB(Supabase) 접속 정보.

URL 과 publishable(anon) 키는 공개되어도 되는 값이다. 실제 권한은 서버의 보안 규칙(RLS)과
관리자 확인 함수가 막는다. service_role 키는 절대 여기에 넣지 않는다.
비어 있으면 예전처럼 이 PC 안의 계정(로컬)으로 동작한다.
"""
SUPABASE_URL = "https://rrcwbmkmdzvttdkcrhvg.supabase.co"
SUPABASE_KEY = "sb_publishable_xLGk1ugvOQ1EfzcV7ITOUg_Ti7uL7w7"
