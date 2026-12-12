"""Mac 앱 아이콘(.icns) 만들기: assets/hub.png → assets/hub.icns

python tools/make_icns.py [원본.png] [출력.icns]
Mac 아이콘은 가장자리에 여백(약 10%)을 두는 것이 기본이라 그림을 1024 캔버스의 824 크기로 줄여 가운데에 놓는다.
"""
import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "assets", "hub.png")
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "assets", "hub.icns")
    im = Image.open(src).convert("RGBA")
    canvas = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    art = im.resize((824, 824), Image.LANCZOS)
    canvas.paste(art, (100, 100), art)
    canvas.save(out, format="ICNS", sizes=[(16, 16), (32, 32), (64, 64), (128, 128), (256, 256), (512, 512),
                                           (1024, 1024)])
    print("saved", out)


if __name__ == "__main__":
    main()
