"""설계 검토 손계산 (ANSYS Mechanical 기본 기능에 없거나 따로 사야 하는 것들).

- 볼트 체결: VDI 2230 1부를 단순화한 계산 (토크 → 축력 → 응력 → 이용률, 분리 여부)
- 피로: 수정 Goodman 선도 + 재질에서 피로한도 자동 추정 (Shigley 방법)
- 베어링 수명: ISO 281 기본 정격 수명 L10
- 좌굴: Euler · Johnson 기둥 공식

모든 함수는 (값 dict, 쉬운 설명 줄 목록) 을 돌려준다. 손계산은 '대략 맞는지' 확인하는 용도이며,
중요한 부품은 규격 원문(VDI 2230, ISO 281 등)과 제조사 카탈로그로 다시 확인해야 한다.
"""
from __future__ import annotations

import math

# 미터 보통 나사: 호칭 → (피치 P mm, 유효 단면적 As mm²)  (ISO 898-1 표)
METRIC = {
    "M3": (0.5, 5.03), "M4": (0.7, 8.78), "M5": (0.8, 14.2), "M6": (1.0, 20.1), "M8": (1.25, 36.6),
    "M10": (1.5, 58.0), "M12": (1.75, 84.3), "M14": (2.0, 115), "M16": (2.0, 157), "M20": (2.5, 245),
    "M24": (3.0, 353), "M30": (3.5, 561),
}
# 강도 구분 → (인장강도 Rm, 항복(0.2% 내력) Rp0.2) MPa  (ISO 898-1, d ≤ 16 기준 대표값)
BOLT_CLASS = {"4.6": (400, 240), "5.6": (500, 300), "8.8": (800, 640), "10.9": (1000, 900), "12.9": (1200, 1080),
              "A2-70 (STS)": (700, 450)}


def verdict(n: float, good=1.5, ok=1.0) -> str:
    if n >= good:
        return "안전"
    if n >= ok:
        return "주의"
    return "위험"


def bolt(size="M8", grade="8.8", torque_Nm=25.0, mu_thread=0.12, mu_head=0.12, axial_N=0.0, phi=0.2):
    P, As = METRIC[size]
    d = float(size[1:])
    d2 = d - 0.6495 * P
    d3 = d - 1.2269 * P
    ds = (d2 + d3) / 2
    Dkm = 1.3 * d                                          # 머리 마찰 유효 지름 (대략)
    Rm, Rp = BOLT_CLASS[grade]
    T = torque_Nm * 1000.0                                 # N·mm
    k_thread = 0.16 * P + 0.58 * d2 * mu_thread
    k_head = Dkm / 2 * mu_head
    FM = T / (k_thread + k_head)                           # 체결 축력 N
    sig = FM / As
    tau = FM * k_thread / (math.pi * ds ** 3 / 16)
    sig_red = math.sqrt(sig ** 2 + 3 * (0.5 * tau) ** 2)   # VDI 2230: 비틀림 50% 만 남는다고 봄
    use = sig_red / Rp
    # 90% 이용률이 되는 토크
    s_per_F = math.sqrt((1 / As) ** 2 + 3 * (0.5 * k_thread / (math.pi * ds ** 3 / 16)) ** 2)
    F90 = 0.9 * Rp / s_per_F
    T90 = F90 * (k_thread + k_head) / 1000.0
    FS = FM + phi * axial_N                                # 사용 중 볼트 힘
    sig_s = FS / As
    n_bolt = Rp / math.sqrt(sig_s ** 2 + 3 * (0.5 * tau) ** 2)
    clamp_left = FM - (1 - phi) * axial_N                  # 남는 조임력 (0 이하이면 벌어짐)
    res = {"preload_N": FM, "stress_MPa": sig, "torsion_MPa": tau, "equiv_MPa": sig_red, "utilization": use,
           "torque_90_Nm": T90, "service_force_N": FS, "safety": n_bolt, "clamp_left_N": clamp_left}
    lines = [
        f"{size} {grade} 볼트를 {torque_Nm:g} N·m 로 조이면 약 {FM / 1000:.1f} kN 의 힘으로 부품을 눌러 줍니다.",
        f"이때 볼트 응력은 {sig_red:.0f} MPa 로, 볼트 항복강도 {Rp} MPa 의 {use * 100:.0f}% 입니다."
        + (" (보통 60~90% 를 권장)" if 0.6 <= use <= 0.9 else
           " → 너무 약하게 조였어요. 풀리기 쉬워요." if use < 0.6 else " → 너무 세게 조였어요. 볼트가 늘어날 수 있어요."),
        f"이 볼트에 권장하는 최대 토크(항복의 90%)는 약 {T90:.1f} N·m 입니다. (마찰계수 {mu_thread:g} 기준)",
    ]
    if axial_N:
        lines.append(f"바깥 힘 {axial_N:g} N 이 걸리면 볼트 힘은 {FS / 1000:.1f} kN, 안전율 {n_bolt:.2f} ({verdict(n_bolt, 1.2)}).")
        lines.append("접합면이 벌어지지 않아요." if clamp_left > 0 else
                     "⚠ 바깥 힘이 조임력보다 커서 접합면이 벌어집니다. 더 큰 볼트나 더 많은 볼트가 필요해요.")
    lines.append("※ 마찰계수(윤활 상태)에 따라 같은 토크라도 축력이 ±30% 바뀝니다.")
    return res, lines


SURFACE = {"연마": (1.58, -0.085), "기계 가공 · 냉간 인발": (4.51, -0.265), "열간 압연": (57.7, -0.718),
           "단조 그대로": (272.0, -0.995)}


def endurance_limit(Su: float, surface="기계 가공 · 냉간 인발", size_factor=0.85, reliability=0.897,
                    material="steel"):
    """피로한도 Se (MPa) 추정 — Shigley: Se = ka·kb·ke·Se'  (Se' = 0.5 Su, 최대 700)"""
    if material == "aluminum":
        se1 = 0.4 * Su if Su < 336 else 130          # 5×10⁸ 회 기준 피로 강도 (알루미늄은 피로한도 없음)
    else:
        se1 = 0.5 * Su if Su <= 1400 else 700
    a, b = SURFACE[surface]
    ka = min(1.0, a * Su ** b)
    return ka * size_factor * reliability * se1, ka


def fatigue(s_max: float, s_min: float, Su: float, Sy: float | None, surface="기계 가공 · 냉간 인발",
            material="steel"):
    sa = abs(s_max - s_min) / 2
    sm = (s_max + s_min) / 2
    Se, ka = endurance_limit(Su, surface, material=material)
    if sm >= 0:
        inv = sa / Se + sm / Su
        n = 1 / inv if inv > 0 else float("inf")
    else:
        n = Se / sa if sa > 0 else float("inf")      # 압축 평균 응력은 보수적으로 무시
    ny = (Sy / (sa + abs(sm))) if Sy else None
    # 수명 추정 (n < 1 일 때): 1000 회에 0.9Su, 10⁶ 회에 Se 를 잇는 S-N 직선 (Basquin)
    life = None
    if n < 1 and sa > 0:
        sar = sa / (1 - sm / Su) if sm < Su else float("inf")
        f = 0.9
        a = (f * Su) ** 2 / Se
        b = -math.log10(f * Su / Se) / 3
        life = (sar / a) ** (1 / b) if sar < f * Su else 1e3
    res = {"amplitude": sa, "mean": sm, "Se": Se, "ka": ka, "safety": n, "yield_safety": ny, "life": life}
    kind = "양진(+/- 반복)" if abs(sm) < 1e-9 else "편진(0 → 최대 반복)" if abs(s_min) < 1e-9 else "반복"
    lines = [
        f"{kind} 하중: 응력이 {s_min:.0f} ~ {s_max:.0f} MPa 사이를 오갑니다. (진폭 {sa:.0f}, 평균 {sm:.0f} MPa)",
        f"이 재질 · 표면에서 '무한히 반복해도 견디는' 응력(피로한도)은 약 {Se:.0f} MPa 로 추정됩니다."
        + (" (알루미늄은 피로한도가 없어 5억 회 기준)" if material == "aluminum" else ""),
        f"피로 안전율(Goodman) = {n:.2f} → {verdict(n, 1.5)}" + (
            " : 사실상 무한 수명을 기대할 수 있어요." if n >= 1 else ""),
    ]
    if life:
        lines.append(f"⚠ 피로한도를 넘습니다. 대략 {life:,.0f} 회 반복하면 균열이 생길 수 있어요.")
    if ny is not None and ny < 1:
        lines.append("⚠ 한 번만 걸려도 항복(영구 변형)하는 수준입니다.")
    lines.append("※ 구멍 · 홈 · 용접부는 응력 집중 때문에 실제 피로 수명이 훨씬 짧을 수 있어요.")
    return res, lines


def bearing(C_kN: float, Fr_N: float, Fa_N: float = 0.0, rpm: float = 1000, kind="볼 베어링", C0_kN: float | None = None):
    p = 3.0 if kind == "볼 베어링" else 10 / 3
    if Fa_N and Fr_N and C0_kN and kind == "볼 베어링":
        # 깊은 홈 볼 베어링, 보통 틈새 (ISO 281 표, f0 ≈ 14 로 가정)
        x = 14.0 * Fa_N / (C0_kN * 1000)
        tbl = [(0.172, 0.19, 2.30), (0.345, 0.22, 1.99), (0.689, 0.26, 1.71), (1.03, 0.28, 1.55), (1.38, 0.30, 1.45),
               (2.07, 0.34, 1.31), (3.45, 0.38, 1.15), (5.17, 0.42, 1.04), (6.89, 0.44, 1.00)]
        xs = [t[0] for t in tbl]
        x = min(max(x, xs[0]), xs[-1])
        i = max(j for j in range(len(tbl)) if xs[j] <= x)
        j = min(i + 1, len(tbl) - 1)
        f = 0 if i == j else (x - xs[i]) / (xs[j] - xs[i])
        e = tbl[i][1] + f * (tbl[j][1] - tbl[i][1])
        Y = tbl[i][2] + f * (tbl[j][2] - tbl[i][2])
        P = Fr_N if Fa_N / Fr_N <= e else 0.56 * Fr_N + Y * Fa_N
    else:
        P = Fr_N + (1.5 * Fa_N if Fa_N else 0)             # 축 하중 정보가 부족할 때 보수적 근사
    L10 = (C_kN * 1000 / P) ** p                          # 백만 회전
    hours = L10 * 1e6 / (60 * rpm) if rpm else float("inf")
    res = {"P_N": P, "L10_Mrev": L10, "hours": hours}
    lines = [
        f"베어링에 걸리는 등가 하중은 약 {P:,.0f} N 입니다.",
        f"기본 정격 수명 L10 = {L10:,.0f} 백만 회전, {rpm:g} rpm 에서 약 {hours:,.0f} 시간입니다.",
        "L10 은 같은 베어링 100개 중 90개가 이 시간 이상 버틴다는 뜻이에요.",
        "참고: 일반 기계 20,000 시간, 24시간 가동 설비 40,000 시간 이상을 흔히 목표로 합니다.",
    ]
    return res, lines


SECTIONS = {"원형 봉": ("d",), "사각 봉": ("b", "h"), "원형 관": ("D", "d"), "사각 관": ("B", "t")}
END_K = {"양쪽 핀(회전 자유)": 1.0, "한쪽 고정 · 한쪽 자유": 2.0, "한쪽 고정 · 한쪽 핀": 0.7, "양쪽 고정": 0.5}


def section_props(shape, dims):
    if shape == "원형 봉":
        d = dims["d"]
        return math.pi * d ** 2 / 4, math.pi * d ** 4 / 64
    if shape == "사각 봉":
        b, h = dims["b"], dims["h"]
        return b * h, min(b * h ** 3, h * b ** 3) / 12
    if shape == "원형 관":
        D, d = dims["D"], dims["d"]
        return math.pi * (D ** 2 - d ** 2) / 4, math.pi * (D ** 4 - d ** 4) / 64
    if shape == "사각 관":
        B, t = dims["B"], dims["t"]
        bi = B - 2 * t
        return B ** 2 - bi ** 2, (B ** 4 - bi ** 4) / 12
    raise ValueError(shape)


def buckling(load_N: float, length: float, ends: str, shape: str, dims: dict, E_GPa: float, Sy: float):
    A, I = section_props(shape, dims)
    E = E_GPa * 1000
    K = END_K[ends]
    r = math.sqrt(I / A)
    lam = K * length / r
    Cc = math.sqrt(2 * math.pi ** 2 * E / Sy)
    if lam >= Cc:
        Pcr, how = math.pi ** 2 * E * I / (K * length) ** 2, "Euler (가늘고 긴 기둥)"
    else:
        Pcr, how = A * Sy * (1 - Sy * lam ** 2 / (4 * math.pi ** 2 * E)), "Johnson (짧은 기둥)"
    n = Pcr / load_N if load_N else float("inf")
    res = {"A": A, "I": I, "slenderness": lam, "Cc": Cc, "Pcr_N": Pcr, "safety": n, "method": how}
    lines = [
        f"세장비(가늘기) = {lam:.0f}  (기준 {Cc:.0f} 보다 {'크면 갑자기 휘어 꺾이는 좌굴' if lam >= Cc else '작아서 눌려 찌그러지는 쪽'}에 가까움)",
        f"이 기둥이 버틸 수 있는 최대 압축 하중은 약 {Pcr / 1000:,.1f} kN 입니다. ({how})",
        f"좌굴 안전율 = {n:.2f} → {verdict(n, 3.0, 1.5)}  (좌굴은 갑자기 일어나서 보통 3 이상 권장)",
    ]
    return res, lines
