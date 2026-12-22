"""사용자가 준 앱 아이콘 그림으로 assets/app.png·app.ico (Nexus), hub.png·hub.ico (Readystart Hub) 를 만든다.

python tools/make_icons.py <Nexus_ico.png> <ReadystartHub_ico.png>
python tools/make_icons.py --hub <readystart_Hub_Logo.png>     (Hub 아이콘만: hub.png · hub.ico · hub.icns)
python tools/make_icons.py --app <이름> <그림.png>     (앱 카드 로고만: assets/<이름>.png, 이름 = app(Nexus) · vectorflow · vectormesh · testdesk · autoexplode)
가장자리의 흰 테두리가 비치지 않게 둥근 사각형 모양으로 살짝 안쪽을 깎는다.
--hub 는 배경이 이미 투명한 그림용: 그림의 투명 모양을 그대로 쓰고 가장자리만 살짝 깎는다.
Hub 아이콘을 바꾼 뒤에는 설치 화면 그림도 다시 만든다: python tools/make_setup_bg.py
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


def clean_alpha(path):
    """배경이 투명한 그림: 빈 가장자리를 잘라 정사각형 가운데에 놓는다 (모양 비율은 그대로)."""
    im = Image.open(path).convert("RGBA")
    im.putalpha(im.getchannel("A").filter(ImageFilter.MinFilter(5)))   # 그림자 · 흰 테두리가 비치지 않게 2px 안쪽으로
    im = im.crop(im.getchannel("A").getbbox())
    w, h = im.size
    s = max(w, h)
    sq = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    sq.paste(im, ((s - w) // 2, (s - h) // 2))
    return sq


def save(img, name):
    big = img.resize((512, 512), Image.LANCZOS)
    big.save(os.path.join(ROOT, "assets", f"{name}.png"))
    # 작은 크기는 BMP 방식으로 저장 (작업 표시줄·탐색기에서 PNG 방식 아이콘이 안 보이는 경우가 있음)
    img.resize((256, 256), Image.LANCZOS).save(os.path.join(ROOT, "assets", f"{name}.ico"), sizes=SIZES,
                                               bitmap_format="bmp")


if __name__ == "__main__":
    if sys.argv[1] == "--hub":
        save(clean_alpha(sys.argv[2]), "hub")
        import make_icns
        sys.argv = sys.argv[:1]
        make_icns.main()
    elif sys.argv[1] == "--app":     # 투명 배경에 꽉 찬 그림: 모양은 그대로, 크기만 맞춘다
        im = Image.open(sys.argv[3]).convert("RGBA")
        if sys.argv[2] == "app":
            save(im, "app")          # Nexus 는 app.ico 도 함께
        else:
            im.resize((512, 512), Image.LANCZOS).save(os.path.join(ROOT, "assets", f"{sys.argv[2]}.png"))
    else:
        nexus, hub = sys.argv[1], sys.argv[2]
        save(clean(nexus, 0.17), "app")
        save(clean(hub, 0.215), "hub")
    print("ok")
