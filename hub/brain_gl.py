"""세컨드 브레인 지도의 점 · 선을 그래픽카드(OpenGL)로 그린다.

파일 · 폴더가 수만 개여도 회전 · 확대가 부드럽도록:
- 점 · 선의 3D 위치는 데이터(검색 · 숨김)가 바뀔 때만 그래픽카드에 한 번 올린다.
- 회전 · 원근 · 확대 · 이동은 매 장면 그래픽카드(셰이더)가 계산한다 → 파이썬은 개수와 상관없이 거의 일을 안 한다.
- 배경 · 무리 빛 · 이름표 · 고른 것 표시는 지금처럼 QPainter 로 같은 판 위에 그린다.

MapCanvas 가 자식으로 GLView 를 덮어 두고 (마우스는 그대로 MapCanvas 가 받는다), 그리기만 맡긴다.
OpenGL 을 못 쓰는 PC 면 available() 이 False → MapCanvas 가 예전 방식(QPainter)으로 그린다.
"""
from __future__ import annotations

import math
import os
import random
import time
from array import array

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QOffscreenSurface, QOpenGLContext, QSurfaceFormat

try:
    from PySide6.QtOpenGL import QOpenGLBuffer, QOpenGLShader, QOpenGLShaderProgram, QOpenGLTexture, QOpenGLVertexArrayObject
    from PySide6.QtOpenGLWidgets import QOpenGLWidget
except ImportError:                      # Qt OpenGL 모듈이 없는 빌드
    QOpenGLWidget = None

GL_FLOAT = 0x1406
GL_POINTS = 0x0000
GL_LINES = 0x0001
GL_BLEND = 0x0BE2
GL_ONE = 1
GL_ONE_MINUS_SRC_ALPHA = 0x0303
GL_DEPTH_TEST = 0x0B71
GL_SCISSOR_TEST = 0x0C11
GL_STENCIL_TEST = 0x0B90
GL_PROGRAM_POINT_SIZE = 0x8642
GL_POINT_SPRITE = 0x8861
GL_ALIASED_POINT_SIZE_RANGE = 0x846D

# 점 종류 (a_kind)
FILE, FILE_DIM, DIR, DIR_DIM = 0.0, 1.0, 2.0, 3.0

_OK: bool | None = None
SOFT = False             # 그래픽카드 없이 CPU 가 흉내 내는 OpenGL (llvmpipe 등) → 무거운 화질 옵션은 끔
SOFT_NAMES = ("llvmpipe", "softpipe", "swrast", "basic render", "gdi generic")
GL_MULTISAMPLE = 0x809D
GL_TEXTURE_2D = 0x0DE1
GL_TEXTURE0 = 0x84C0
GL_RGBA = 0x1908
GL_UNSIGNED_BYTE = 0x1401
GL_UNPACK_ALIGNMENT = 0x0CF5
GL_TRIANGLE_STRIP = 0x0005
OFF = os.environ.get("READYSTART_BRAIN_GL") == "0"     # 문제가 생기면 READYSTART_BRAIN_GL=0 으로 예전 방식


def available() -> bool:
    """이 PC 에서 OpenGL 로 그릴 수 있는지 (한 번만 검사)."""
    global _OK, SOFT
    if _OK is None:
        _OK = False
        if QOpenGLWidget is not None:
            try:
                ctx = QOpenGLContext()
                if ctx.create():
                    surf = QOffscreenSurface()
                    surf.setFormat(ctx.format())
                    surf.create()
                    if surf.isValid() and ctx.makeCurrent(surf):
                        v = ctx.format().version()
                        name = (ctx.functions().glGetString(0x1F01) or "").lower()     # GL_RENDERER
                        SOFT = any(k in name for k in SOFT_NAMES)
                        # 그래픽카드 없이 CPU 로 흉내 내는 OpenGL(llvmpipe 등)이어도 예전 방식보다 빨라서 그대로 쓴다
                        _OK = (ctx.isOpenGLES() or tuple(v) >= (2, 1)) and not OFF
                        ctx.doneCurrent()
            except Exception:
                _OK = False
    return _OK


VS = """
attribute vec3 a_pos;
attribute vec4 a_col;
attribute float a_kind;
uniform vec4 u_rot;      // cos yaw, sin yaw, cos pitch, sin pitch
uniform float u_D;       // 원근 거리
uniform vec2 u_c;        // 화면 가운데의 세계 좌표 (cx, cy)
uniform float u_s;       // 확대 배율
uniform vec2 u_mid;      // 세계 (cx, cy) 가 오는 화면 위치 (논리 px)
uniform vec2 u_size;     // 판 크기 (논리 px)
uniform float u_dot;
uniform float u_dpr;
uniform float u_R;       // 공 반지름 (깊이감 기준)
uniform float u_time;    // 초 (점마다 반짝임)
uniform float u_beat;    // 심장 박동 위치 0 ~ 1 (속도 막대로 조절, < 0 이면 박동 끔)
varying vec4 v_col;
varying float v_kind;
varying float v_px;
varying float v_k;       // 크기 배율 (가까울수록 큼)
varying float v_fade;    // 밝기 배율 (멀수록 흐림)
varying float v_neon;
varying float v_star;    // 네온 빛 세기 (점마다 박자가 조금씩 달라 반짝이듯 숨쉼)
void main() {
    float x1 = a_pos.x * u_rot.x + a_pos.z * u_rot.y;
    float z1 = -a_pos.x * u_rot.y + a_pos.z * u_rot.x;
    float y2 = a_pos.y * u_rot.z - z1 * u_rot.w;
    float z2 = a_pos.y * u_rot.w + z1 * u_rot.z;
    float f = u_D / (u_D - z2);
    vec2 sc = (vec2(x1, y2) * f - u_c) * u_s + u_mid;
    gl_Position = vec4(sc.x / u_size.x * 2.0 - 1.0, 1.0 - sc.y / u_size.y * 2.0, 0.0, 1.0);
    // 깊이감: 앞쪽(가까운) 점은 조금 크고 또렷하게, 뒤쪽은 작고 흐리게
    float t = clamp(z2 / u_R * 0.5 + 0.5, 0.0, 1.0);
    v_k = mix(0.8, 1.2, t);
    v_fade = mix(0.16, 1.0, t * t);        // 지구본 뒷면은 어둡게
    float ph = fract(sin(dot(a_pos.xz, vec2(12.9898, 78.233))) * 43758.5453) * 6.2832;
    // 지도 전체가 함께 심장 박동처럼 '쿵(크게) - 쿵(작게)' 빠르게 밝아졌다가 천천히 가라앉는다 (0 ~ 1)
    // + 점마다 살짝 다른 반짝임. (점마다 박자만 다르면 빽빽한 곳에서 서로 상쇄돼 거의 안 보였다)
    float bt = u_beat;
    float d1 = bt - 0.10;
    float d2 = bt - 0.32;
    float beat = bt < 0.0 ? 0.35 : max(exp(-d1 * d1 / (d1 < 0.0 ? 0.0018 : 0.012)),
                                       0.6 * exp(-d2 * d2 / (d2 < 0.0 ? 0.0018 : 0.02)));
    v_star = 0.45 + 0.55 * pow(fract(ph * 7.13), 3.0);      // 별마다 밝기가 다르게: 몇 개만 또렷이
    v_neon = clamp(beat + 0.06 * sin(u_time * 2.3 + ph), 0.0, 1.0);
    float r = (a_kind < 0.5 ? u_dot * 1.7 : (a_kind < 1.5 ? u_dot * 0.5 : u_dot * 2.6)) * v_k;
    v_px = (2.0 * r + 2.0) * u_dpr;
    gl_PointSize = v_px;
    v_col = a_col;
    v_kind = a_kind;
}
"""

FS = """
uniform float u_lines;
uniform float u_dot;
uniform float u_dpr;
varying vec4 v_col;
varying float v_kind;
varying float v_px;
varying float v_k;
varying float v_fade;
varying float v_neon;
varying float v_star;
void main() {
    if (u_lines > 0.5) {
        float la = v_col.a * v_fade * (0.65 + 0.35 * v_neon);   // 선도 함께 뜀
        gl_FragColor = vec4(v_col.rgb * la * (0.8 + 0.2 * v_neon), la);
        return;
    }
    // 박동 밝기 0(쉴 때) ~ 1(쿵): 쉴 때도 너무 어둡지 않게, 쿵 할 때 색 · 빛이 함께 밝아짐
    float b = v_neon;
    vec2 pc = (gl_PointCoord - vec2(0.5)) * v_px;
    float d = length(pc);
    float u = u_dot * u_dpr * v_k;
    float a;
    if (v_kind < 0.5) {                       // 파일: 부드럽게 퍼지는 빛 + 또렷한 점
        float rg = u * (1.15 + 0.5 * b);     // 빛 번짐도 커졌다 작아졌다
        float g = (1.0 - smoothstep(rg * 0.5, rg, d)) * (90.0 / 255.0) * (0.6 + 0.9 * b);   // 빛이 밝아졌다 어두워졌다
        g = clamp(g, 0.0, 1.0);
        float c = clamp(u * 0.5 - d + 0.5, 0.0, 1.0) * (235.0 / 255.0) * (0.75 + 0.25 * b);
        a = c + g * (1.0 - c);
    } else if (v_kind < 1.5) {                // 검색에서 빠진 파일
        a = clamp(u * 0.5 - d + 0.5, 0.0, 1.0) * v_col.a;
    } else {                                  // 폴더: 더 밝은 별 (흰 심 + 넓은 빛)
        float c = clamp(u * 0.8 - d + 0.5, 0.0, 1.0);
        float g = (1.0 - smoothstep(0.0, u * 2.6, d));
        a = clamp(c + g * g * 0.55 * (0.7 + 0.5 * b), 0.0, 1.0) * v_col.a;
    }
    if (v_kind < 0.5) a *= v_star;
    a *= v_fade;
    if (a < 0.004) discard;
    float sh = v_kind < 1.5 && v_kind > 0.5 ? 1.0 : (0.75 + 0.25 * b);
    gl_FragColor = vec4(v_col.rgb * a * sh, a);
}
"""


# 그림 한 장을 판 전체에 붙이는 셰이더 (QImage 의 BGRA 순서를 여기서 바꾼다)
QVS = """
attribute vec2 a_pos;
varying vec2 v_uv;
uniform vec2 u_uv;
void main() {
    v_uv = vec2(a_pos.x, 1.0 - a_pos.y) * u_uv;
    gl_Position = vec4(a_pos * 2.0 - 1.0, 0.0, 1.0);
}
"""
QFS = """
varying vec2 v_uv;
uniform sampler2D u_tex;
void main() { gl_FragColor = texture2D(u_tex, v_uv).bgra; }
"""


def _rgba(hexs: str, a: int):
    c = QColor(hexs)
    return c.redF(), c.greenF(), c.blueF(), a / 255.0


if QOpenGLWidget is not None:
    class GLView(QOpenGLWidget):
        """MapCanvas 를 덮는 그리기 판. 마우스 · 키보드는 통과시켜 MapCanvas 가 받는다."""

        def __init__(self, canvas):
            super().__init__(canvas)
            self.canvas = canvas
            self.setAttribute(Qt.WA_TransparentForMouseEvents)
            if not SOFT:                         # 선 · 점 가장자리를 매끈하게 (그래픽카드에서는 거의 공짜)
                fmt = QSurfaceFormat(self.format())
                fmt.setSamples(4)
                self.setFormat(fmt)
            self.setFocusPolicy(Qt.NoFocus)
            self.prog = None
            self.vao = None
            self.pbuf = self.lbuf = None
            self.n_points = self.n_lines = self.n_file = 0
            self.key = None
            self.failed = False
            self.qprog = self.qbuf = None
            self.tex = {}                # 이름 → [QOpenGLTexture, 폭, 높이, 올린 그림 key]
            self.gpu_ms = 0.0            # 점 · 선 그리기에 실제로 걸린 시간 (가끔 재 봄)
            self.lod = 1.0               # 그릴 비율: 그래픽카드가 느리면 줄인다 (점 순서를 섞어 두어 고르게 솎임)
            self._frame = 0

        LODS = (1.0, 0.6, 0.35, 0.2)
        SLOW_MS, FAST_MS = 9.0, 2.5

        def _tune(self, ms: float):
            """느리면 한 단계 덜 그리고, 넉넉하면 다시 늘린다."""
            self.gpu_ms = ms if not self.gpu_ms else self.gpu_ms * 0.5 + ms * 0.5
            i = self.LODS.index(self.lod)
            if self.gpu_ms > self.SLOW_MS and i < len(self.LODS) - 1:
                self.lod = self.LODS[i + 1]
            elif self.gpu_ms < self.FAST_MS and i > 0:
                self.lod = self.LODS[i - 1]
            else:
                return
            self.gpu_ms = 0.0

        def free(self):
            """텍스처 · 버퍼를 그래픽카드에서 지운다 (판을 없애기 전에: 그냥 두면 그래픽 메모리에 남는다)."""
            try:
                if not self.tex and self.pbuf is None:
                    return
                self.makeCurrent()
                for t in self.tex.values():
                    t[0].destroy()
                for b in (self.pbuf, self.lbuf, self.qbuf):
                    if b is not None:
                        b.destroy()
                self.tex = {}
                self.pbuf = self.lbuf = self.qbuf = self.prog = self.qprog = None
                self.n_points = self.n_lines = self.n_file = 0
                self.canvas._gbuf_ver = None       # 다시 준비되면 점 · 선을 새로 올린다
                self.doneCurrent()
            except RuntimeError:                   # 이미 지워진 창
                pass

        # 준비 ------------------------------------------------------------
        def initializeGL(self):
            try:
                ctx = self.context()
                ctx.aboutToBeDestroyed.connect(self.free, Qt.DirectConnection)
                es = ctx.isOpenGLES()
                head = "#version 100\nprecision mediump float;\n" if es else "#version 120\n"
                p = QOpenGLShaderProgram(self)
                ok = p.addShaderFromSourceCode(QOpenGLShader.Vertex, head + VS)
                ok = ok and p.addShaderFromSourceCode(QOpenGLShader.Fragment, head + FS)
                p.bindAttributeLocation("a_pos", 0)
                p.bindAttributeLocation("a_col", 1)
                p.bindAttributeLocation("a_kind", 2)
                ok = ok and p.link()
                if not ok:
                    raise RuntimeError(p.log())
                self.prog = p
                self.vao = QOpenGLVertexArrayObject(self)
                if not self.vao.create():
                    self.vao = None
                self.pbuf = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
                self.lbuf = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
                self.pbuf.create()
                self.lbuf.create()
                q = QOpenGLShaderProgram(self)
                ok = q.addShaderFromSourceCode(QOpenGLShader.Vertex, head + QVS)
                ok = ok and q.addShaderFromSourceCode(QOpenGLShader.Fragment, head + QFS)
                q.bindAttributeLocation("a_pos", 0)
                if not (ok and q.link()):
                    raise RuntimeError(q.log())
                self.qprog = q
                self.qbuf = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
                self.qbuf.create()
                self.qbuf.bind()
                raw = array("f", (0, 0, 1, 0, 0, 1, 1, 1)).tobytes()
                self.qbuf.allocate(raw, len(raw))
                self.qbuf.release()
                self.tex = {}
            except Exception:
                self.failed = True
                self.canvas.gl_failed()

        # 데이터 → 그래픽카드 -----------------------------------------------------
        def upload(self, points: array, lines: array, n_files: int):
            """points / lines: [x, y, z, r, g, b, a, kind] * N (float32). 앞의 n_files 개는 솎아도 되는 파일 점."""
            for buf, data in ((self.pbuf, points), (self.lbuf, lines)):
                buf.bind()
                raw = data.tobytes()
                buf.allocate(raw, len(raw)) if raw else buf.allocate(4)
                buf.release()
            self.n_points = len(points) // 8
            self.n_lines = len(lines) // 8
            self.n_file = n_files

        def _attribs(self, buf):
            p = self.prog
            buf.bind()
            stride = 8 * 4
            p.enableAttributeArray(0)
            p.enableAttributeArray(1)
            p.enableAttributeArray(2)
            p.setAttributeBuffer(0, GL_FLOAT, 0, 3, stride)
            p.setAttributeBuffer(1, GL_FLOAT, 3 * 4, 4, stride)
            p.setAttributeBuffer(2, GL_FLOAT, 7 * 4, 1, stride)

        # 그리기 ------------------------------------------------------------
        def paintGL(self):
            # 이 판에는 QPainter 를 열지 않는다: 도형 하나마다 그래픽카드 버퍼를 새로 잡아서(한 장에 100 ~ 200번),
            # 실제 그래픽카드(NVIDIA)에서 메모리가 1분에 170MB씩 쌓이고 점점 느려졌다.
            # 글자 · 곡선은 QImage 에 그려 늘 같은 텍스처에 덮어 올린다 → 움직이는 동안 새로 만드는 것이 없다.
            if self.qprog is None:
                return
            f = self.context().functions()
            f.glViewport(0, 0, *self.px_size())
            f.glDisable(GL_DEPTH_TEST)
            f.glDisable(GL_SCISSOR_TEST)
            f.glDisable(GL_STENCIL_TEST)
            f.glEnable(GL_BLEND)
            f.glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA)          # 미리 곱한 알파
            self.canvas.paint_gl_frame(self)

        def px_size(self):
            dpr = self.devicePixelRatioF()
            return max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr))

        def draw_image(self, name: str, img, key=None, uv=(1.0, 1.0)):
            """img(ARGB32 미리 곱함)를 판 전체에 붙인다. key 가 지난번과 같으면 올리지 않고 그대로 쓴다.
            텍스처는 크기가 바뀔 때만 새로 만든다. uv: 그림에서 쓸 부분의 비율."""
            f = self.context().functions()
            w, h = img.width(), img.height()
            t = self.tex.get(name)
            if t is None or (t[1], t[2]) != (w, h):
                if t is not None:
                    t[0].destroy()
                tx = QOpenGLTexture(QOpenGLTexture.Target2D)
                tx.setFormat(QOpenGLTexture.RGBA8_UNorm)
                tx.setSize(w, h)
                tx.setMipLevels(1)
                tx.setMinMagFilters(QOpenGLTexture.Linear, QOpenGLTexture.Linear)
                tx.setWrapMode(QOpenGLTexture.ClampToEdge)
                tx.allocateStorage(QOpenGLTexture.RGBA, QOpenGLTexture.UInt8)
                t = self.tex[name] = [tx, w, h, None]
            f.glActiveTexture(GL_TEXTURE0)
            t[0].bind()
            if key is None or t[3] != key:
                f.glPixelStorei(GL_UNPACK_ALIGNMENT, 4)
                f.glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, w, h, GL_RGBA, GL_UNSIGNED_BYTE, img.constBits())
                t[3] = key
            q = self.qprog
            q.bind()
            if self.vao is not None:
                self.vao.bind()
            q.setUniformValue1i("u_tex", 0)
            q.setUniformValue("u_uv", *uv)
            self.qbuf.bind()
            q.enableAttributeArray(0)
            q.setAttributeBuffer(0, GL_FLOAT, 0, 2, 8)
            f.glDrawArrays(GL_TRIANGLE_STRIP, 0, 4)
            q.disableAttributeArray(0)
            self.qbuf.release()
            if self.vao is not None:
                self.vao.release()
            q.release()
            t[0].release()

        def draw_scene(self, u: dict):
            """그래픽카드에 점 · 선을 그린다 (u: 셰이더 값)."""
            if self.failed or self.prog is None or (self.n_points == 0 and self.n_lines == 0):
                return
            f = self.context().functions()
            dpr = self.devicePixelRatioF()
            if not self.context().isOpenGLES():
                f.glEnable(GL_MULTISAMPLE)
            if not self.context().isOpenGLES():
                f.glEnable(GL_PROGRAM_POINT_SIZE)
                f.glEnable(GL_POINT_SPRITE)                          # 옛 호환 프로필에서 gl_PointCoord 를 켜는 스위치
                f.glGetError()                                       # 코어 프로필이면 오류 → 무시
            pr = self.prog
            pr.bind()
            if self.vao is not None:
                self.vao.bind()
            pr.setUniformValue("u_rot", *u["rot"])
            pr.setUniformValue1f("u_D", u["D"])
            pr.setUniformValue("u_c", *u["c"])
            pr.setUniformValue1f("u_s", u["s"])
            pr.setUniformValue("u_mid", *u["mid"])
            pr.setUniformValue("u_size", *u["size"])
            pr.setUniformValue1f("u_dot", u["dot"])
            pr.setUniformValue1f("u_dpr", dpr)
            pr.setUniformValue1f("u_R", max(1.0, u["R"]))
            pr.setUniformValue1f("u_time", u.get("time", 0.0))
            pr.setUniformValue1f("u_beat", u.get("beat", -1.0))
            self._frame += 1
            probe = self._frame % 20 == 5              # 20장에 한 번만 끝날 때까지 기다려 재 본다
            full = u.get("full", False)
            lod = 1.0 if full else self.lod
            if probe:
                f.glFinish()
                t0 = time.perf_counter()
            if self.n_lines:
                pr.setUniformValue1f("u_lines", 1.0)
                self._attribs(self.lbuf)
                f.glDrawArrays(GL_LINES, 0, int(self.n_lines * lod) // 2 * 2)
                self.lbuf.release()
            if self.n_points:
                pr.setUniformValue1f("u_lines", 0.0)
                self._attribs(self.pbuf)
                f.glDrawArrays(GL_POINTS, 0, self.n_file if lod == 1.0 else int(self.n_file * lod))
                if self.n_points > self.n_file:       # 폴더(네모)는 솎지 않고 늘 다 그림
                    f.glDrawArrays(GL_POINTS, self.n_file, self.n_points - self.n_file)
                self.pbuf.release()
            if probe:
                f.glFinish()
                if not full:
                    self._tune((time.perf_counter() - t0) * 1000)
            pr.disableAttributeArray(0)
            pr.disableAttributeArray(1)
            pr.disableAttributeArray(2)
            if self.vao is not None:
                self.vao.release()
            pr.release()


def build_buffers(d, groups, cats_visible, colors, dim_on: bool):
    """분류별 (선 쌍, 파일, 폴더, 흐린 파일, 흐린 폴더) id 목록 → 그래픽카드에 올릴 float 배열 두 개 + 파일 점 수."""
    nodes = d.nodes
    pts = array("f")
    lns = array("f")
    la = (14 if dim_on else 26)
    rnd = random.Random(7)               # 늘 같은 순서로 섞는다 (솎을 때 앞에서부터 일부만 그리면 고르게 빠짐)
    seg = []
    for ci, g in enumerate(groups):
        if cats_visible[ci]:
            col = _rgba(colors[ci], 255)[:3]
            pairs = g[0]
            seg += [(pairs[k], pairs[k + 1], col) for k in range(0, len(pairs), 2)]
    rnd.shuffle(seg)
    a = la / 255.0
    ext = lns.extend
    for i, j, (r, gg, b) in seg:
        n, m = nodes[i], nodes[j]
        ext((n.bx, n.by, n.bz, r, gg, b, a, -1.0, m.bx, m.by, m.bz, r, gg, b, a, -1.0))
    # 흐린 것 먼저, 밝은 것 나중 (위에 보이게). 파일이 먼저, 폴더가 맨 위
    order = ((3, FILE_DIM, 40), (1, FILE, 255), (4, DIR_DIM, 60), (2, DIR, 255))
    n_files = 0
    ext = pts.extend
    for slot, kind, alpha in order:
        ids = [(i, ci) for ci, g in enumerate(groups) if cats_visible[ci] for i in g[slot]]
        if kind in (FILE, FILE_DIM):
            rnd.shuffle(ids)
            n_files += len(ids)
        cols = {ci: _rgba(colors[ci], alpha) for ci in {c for _i, c in ids}}
        for i, ci in ids:
            n = nodes[i]
            ext((n.bx, n.by, n.bz, *cols[ci], kind))
    return pts, lns, n_files


def rot_uniform(yaw: float, pitch: float):
    return (math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch))
