# -*- coding: utf-8 -*-
"""
PPT 缩略图绘制器：在渲染 PPTX 的同时，把同一份版式画成 PNG。

设计：ppt_base 的低层函数（shape / text / line / poly / background）在画 slide 时，
若全局 canvas 处于开启状态，会同步调用本模块的 png_* 函数，把相同形状画到一张
Pillow 画布上。这样 PPTX 与 PNG 用同一份坐标数据，视觉一致。

坐标：英寸 → 像素，1 英寸 = SCALE 像素。
字体：中文用系统可用的黑体（PingFang / STHeiti / Hiragino Sans GB），西文数字用 Arial。
"""
import math
import os

from PIL import Image, ImageDraw, ImageFont

SCALE = 140                       # 每英寸像素数（1600×900 出头）
W_IN, H_IN = 13.333, 7.5          # 页面尺寸（英寸），与 rules.ppt.slide 一致


def _resize(font, size):
    # 限制字号上限，避免超大字号触发 PIL 内存检查
    size = max(8, min(size, 72))
    return ImageFont.truetype(font, int(size))


# 中文字体候选链（macOS / Linux 常见）
_FONT_CN_CANDIDATES = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]
_FONT_EN = "/System/Library/Fonts/Supplemental/Arial.ttf"  # 或系统 Arial，找不到退回默认


def _load_cn():
    for p in _FONT_CN_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


_CN = _load_cn()
_EN = _FONT_EN if os.path.exists(_FONT_EN) else (_CN or None)


class Canvas:
    """单页 PNG 画布。坐标用英寸，内部换算成像素。"""

    def __init__(self):
        self.img = Image.new("RGB", (int(W_IN * SCALE), int(H_IN * SCALE)), "#FFFFFF")
        self.d = ImageDraw.Draw(self.img)
        self._fonts = {}

    def _px(self, v):
        return int(round(v * SCALE))

    def _font(self, size, en=False):
        path = _EN if (en and _EN) else (_CN or _EN)
        if path is None:
            return ImageFont.load_default()
        # size 是磅值；磅 → 像素：1 磅 = 1/72 英寸，再乘每英寸像素数
        size_px = size * SCALE / 72.0
        key = (path, int(size_px))
        if key not in self._fonts:
            self._fonts[key] = _resize(path, size_px)
        return self._fonts[key]

    def rect(self, x, y, w, h, fill=None, line=None, line_w=1.0, radius=None):
        x0, y0, x1, y1 = self._px(x), self._px(y), self._px(x + w), self._px(y + h)
        if radius is not None and radius > 0:
            rr = self._px(radius * min(w, h))
            self.d.rounded_rectangle([x0, y0, x1, y1], radius=rr,
                                     fill=_c(fill), outline=_c(line), width=max(1, self._px(line_w)))
        else:
            self.d.rectangle([x0, y0, x1, y1], fill=_c(fill),
                             outline=_c(line), width=max(1, self._px(line_w)))

    def oval(self, x, y, w, h, fill=None, line=None, line_w=1.0):
        self.d.ellipse([self._px(x), self._px(y), self._px(x + w), self._px(y + h)],
                       fill=_c(fill), outline=_c(line), width=max(1, self._px(line_w)))

    def line(self, x1, y1, x2, y2, color, width=1.0):
        self.d.line([self._px(x1), self._px(y1), self._px(x2), self._px(y2)],
                    fill=_c(color), width=max(1, self._px(width)))

    def poly(self, pts, fill=None, line=None, line_w=1.0):
        px = [(self._px(a), self._px(b)) for a, b in pts]
        if fill:
            self.d.polygon(px, fill=_c(fill), outline=_c(line) if line else None)
        elif line:
            self.d.line(px + [px[0]], fill=_c(line), width=max(1, self._px(line_w)))

    def text(self, x, y, w, h, s, size, color, bold=False, align="center", anchor="middle"):
        # 简化：单行 + 居中对齐；不做精确换行（缩略图够用）
        if not s:
            return
        font = self._font(size)
        cx = self._px(x + w / 2) if align == "center" else self._px(x)
        cy = self._px(y + h / 2) if anchor == "middle" else self._px(y)
        self.d.text((cx, cy), s, fill=_c(color), font=font, anchor="mm" if (align == "center" and anchor == "middle") else "ma")

    def save(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.img.save(path)


def _c(h):
    """颜色 → PIL 元组。兼容 'E87722'（brand 值）和 '#E87722' 两种形式。"""
    if h is None:
        return None
    h = str(h).strip()
    if h.startswith("#"):
        h = h[1:]
    if len(h) == 6 and all(c in "0123456789abcdefABCDEF" for c in h):
        try:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        except ValueError:
            return None
    return (40, 40, 40)


# ---- 全局画布开关（由 render_pptx 的 --thumb 控制）----
_canvas = None
_enabled = False


def enable(on):
    global _enabled
    _enabled = on


def new_page():
    global _canvas
    _canvas = Canvas() if _enabled else None
    return _canvas


def cur():
    return _canvas if _enabled else None
