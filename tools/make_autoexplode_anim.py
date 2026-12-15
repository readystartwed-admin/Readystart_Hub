"""AutoExplode 설명 애니메이션 (Hub 제품 세부 정보 · 설치 중 화면용).

python tools/make_autoexplode_anim.py
 → assets/art_autoexplode_anim.webp (반복 재생) + assets/art_autoexplode_anim.jpg (정지 그림)

AutoExplode 의 기어박스 분해도(tools/art_render.png)와 같은 부품(받침 · 판 · 볼트 4 · 축 · 와셔)을
등각 투영으로 그려서, 조립 상태 → 부품이 순서대로 빠지며 분해도 → 다시 조립 을 반복한다.
"""
import math
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, SS = 480, 400, 3            # 결과 크기, 슈퍼샘플 배수
S = 0.72 * SS                      # 모형 단위 → 픽셀
CX, CY = W * SS * 0.5, H * SS * 0.83
C30, S30 = math.cos(math.radians(30)), 0.5
BG = (15, 18, 22)


def P(x, y, z):
    return (CX + (x - y) * C30 * S, CY + (x + y) * S30 * S - z * S)


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


def box(d, x0, y0, x1, y1, z0, z1, col, holes=()):
    top = [P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)]
    left = [P(x0, y1, z0), P(x1, y1, z0), P(x1, y1, z1), P(x0, y1, z1)]     # 앞-왼쪽 면 (y = y1)
    right = [P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1), P(x1, y0, z1)]    # 앞-오른쪽 면 (x = x1)
    edge = shade(col, 0.35)
    d.polygon(left, fill=shade(col, 0.72), outline=edge)
    d.polygon(right, fill=shade(col, 0.58), outline=edge)
    d.polygon(top, fill=col, outline=edge)
    for hx, hy, r in holes:
        ell(d, hx, hy, z1, r, shade(col, 0.45), edge)


def ell_box(x, y, z, r):
    cx, cy = P(x, y, z)
    a, b = r * math.sqrt(2) * C30 * S, r * math.sqrt(2) * S30 * S
    return [cx - a, cy - b, cx + a, cy + b]


def ell(d, x, y, z, r, fill, outline=None):
    d.ellipse(ell_box(x, y, z, r), fill=fill, outline=outline, width=SS)


def cyl(d, x, y, z0, z1, r, col):
    if z1 <= z0:
        return
    b0, b1 = ell_box(x, y, z0, r), ell_box(x, y, z1, r)
    edge = shade(col, 0.35)
    d.ellipse(b0, fill=shade(col, 0.6))
    cy0, cy1 = (b0[1] + b0[3]) / 2, (b1[1] + b1[3]) / 2
    # 몸통: 왼쪽 밝고 오른쪽 어두운 세로 띠
    n = 14
    for i in range(n):
        xa = b0[0] + (b0[2] - b0[0]) * i / n
        xb = b0[0] + (b0[2] - b0[0]) * (i + 1) / n
        t = i / (n - 1)
        f = 0.95 - 0.45 * t + 0.15 * math.sin(t * math.pi)
        d.rectangle([xa, cy1, xb + 1, cy0], fill=shade(col, f))
    d.line([b0[0], cy1, b0[0], cy0], fill=edge, width=SS)
    d.line([b0[2], cy1, b0[2], cy0], fill=edge, width=SS)
    d.ellipse(b1, fill=shade(col, 1.08), outline=edge, width=SS)


def ring(d, x, y, z0, z1, r, ri, col):
    cyl(d, x, y, z0, z1, r, col)
    d.ellipse(ell_box(x, y, z1, ri), fill=shade(col, 0.55), outline=shade(col, 0.35), width=SS)


def bolt(d, x, y, z0, col, clip=None):
    """z0 = 머리 아랫면. 나사부는 z0-56 ~ z0, 머리는 z0 ~ z0+10. clip 아래는 안 그림(구멍 속)."""
    zs = z0 - 56 if clip is None else max(z0 - 56, clip)
    cyl(d, x, y, zs, z0, 5, col)
    cyl(d, x, y, z0, z0 + 10, 9, shade(col, 1.1))


def dashed(d, a, b, col):
    (x0, y0), (x1, y1) = a, b
    L = math.hypot(x1 - x0, y1 - y0)
    if L < 4 * SS:
        return
    n = int(L / (7 * SS))
    for i in range(0, n, 2):
        t0, t1 = i / n, min(1, (i + 1) / n)
        d.line([x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0, x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1],
               fill=col, width=SS)


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


BOLTS = [(-55, -55), (55, -55), (-55, 55), (55, 55)]     # 뒤 → 앞 순서로 그림
GREY, BLUE, DARK, STEEL, COPPER = (150, 156, 164), (96, 150, 196), (92, 94, 98), (186, 190, 196), (196, 122, 100)


def frame(k):
    """k = 0..1 분해 진행 (0 = 조립, 1 = 분해도). 부품마다 순서대로 빠진다 (와셔 → 축 → 볼트 → 판)."""
    def part(i, n=4, overlap=0.35):
        span = 1 / (n - (n - 1) * overlap)
        st = i * span * (1 - overlap)
        return ease((k - st) / span)
    ew, es, eb, ep = part(0), part(1), part(2), part(3)
    img = Image.new("RGB", (W * SS, H * SS), BG)
    d = ImageDraw.Draw(img)
    # 바탕 격자 + 아래쪽 은은한 주황 빛
    glow = Image.new("RGB", img.size, BG)
    gd = ImageDraw.Draw(glow)
    for i in range(40, 0, -1):
        f = (1 - i / 40) ** 2
        c = tuple(int(BG[j] + f * v) for j, v in enumerate((70, 34, 10)))
        rx, ry = W * SS * 0.48 * i / 40, H * SS * 0.30 * i / 40
        gd.ellipse([CX - rx, H * SS * 0.72 - ry, CX + rx, H * SS * 0.72 + ry], fill=c)
    img.paste(glow)
    for gx in range(0, W * SS, 30 * SS):
        d.line([gx, 0, gx, H * SS], fill=(22, 26, 31), width=1)
    for gy in range(0, H * SS, 30 * SS):
        d.line([0, gy, W * SS, gy], fill=(22, 26, 31), width=1)

    zp = 40 + 55 * ep                      # 판 아랫면
    zb = zp + 16 + 80 * eb                 # 볼트 머리 아랫면
    zs = 22 + 100 * es                     # 축 아랫면 (조립: 받침 구멍 속)
    zw = 56 + 236 * ew                     # 와셔 아랫면 (맨 먼저 축 위로 빠짐)
    line = (120, 132, 150)
    # 궤적선 (원래 자리에서 지금 자리까지)
    for bx, by in BOLTS:
        dashed(d, P(bx, by, 56), P(bx, by, zb - 56), line)
    dashed(d, P(0, 0, 56), P(0, 0, zs), line)
    box(d, -80, -80, 80, 80, 0, 40, GREY, holes=[(0, 0, 22)] + [(bx, by, 6) for bx, by in BOLTS])
    box(d, -75, -75, 75, 75, zp, zp + 16, BLUE, holes=[(0, 0, 16)] + [(bx, by, 6) for bx, by in BOLTS])
    top = zp + 16
    back = [b for b in BOLTS if b[0] + b[1] <= 0]
    front = [b for b in BOLTS if b[0] + b[1] > 0]
    for bx, by in back:
        bolt(d, bx, by, zb, DARK, clip=top)
    washer_first = zw < zs + 150
    if washer_first:
        ring(d, 0, 0, zw, zw + 10, 30, 15, COPPER)
    cyl(d, 0, 0, max(zs, top if es < 0.98 else zs), zs + 150, 14, STEEL)
    if not washer_first:
        ring(d, 0, 0, zw, zw + 10, 30, 15, COPPER)
    for bx, by in front:
        bolt(d, bx, by, zb, DARK, clip=top)
    return img.resize((W, H), Image.LANCZOS)


def caption(img, txt, sub):
    d = ImageDraw.Draw(img)
    try:
        f = ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 15)
        fs = ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 11)
    except OSError:
        f = fs = ImageFont.load_default()
    # 가운데 정렬 (추천 배너처럼 양옆이 잘려도 글이 보이게)
    d.text((W / 2, 16), txt, font=f, fill=(236, 238, 242), anchor="mt")
    d.text((W / 2, 38), sub, font=fs, fill=(150, 158, 170), anchor="mt")
    return img


def main():
    frames, durs = [], []
    fps = 20
    seq = ([(0.0, "조립 상태", "STEP · IGES · GLB 조립품을 올리면")] * 10
           + [(i / 39, "분해 순서 자동 계산", "간섭 검사로 빠질 방향과 순서를 찾습니다") for i in range(40)]
           + [(1.0, "분해도 완성", "궤적선과 함께 겹치지 않게 펼칩니다")] * 22
           + [(1 - i / 29, "조립 애니메이션", "분해의 역순으로 다시 조립합니다") for i in range(30)])
    for k, t, s in seq:
        frames.append(caption(frame(k), t, s))
        durs.append(1000 // fps)
    out = os.path.join(ROOT, "assets", "art_autoexplode_anim.webp")
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=durs, loop=0, quality=80, method=6)
    frames[60].convert("RGB").save(os.path.join(ROOT, "assets", "art_autoexplode_anim.jpg"), quality=88)
    print(out, len(frames), os.path.getsize(out))


if __name__ == "__main__":
    main()
