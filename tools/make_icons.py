"""사용자가 준 앱 아이콘 그림으로 assets/app.png·app.ico (Nexus), hub.png·hub.ico (Readystart Hub) 를 만든다.

python tools/make_icons.py <Nexus_ico.png> <ReadystartHub_ico.png>
가장자리의 흰 테두리가 비치지 않게 둥근 사각형 모양으로 살짝 안쪽을 깎는다.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZES = [(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64), (128, 128), (256, 256)]


def clean(path, radius):
    im = Image.open(path).convert("RGBA")
    w, h = im.size
    s = max(w, h)
    sq = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    sq.paste(im, ((s - w) // 2, (s - h) // 2))
    k = 4   # 4배로 그려서 부드러운 가장자리
    m = Image.new("L", (s * k // 4, s * k // 4), 0)
    inset = s * 0.006
    ImageDraw.Draw(m).rounded_rectangle(
        [inset, inset, s - inset, s - inset], radius=s * radius, fill=255)
    m = m.filter(ImageFilter.GaussianBlur(1.2))
    a = Image.composite(sq.split()[3], Image.new("L", sq.size, 0), m)
    sq.putalpha(a)
    return sq


def save(img, name):
    big = img.resize((512, 512), Image.LANCZOS)
    big.save(os.path.join(ROOT, "assets", f"{name}.png"))
    # 작은 크기는 BMP 방식으로 저장 (작업 표시줄·탐색기에서 PNG 방식 아이콘이 안 보이는 경우가 있음)
    img.resize((256, 256), Image.LANCZOS).save(os.path.join(ROOT, "assets", f"{name}.ico"), sizes=SIZES,
                                               bitmap_format="bmp")


if __name__ == "__main__":
    nexus, hub = sys.argv[1], sys.argv[2]
    save(clean(nexus, 0.17), "app")
    save(clean(hub, 0.215), "hub")
    print("ok")
