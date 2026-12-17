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
from array import array

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QOffscreenSurface, QOpenGLContext, QPainter, QSurfaceFormat

try:
    from PySide6.QtOpenGL import QOpenGLBuffer, QOpenGLShader, QOpenGLShaderProgram, QOpenGLVertexArrayObject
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
varying float v_neon;    // 네온 빛 세기 (점마다 박자가 조금씩 달라 반짝이듯 숨쉼)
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
    v_fade = mix(0.65, 1.0, t);
    float ph = fract(sin(dot(a_pos.xz, vec2(12.9898, 78.233))) * 43758.5453) * 6.2832;
    // 지도 전체가 함께 심장 박동처럼 '쿵(크게) - 쿵(작게)' 빠르게 밝아졌다가 천천히 가라앉는다 (0 ~ 1)
    // + 점마다 살짝 다른 반짝임. (점마다 박자만 다르면 빽빽한 곳에서 서로 상쇄돼 거의 안 보였다)
    float bt = u_beat;
    float d1 = bt - 0.10;
    float d2 = bt - 0.32;
    float beat = bt < 0.0 ? 0.35 : max(exp(-d1 * d1 / (d1 < 0.0 ? 0.0018 : 0.012)),
                                       0.6 * exp(-d2 * d2 / (d2 < 0.0 ? 0.0018 : 0.02)));
    v_neon = clamp(beat + 0.06 * sin(u_time * 2.3 + ph), 0.0, 1.0);
    float r = (a_kind < 0.5 ? u_dot * 1.7 : (a_kind < 1.5 ? u_dot * 0.5 : u_dot * 0.95)) * v_k;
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
    } else {                                  // 폴더: 모서리가 살짝 둥근 네모
        vec2 q = max(abs(pc) - vec2(u * 0.95 - 1.2 * u_dpr), 0.0);
        a = clamp(1.2 * u_dpr - length(q) + 0.5, 0.0, 1.0) * v_col.a * (0.8 + 0.2 * b);
    }
    a *= v_fade;
    if (a < 0.004) discard;
    float sh = v_kind < 1.5 && v_kind > 0.5 ? 1.0 : (0.75 + 0.25 * b);
    gl_FragColor = vec4(v_col.rgb * a * sh, a);
}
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
            self.n_points = self.n_lines = 0
            self.key = None
            self.failed = False
            self.gl_ms = 0.0

        # 준비 ------------------------------------------------------------
        def initializeGL(self):
            try:
                ctx = self.context()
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
            except Exception:
                self.failed = True
                self.canvas.gl_failed()

        # 데이터 → 그래픽카드 -----------------------------------------------------
        def upload(self, points: array, lines: array):
            """points / lines: [x, y, z, r, g, b, a, kind] * N (float32)."""
            for buf, data in ((self.pbuf, points), (self.lbuf, lines)):
                buf.bind()
                raw = data.tobytes()
                buf.allocate(raw, len(raw)) if raw else buf.allocate(4)
                buf.release()
            self.n_points = len(points) // 8
            self.n_lines = len(lines) // 8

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
            c = self.canvas
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            try:
                c.paint_gl_frame(p, self)
            finally:
                p.end()

        def draw_scene(self, p: QPainter, u: dict, dim_on: bool):
            """QPainter 가 열린 채로 그래픽카드에 점 · 선을 그린다 (u: 셰이더 값)."""
            if self.failed or self.prog is None or (self.n_points == 0 and self.n_lines == 0):
                return
            p.beginNativePainting()
            try:
                f = self.context().functions()
                dpr = self.devicePixelRatioF()
                f.glViewport(0, 0, max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr)))
                f.glDisable(GL_DEPTH_TEST)
                f.glDisable(GL_SCISSOR_TEST)
                f.glDisable(GL_STENCIL_TEST)
                f.glEnable(GL_BLEND)
                f.glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA)          # 미리 곱한 알파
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
                if self.n_lines:
                    pr.setUniformValue1f("u_lines", 1.0)
                    self._attribs(self.lbuf)
                    f.glDrawArrays(GL_LINES, 0, self.n_lines)
                    self.lbuf.release()
                if self.n_points:
                    pr.setUniformValue1f("u_lines", 0.0)
                    self._attribs(self.pbuf)
                    f.glDrawArrays(GL_POINTS, 0, self.n_points)
                    self.pbuf.release()
                pr.disableAttributeArray(0)
                pr.disableAttributeArray(1)
                pr.disableAttributeArray(2)
                if self.vao is not None:
                    self.vao.release()
                pr.release()
            finally:
                p.endNativePainting()


def build_buffers(d, groups, cats_visible, colors, dim_on: bool):
    """분류별 (선 쌍, 파일, 폴더, 흐린 파일, 흐린 폴더) id 목록 → 그래픽카드에 올릴 float 배열 두 개."""
    nodes = d.nodes
    pts = array("f")
    lns = array("f")
    la = (22 if dim_on else 40)
    # 흐린 것 먼저, 밝은 것 나중 (위에 보이게)
    order = ((3, FILE_DIM, 40), (4, DIR_DIM, 60), (1, FILE, 255), (2, DIR, 255))
    for ci, g in enumerate(groups):
        if not cats_visible[ci]:
            continue
        r, gg, b, _ = _rgba(colors[ci], 255)
        a = la / 255.0
        pairs = g[0]
        ext = lns.extend
        for i in pairs:
            n = nodes[i]
            ext((n.bx, n.by, n.bz, r, gg, b, a, -1.0))
    for slot, kind, alpha in order:
        for ci, g in enumerate(groups):
            if not cats_visible[ci]:
                continue
            ids = g[slot]
            if not ids:
                continue
            r, gg, b, a = _rgba(colors[ci], alpha)
            ext = pts.extend
            for i in ids:
                n = nodes[i]
                ext((n.bx, n.by, n.bz, r, gg, b, a, kind))
    return pts, lns


def rot_uniform(yaw: float, pitch: float):
    return (math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch))
