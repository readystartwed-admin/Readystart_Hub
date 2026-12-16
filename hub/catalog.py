"""Hub 화면에만 쓰는 앱 소개 내용 (제품 세부 정보 · 학습 카드 · 추천 배너).

app/products.py 는 Nexus 저장소와 같이 쓰는 파일이라 건드리지 않고, Hub 전용 내용은 여기에 둔다.
그림은 모두 Readystart 아트워크(assets/art_*.jpg)만 쓴다.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field

IS_MAC = sys.platform == "darwin"
OS_NAME = "Mac" if IS_MAC else "Windows"
PLATFORM = "macOS 12 이상 (Apple 실리콘 · Intel)" if IS_MAC else "Windows 10 / 11 (64비트)"


@dataclass(frozen=True)
class Info:
    long_desc: str
    uses: list[tuple[str, str]]                 # 주요 용도: (제목, 설명)
    learn: list[tuple[str, str, str]]           # 학습 카드: (제목, 보조 글, 그림)
    banner: tuple[str, str, str]                # 추천 배너: (문구, 버튼, 그림)
    languages: str = "한국어"
    platform: str = PLATFORM
    quick: list[tuple[str, str]] = field(default_factory=list)   # 빠른 작업: (아이콘, 이름)
    # 움직이는 추천 배너: (그림 띠, 장 수, 초당 장 수). 그림 띠 = 같은 크기 장면을 위에서 아래로 이어 붙인 jpg
    banner_anim: tuple[str, int, int] | None = None
    # 앱 카드 · 세부 정보 머리글 (사용자 문구, 2026-12-15): 한글 분류 / 영문 분류 / 한 줄 설명
    ko: str = ""
    en: str = ""
    short: str = ""
    # 설명 애니메이션: 움직이는 WebP 이름, 또는 (그림 띠 jpg, 장 수, 초당 장 수). 세부 정보 큰 그림 · 설치 중 화면에 쓴다
    anim: str | tuple[str, int, int] | None = None


INFO = {
    "nexus": Info(
        ko="통합 문서 및 데이터 관리", en="Document & Data Management",
        short="프로젝트와 업무에 필요한 문서 및 데이터를 하나의 공간에서 체계적으로 관리하고 편리하게 활용할 수 있습니다.",
        anim=("art_nexus_anim.jpg", 80, 10),
        long_desc=("Nexus 는 BOM 구성, 원자재 단가, KS / ISO 규격, 업체 리스트, 전자 문서와 계산 양식까지 "
                   "모든 업무 데이터를 하나의 공간에서 관리하는 데스크탑 앱입니다. 엑셀 가져오기 · 내보내기와 "
                   "도면(DWG · PDF) 개체 삽입, 하나은행 환율 연동, 구글 캘린더 일정까지 한 화면에서 다룹니다."),
        uses=[
            ("BOM 을 한 화면에서 구성하고 관리", "부품 · 조립품을 계층으로 정리하고 단가와 수량을 바로 계산합니다. "
             "작업 기록이 남아 언제든 이전 상태로 되돌릴 수 있습니다."),
            ("원자재 단가와 환율", "원자재 단가표와 하나은행 환율을 연동해 견적을 최신 값으로 유지합니다."),
            ("규격 · 업체 · 문서", "KS / ISO 규격, 업체 리스트, 전자 문서를 한곳에서 찾아봅니다."),
            ("엑셀과 도면", "엑셀로 가져오고 내보내며, DWG · PDF 도면을 개체로 삽입합니다."),
        ],
        learn=[
            ("BOM 구성 시작하기", "기능 소개 · 3분", "art_nexus_hero.jpg"),
            ("원자재 단가와 환율 연동", "기능 소개 · 4분", "art_nexus_login.jpg"),
            ("엑셀 가져오기 · 내보내기", "기능 소개 · 2분", "art_nexus_update.jpg"),
            ("도면(DWG · PDF) 개체 삽입", "기능 소개 · 3분", "art_nexus.jpg"),
        ],
        banner=("Nexus 에서 모든 업무 데이터를 하나의 공간에 모아 보세요.", "시작하기", "art_nexus_login.jpg"),
        banner_anim=("art_nexus_anim.jpg", 80, 10),   # Nexus 저장소 tools/make_nexus_anim.py --hub 로 만든 그림 (8초 반복)
        quick=[("layers", "새 BOM 만들기"), ("import", "엑셀 가져오기"), ("rate", "환율 확인"), ("calendar", "일정 보기")],
    ),
    "vectorflow": Info(
        ko="금형 유동 해석", en="Mold Flow Simulation",
        short="금형 내부의 소재 흐름과 온도 변화를 시뮬레이션하고, 열이 전달되는 과정과 냉각 상태를 분석하여 효율적인 금형 설계를 지원합니다.",
        anim="anim_vectorflow.webp",
        long_desc=("VectorFlow 는 다이캐스팅 제품의 STEP 을 넣고 합금 · 게이트만 정하면 쇳물이 채워지는 과정(충전)과 "
                   "식어서 굳는 과정(응고)을 초보자도 단계별로 해석할 수 있는 데스크탑 앱입니다. "
                   "ALDC12 · ALDC12.1 등 다이캐스팅 합금 물성표와 결함 위험(미충전 · 공기 갇힘 · 수축 기공) 설명을 함께 제공합니다."),
        uses=[
            ("충전(유동) 해석", "게이트에서 쇳물이 채워지는 순서 · 시간과 흐르며 식는 온도를 재생해서 봅니다."),
            ("응고(열 · 냉각) 해석", "금형에서 식는 과정과 곳곳의 응고 시간, 게이트가 굳는 시각을 확인합니다."),
            ("결함 위험 미리 보기", "미충전 · 탕경, 공기 갇힘 · 합류선, 수축 기공(고립 열점) 위치를 색으로 짚어 줍니다."),
            ("합금 물성표", "ALDC12 · ALDC12.1 · AZ91D 등을 고르면 권장 주입 · 금형 온도까지 자동으로 들어갑니다."),
        ],
        learn=[
            # 그림은 '주요 용도' 항목 순서대로 (사용자 작품 Design_25 / 23 / 21 / 20)
            ("충전 해석 시작하기", "기능 소개 · 4분", "art_vf_use_1.jpg"),
            ("응고 · 냉각 해석", "기능 소개 · 3분", "art_vf_use_2.jpg"),
            ("STEP 불러오기와 게이트 정하기", "기능 소개 · 2분", "art_vf_use_3.jpg"),
            ("수축 기공 위험 읽는 법", "기능 소개 · 3분", "art_vf_use_4.jpg"),
        ],
        banner=("VectorFlow 로 다이캐스팅 충전 · 응고를 미리 확인해 보세요.", "시작하기", "anim_vectorflow.webp"),
    ),
    "testdesk": Info(
        ko="신뢰성 시험 해석", en="Reliability Test Simulation",
        short="제품의 신뢰성 시험을 시뮬레이션하여 다양한 시험 조건에서 제품의 성능과 안정성을 확인하고 설계 개선을 지원합니다.",
        anim="art_testdesk_anim.webp",
        long_desc=("TestDesk 는 포장 낙하 시험과 IP 방수(에어 리크) 시험을 실제 시험 전에 미리 해석해 보는 데스크탑 앱입니다. "
                   "제품 · 완충재 3D 모델을 불러오면 외박스는 재질과 크기로 자동으로 만들고, 낙하 애니메이션과 함께 "
                   "제품이 받는 충격과 합격 여부를 보여 줍니다. 조립품을 불러오면 내부 체적을 자동 계산해 압력 강하 시험 조건을 정합니다."),
        uses=[
            ("포장 낙하 시험", "낙하 자세와 높이(ISTA · KS)를 고르고 해석 시작을 누르면 충격(G) · 완충재 눌림 · 제품 응력을 확인합니다."),
            ("외박스 자동 생성", "골판지 종류와 원지 등급만 고르면 상자를 만들고 압축 강도와 적재 단수를 계산합니다."),
            ("IP 방수 에어 리크", "조립품 내부 체적을 자동으로 구하고 허용 누설량 · 판정 압력 강하 · 권장 시간을 알려 줍니다."),
            ("단계별 안내", "역학 지식이 없어도 단계 가이드와 기본값, 예제로 바로 시작합니다."),
        ],
        learn=[
            ("포장 낙하 시험 시작하기", "기능 소개 · 4분", "art_testdesk_anim.jpg"),
            ("외박스와 완충재 고르기", "기능 소개 · 3분", "art_testdesk.jpg"),
            ("에어 리크로 IP67 확인하기", "기능 소개 · 3분", "art_testdesk.jpg"),
            ("결과 읽는 법", "기능 소개 · 2분", "art_testdesk.jpg"),
        ],
        # 움직이는 그림 (낙하 시험기 애니메이션, TestDesk tools/make_testdesk_anim.py 로 만듦)
        banner=("TestDesk 로 시험 전에 낙하 · 방수 결과를 미리 확인해 보세요.", "시작하기", "art_testdesk_anim.webp"),
    ),
    "vectormesh": Info(
        ko="구조 및 동역학 해석", en="Static & Dynamic Analysis",
        short="제품에 가해지는 힘과 움직임에 따른 응력, 변형 및 진동을 분석하여 제품의 구조적 안정성과 내구성을 검토합니다.",
        anim=("art_vectormesh_anim.jpg", 48, 16),
        long_desc=("VectorMesh 는 힘의 벡터(정역학 · 동역학)를 초보자도 단계별로 해석하는 데스크탑 앱입니다. 정적 구조 · 좌굴 · 진동 · "
                   "주파수 응답 · 충격 · 낙하를 다루고, 지지 반력과 힘의 흐름을 화살표로 보여 줍니다. 3D 모델 없이 트러스 · 보 · "
                   "기구를 바로 계산하는 역학 계산기도 함께 제공합니다."),
        uses=[
            ("정적 구조 · 좌굴", "힘 · 모멘트 · 회전 하중에서 응력 · 안전율과 지지 반력을 보고, 몇 배 하중에서 무너지는지 확인합니다."),
            ("진동 · 주파수 응답", "고유진동수와 진동수별 진폭 그래프로 공진 위험을 찾습니다."),
            ("충격 · 낙하", "갑자기 걸리는 힘과 떨어뜨렸을 때의 충격을 시간에 따라 계산합니다."),
            ("역학 계산기", "힘 합성 · 트러스 부재력 · 보 굽힘 모멘트 선도 · 슬라이더-크랭크를 숫자만 넣어 바로 봅니다."),
        ],
        learn=[
            ("정적 구조와 지지 반력", "기능 소개 · 4분", "art_vectormesh_flow.jpg"),
            ("주파수 응답으로 공진 찾기", "기능 소개 · 3분", "art_vectormesh.jpg"),
            ("낙하 충격 해 보기", "기능 소개 · 3분", "art_vectormesh_flow.jpg"),
            ("역학 계산기: 트러스 · 보", "기능 소개 · 3분", "art_vectormesh.jpg"),
        ],
        banner=("VectorMesh 로 힘의 벡터를 눈으로 해석해 보세요.", "시작하기", "art_vectormesh_flow.jpg"),
        banner_anim=("art_vectormesh_anim.jpg", 48, 16),   # VectorMesh 저장소 tools/make_vectormesh_anim.py 로 만든 그림
    ),
    "autoexplode": Info(
        ko="조립 및 분해도 자동 생성", en="Assembly & Exploded View Automation",
        short="3D 조립 모델을 기반으로 부품의 조립 및 분해 과정을 자동으로 구성하여 조립도와 분해도를 쉽고 빠르게 생성합니다.",
        anim="art_autoexplode_anim.webp",
        long_desc=("AutoExplode 는 조립품(어셈블리) 파일을 올리면 분해도를 자동으로 만들어 주는 데스크탑 앱입니다. "
                   "부품끼리 부딪히는지 검사해서 빠질 수 있는 방향과 순서를 찾고, 분해도와 분해 · 조립 애니메이션을 바로 보여 줍니다. "
                   "STEP · IGES · BREP · GLB · OBJ · STL 파일을 열 수 있고, 분해도 PNG 와 애니메이션 영상으로 저장합니다."),
        uses=[
            ("분해도 자동 생성", "어셈블리를 올리면 부품을 겹치지 않게 펼쳐 놓고, 원래 자리에서 이어지는 궤적선을 그립니다."),
            ("분해 · 조립 순서", "간섭 검사로 먼저 빠져야 하는 부품을 찾아 분해 순서를 정하고, 조립은 그 역순으로 보여 줍니다."),
            ("분해 · 조립 애니메이션", "부품을 하나씩(같은 볼트는 함께) 또는 단계별로 움직이고, 단계 자막과 속도 · 반복을 지원합니다."),
            ("직접 고치기와 저장", "분해 방향 · 기준 부품 · 간격을 바꾸면 바로 다시 계산하고, PNG · 영상으로 저장합니다."),
        ],
        learn=[
            ("STEP 올리고 분해도 보기", "기능 소개 · 2분", "art_autoexplode.jpg"),
            ("분해 · 조립 애니메이션", "기능 소개 · 2분", "art_autoexplode.jpg"),
            ("분해 방향 직접 바꾸기", "기능 소개 · 2분", "art_autoexplode.jpg"),
            ("작업 지시서용 영상 저장", "기능 소개 · 2분", "art_autoexplode.jpg"),
        ],
        banner=("AutoExplode 로 어셈블리 분해도와 조립 애니메이션을 자동으로 만들어 보세요.", "시작하기", "art_autoexplode_anim.webp"),
    ),
}

def desc_of(p) -> str:
    """앱 한 줄 설명 (사용자 문구가 있으면 그것, 없으면 app/products.py 설명)."""
    i = INFO.get(p.id)
    from .dashlang import T
    return T(i.short) if i and i.short else T(p.desc)


# 가로 배너 그림 (사용자 작품 W_Design_02/04/05/06, 1200 x 350). 넓은 영역에는 세로 그림 대신 이것을 쓴다.
HOME_BANNER = "banner_01.jpg"                       # 홈 '추천 항목' 맨 위 (W_Design_01, 홈 배너는 이것 하나)
DETAIL_BANNER = {"nexus": "banner_05.jpg", "vectorflow": "banner_06.jpg"}   # 제품 세부 정보 큰 그림
BANNERS = ["banner_01.jpg", "banner_04.jpg", "banner_05.jpg", "banner_06.jpg"]

# 앱 화면 아래 'Readystart 갤러리' (사용자 작품). (그림, 제목)
GALLERY = [("art_hub_login.jpg", "Sticky Notes"), ("art_hub_hero.jpg", "On the Way"),
           ("art_hub_4.jpg", "Red Scarf"), ("art_nexus_hero.jpg", "Garden"), ("art_nexus_update.jpg", "Black Cat")]

# 도움말 (설치 프로그램 · Hub 공통). (질문, 답)
FAQ = [
    ("Readystart Hub 는 무엇인가요?",
     "Readystart Hub는 Readystart에서 개발한 앱을 한곳에서 설치하고, 항상 최신 버전으로 유지하며 바로 실행할 수 있는 데스크톱 앱입니다."),
    ("내 계정에 대해 질문이 있습니다.",
     "Readystart Hub 계정은 가입 신청 후 관리자 승인을 거쳐 사용할 수 있습니다. 비밀번호는 Hub 앱 오른쪽 상단에서 변경할 수 있습니다."),
    ("앱이 '관리자 승인 필요'로 표시됩니다.",
     "관리자가 회원마다 사용할 수 있는 앱을 정합니다. 앱 카드의 [승인 요청] 을 누르면 관리자에게 요청이 전달되고, "
     "관리자가 승인하면 다시 로그인하지 않아도 잠시 뒤 바로 설치 · 실행할 수 있습니다."),
    ("나중에 내 앱을 어디에서 다운로드할 수 있습니까?",
     "Readystart Hub 의 '앱' 화면에서 언제든 설치 · 업데이트 · 제거할 수 있습니다."),
    ("업데이트하면 작업 데이터가 지워지나요?",
     "아니요. 앱을 업데이트하거나 다시 설치해도 BOM 등 작업 데이터는 그대로 유지됩니다."),
    ("두 번째 컴퓨터에도 설치할 수 있나요?",
     "네. 다른 컴퓨터에 Readystart Hub 를 설치하고 같은 계정으로 로그인하면 승인된 앱을 설치할 수 있습니다."),
]
