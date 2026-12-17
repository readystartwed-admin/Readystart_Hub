"""Hub 에서 관리하는 앱 목록 (앱 카탈로그).

새 앱을 추가하려면 APPS 에 항목을 하나 더 넣는다.
- tag: GitHub Release 태그 앞부분 (예: 'v' → v0.10.0, 'hub-v' → hub-v1.0.0)
- asset: Release 에 올라간 설치 파일 이름 앞부분
- appid: Inno Setup AppId (설치 여부·버전을 Windows 레지스트리에서 찾을 때 사용)
"""
from __future__ import annotations

from dataclasses import dataclass, field

# 설치 파일은 배포 전용 저장소의 Release 에 올라간다.
# (Nexus 코드는 Nexus 저장소, Readystart Hub 코드는 Readystart_Hub 저장소. 이 파일은 두 저장소에 같이 있으니 바꾸면 양쪽을 맞출 것)
RELEASE_REPO = "readystartwed-admin/Readystart_Releases"
# 예전 버전들이 보던 곳. 배포 저장소에서 못 찾을 때 여기서도 찾는다.
FALLBACK_REPOS = ["readystartwed-admin/Readystart_Hub"]
REPO = RELEASE_REPO


@dataclass(frozen=True)
class Product:
    id: str
    name: str
    code: str               # 앱 타일에 들어가는 두 글자
    tile_bg: str
    tile_fg: str
    summary: str
    desc: str
    tag: str
    asset: str
    appid: str
    exe: str
    category: str = "업무"
    art: str = "art_nexus.jpg"
    icon: str = ""          # 그림 아이콘(있으면 두 글자 타일 대신 사용)
    login_art: str = ""     # 로그인 · 가입 화면 그림 (없으면 art)
    hero_art: str = ""      # 홈 화면 큰 그림 (없으면 art)
    update_art: str = ""    # 업데이트 창 그림 (없으면 art)
    credits: list[str] = field(default_factory=list)


NEXUS = Product(
    id="nexus", name="Nexus", code="Nx", tile_bg="#001f33", tile_fg="#33b5ff",
    summary="모든 업무 데이터의 중심지",
    desc="모든 업무 데이터를 하나의 공간에서 관리하세요.",
    tag="v", asset="Nexus_Setup_v", appid="{7C6B9E21-4F3A-4B8E-9D5C-2A1E6F0B3D47}", exe="Nexus.exe",
    art="art_nexus.jpg", icon="app.png", login_art="art_nexus_login.jpg", hero_art="art_nexus_hero.jpg",
    update_art="art_nexus_update.jpg",
    credits=["BOM 구성", "원자재 단가", "KS / ISO 규격", "업체 리스트", "전자 문서", "계산 양식",
             "구글 캘린더 일정", "온라인 회원 관리", "하나은행 환율 연동", "엑셀 가져오기 · 내보내기",
             "도면(DWG · PDF) 개체 삽입"],
)

HUB = Product(
    id="hub", name="Readystart Hub", code="Rh", tile_bg="#1d0b2e", tile_fg="#ff8a5c",
    summary="모든 앱을 한곳에서",
    desc="Nexus 앱을 설치하고, 업데이트하고, 실행하는 런처입니다.",
    tag="hub-v", asset="ReadystartHub_Setup_v", appid="{3F1D2C88-6B0A-4E5F-A7C1-8D9E2B4F6A10}", exe="ReadystartHub.exe",
    category="시스템", art="art_hub.jpg", icon="hub.png", login_art="art_hub_login.jpg",
    hero_art="art_hub_hero.jpg", update_art="art_hub_4.jpg",
    credits=["앱 설치 · 업데이트 · 실행", "온라인 회원 로그인", "새 버전 알림"],
)

VECTORFLOW = Product(
    id="vectorflow", name="VectorFlow", code="Vf", tile_bg="#2a0606", tile_fg="#e5392f",
    summary="다이캐스팅 충전 · 응고 해석",
    desc="STEP 을 넣고 합금 · 게이트만 정하면 쇳물 충전과 응고 · 수축 기공 위험을 단계별로 확인하세요.",
    tag="vf-v", asset="VectorFlow_Setup_v", appid="{9A4E7C12-5B3D-4F81-A6E2-7C0D9B1F3E58}", exe="VectorFlow.exe",
    category="해석", art="art_vectorflow.jpg", icon="vectorflow.png", login_art="art_vectorflow_flow.jpg",
    hero_art="art_vectorflow_flow.jpg", update_art="art_vectorflow_flow.jpg",
    credits=["충전(유동) 해석", "응고(열 · 냉각) 해석", "미충전 · 공기 갇힘 · 수축 기공 위험", "다이캐스팅 합금 물성표",
             "STEP · IGES 불러오기"],
)

TESTDESK = Product(
    id="testdesk", name="TestDesk", code="Td", tile_bg="#062414", tile_fg="#2fd16b",
    summary="포장 낙하 · IP 방수 신뢰성 시험 해석",
    desc="제품 · 완충재 모델로 낙하 충격을, 조립품 모델로 에어 리크(IP) 시험 조건을 초보자도 단계별로 확인하세요.",
    tag="td-v", asset="TestDesk_Setup_v", appid="{5D2B8F41-7A3C-4E96-B1D8-0F6C2A9E4B73}", exe="TestDesk.exe",
    category="해석", art="art_testdesk.jpg", icon="testdesk.png", login_art="art_testdesk_anim.jpg",
    hero_art="art_testdesk_anim.webp", update_art="art_testdesk_anim.jpg",
    credits=["포장 낙하 시험 (ISTA · KS 높이)", "외박스 자동 생성 · 상자 압축 강도", "완충재 충격 · 제품 응력 판정",
             "IP 방수 에어 리크 (압력 강하법)", "조립품 내부 체적 자동 계산", "STEP · IGES 불러오기"],
)

VECTORMESH = Product(
    id="vectormesh", name="VectorMesh", code="Vm", tile_bg="#06281a", tile_fg="#10b981",
    summary="힘의 벡터를 눈으로 보는 해석",
    desc="정역학 · 동역학(진동 · 충격 · 낙하)을 초보자도 단계별로 해석하세요.",
    tag="vm-v", asset="VectorMesh_Setup_v", appid="{02D4489A-FA8E-4491-AF64-5F5492C9D9B1}", exe="VectorMesh.exe",
    category="해석", art="art_vectormesh.jpg", icon="vectormesh.png", login_art="art_vectormesh_flow.jpg",
    hero_art="art_vectormesh_flow.jpg", update_art="art_vectormesh_flow.jpg",
    credits=["정적 구조 (힘 · 모멘트 · 회전)", "지지 반력 · 힘의 흐름 화살표", "좌굴", "진동(모달)", "주파수 응답",
             "충격 · 과도 응답", "낙하 충격", "역학 계산기 (트러스 · 보 · 기구)", "재질 물성표", "STEP · IGES 불러오기"],
)

AUTOEXPLODE = Product(
    id="autoexplode", name="AutoExplode", code="Ae", tile_bg="#141414", tile_fg="#ffffff",
    summary="어셈블리 자동 분해도 · 분해/조립 애니메이션",
    desc="조립품 파일을 올리면 분해 방향과 순서를 자동으로 찾아 분해도와 분해 · 조립 애니메이션을 만들어 줍니다.",
    tag="ae-v", asset="AutoExplode_Setup_v", appid="{A69D26F5-B616-4267-9E5F-17A14F5A238B}", exe="AutoExplode.exe",
    category="설계", art="art_autoexplode.jpg", icon="autoexplode.png", login_art="art_autoexplode.jpg",
    hero_art="art_autoexplode.jpg", update_art="art_autoexplode.jpg",
    credits=["STEP · IGES · BREP · GLB · OBJ · STL 불러오기", "부품 간섭 검사로 분해 방향 · 순서 자동 계산",
             "분해도 자동 배치", "분해 · 조립 애니메이션", "분해 방향 · 기준 부품 직접 지정", "분해도 PNG · 애니메이션 영상 저장"],
)

APPS = [NEXUS, VECTORFLOW, TESTDESK, VECTORMESH, AUTOEXPLODE]

# Hub 안의 '레디스타트' 탭 (3D 사옥). 앱 목록에는 없고, 회원 관리의 사용 권한 칸으로만 쓴다:
# 관리자가 승인한 회원만 왼쪽 메뉴에 '레디스타트' 가 보인다 (사용자 요청 2026-12-17).
OFFICE = Product(
    id="office", name="레디스타트", code="RS", tile_bg="#1a1a1a", tile_fg="#ff5a5a",
    summary="READY START 사옥 3D", desc="READY START 사옥 3D", tag="", asset="", appid="", exe="",
    category="Hub")
GRANT_APPS = APPS + [OFFICE]      # 회원 관리 표의 앱별 사용 권한 칸   # Hub 의 '앱' 목록 (Hub 자신은 제외)


def by_id(pid: str) -> Product | None:
    for p in APPS + [HUB]:
        if p.id == pid:
            return p
    return None
