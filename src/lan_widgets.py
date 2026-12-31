"""Clear Tactical ACG desktop controls: chamfered geometry, HUD visuals, sheen hover, and crisp icons."""
import ctypes as C
from ctypes import wintypes as W
import math
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk

try:
    from PIL import Image, ImageDraw, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

# High-Contrast Clear Tactical ACG design tokens (Blue Archive Sky-White × Arknights Tech Slate)
BG = '#eaf1fa'
SURFACE = '#ffffff'
SURFACE_ALT = '#f3f8ff'
BORDER = '#c9dcf2'
BORDER_STRONG = '#60a5fa'
SIDEBAR = '#101828'
SIDEBAR_CARD = '#17233a'
SIDEBAR_BORDER = '#273a5e'
SIDEBAR_TEXT = '#e2ecfa'
SIDEBAR_MUTED = '#9db4d6'
INK = '#0b1526'
INK_SOFT = '#1e2f47'
MUTED = '#425775'
SUBTLE = '#627999'
BLUE = '#2563eb'
BLUE_DARK = '#1d4ed8'
SKY = '#0ea5e9'
TEAL = '#009676'
AMBER = '#c97204'
CORAL = '#e65032'
DANGER = '#dc2626'
STRIPE = '#f5f9ff'
SELECT_BG = '#dfeeff'
SELECT_FG = '#1546c4'


def _hex_to_rgb(color):
    c = color.strip().lstrip('#')
    if len(c) == 3:
        c = ''.join(ch * 2 for ch in c)
    if len(c) != 6:
        return (255, 255, 255)
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))


def _hex_to_colorref(color):
    r, g, b = _hex_to_rgb(color)
    return (b << 16) | (g << 8) | r


def style_window_frame(window, caption=BG, text=INK, border='#93c5fd'):
    """Apply app icon and harmonized Windows 11 DWM caption/border colors."""
    try:
        ico = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent / 'assets')) / 'app.ico'
        if ico.exists():
            window.iconbitmap(str(ico))
    except tk.TclError:
        pass
    try:
        window.update_idletasks()
        user32 = C.windll.user32
        user32.GetParent.argtypes = [W.HWND]
        user32.GetParent.restype = W.HWND
        hwnd = user32.GetParent(window.winfo_id()) or window.winfo_id()
        dwmapi = C.windll.dwmapi
        dwmapi.DwmSetWindowAttribute.argtypes = [W.HWND, W.DWORD, C.c_void_p, W.DWORD]
        for attr, color in ((35, caption), (36, text), (34, border)):
            if color:
                val = W.DWORD(_hex_to_colorref(color))
                dwmapi.DwmSetWindowAttribute(hwnd, attr, C.byref(val), C.sizeof(val))
    except (AttributeError, OSError, tk.TclError):
        pass


def center_dialog(dialog, parent):
    """Center a Toplevel dialog neatly over its parent window."""
    try:
        dialog.update_idletasks()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        dw, dh = dialog.winfo_reqwidth(), dialog.winfo_reqheight()
        x = max(8, px + (pw - dw) // 2)
        y = max(8, py + (ph - dh) // 2)
        dialog.geometry(f'+{x}+{y}')
    except tk.TclError:
        pass


def _root_cache(widget):
    root = widget.winfo_toplevel()
    cache = getattr(root, '_pil_photo_cache', None)
    if cache is None:
        cache = {}
        root._pil_photo_cache = cache
    if len(cache) > 768:
        cache.clear()
    return cache


def _resolve_color(widget, color):
    if not color:
        return ''
    if color.startswith('#'):
        return color.lower()
    try:
        r, g, b = widget.winfo_rgb(color)
        return f'#{r >> 8:02x}{g >> 8:02x}{b >> 8:02x}'
    except tk.TclError:
        return '#ffffff'


def _chamfer_polygon(x1, y1, x2, y2, cut_tl=0, cut_tr=0, cut_br=0, cut_bl=0):
    pts = []
    if cut_tl > 0:
        pts.append((x1 + cut_tl, y1))
    else:
        pts.append((x1, y1))
    if cut_tr > 0:
        pts.extend([(x2 - cut_tr, y1), (x2, y1 + cut_tr)])
    else:
        pts.append((x2, y1))
    if cut_br > 0:
        pts.extend([(x2, y2 - cut_br), (x2 - cut_br, y2)])
    else:
        pts.append((x2, y2))
    if cut_bl > 0:
        pts.extend([(x1 + cut_bl, y2), (x1, y2 - cut_bl)])
    else:
        pts.append((x1, y2))
    if cut_tl > 0:
        pts.append((x1, y1 + cut_tl))
    return pts


def rounded(canvas, x1, y1, x2, y2, radius, **kwargs):
    c = min(radius * 0.7, (x2 - x1) / 3, (y2 - y1) / 3)
    pts = _chamfer_polygon(x1, y1, x2, y2, cut_tl=c, cut_tr=0, cut_br=c, cut_bl=0)
    flat = [v for xy in pts for v in xy]
    return canvas.create_polygon(*flat, **kwargs)


def _render_tactical_pill(widget, w, h, cut, fill, border, bg, accent='', focus=False,
                          hover=False, pressed=False, is_dark=False, scale=1):
    bg_hex = _resolve_color(widget, bg)
    fill_hex = _resolve_color(widget, fill)
    border_hex = _resolve_color(widget, border) if border else ''
    accent_hex = _resolve_color(widget, accent) if accent else ''
    key = ('tpill', w, h, round(cut, 1), fill_hex, border_hex, bg_hex, accent_hex,
           bool(focus), bool(hover), bool(pressed), bool(is_dark))
    cache = _root_cache(widget)
    photo = cache.get(key)
    if photo is not None:
        return photo

    ss = 3
    sw, sh = w * ss, h * ss
    img = Image.new('RGBA', (sw, sh), (*_hex_to_rgb(bg_hex), 255))
    pad = max(1, ss)
    x1, y1, x2, y2 = pad, pad, sw - pad - 1, sh - pad - 1
    c = max(2, min(int(round(cut * ss)), (x2 - x1) // 4, (y2 - y1) // 2))
    poly = _chamfer_polygon(x1, y1, x2, y2, cut_tl=c, cut_tr=0, cut_br=c, cut_bl=0)

    mask = Image.new('L', (sw, sh), 0)
    ImageDraw.Draw(mask).polygon(poly, fill=255)

    face = Image.new('RGBA', (sw, sh), (0, 0, 0, 0))
    fdraw = ImageDraw.Draw(face)
    fdraw.polygon(poly, fill=(*_hex_to_rgb(fill_hex), 255))

    if hover and not pressed:
        sheen_col = (255, 255, 255, 40) if is_dark else (14, 165, 233, 30)
        sx = int(sw * 0.60)
        slant = int(sh * 0.55)
        bw = max(6, int(sw * 0.14))
        fdraw.polygon([(sx, 0), (sx + bw, 0), (sx + bw - slant, sh), (sx - slant, sh)], fill=sheen_col)
        bw2 = max(3, int(sw * 0.045))
        sx2 = sx + bw + max(4, int(sw * 0.03))
        fdraw.polygon([(sx2, 0), (sx2 + bw2, 0), (sx2 + bw2 - slant, sh), (sx2 - slant, sh)], fill=sheen_col)

    if accent_hex:
        bar_w = max(4, int(round(4 * scale * ss)))
        bar_y1 = y1 + c + int(round(2 * scale * ss))
        bar_y2 = y2 - int(round(4 * scale * ss))
        if bar_y2 > bar_y1:
            fdraw.rectangle([x1 + ss, bar_y1, x1 + ss + bar_w, bar_y2], fill=(*_hex_to_rgb(accent_hex), 255))

    img = Image.alpha_composite(img, Image.composite(face, Image.new('RGBA', (sw, sh), (0, 0, 0, 0)), mask))

    if border_hex:
        ImageDraw.Draw(img).line(poly + [poly[0]], fill=(*_hex_to_rgb(border_hex), 255), width=max(1, ss), joint='curve')

    if focus:
        fp = pad + max(2, int(round(1.5 * ss)))
        fc = max(1, c - ss)
        fpoly = _chamfer_polygon(fp, fp, sw - fp - 1, sh - fp - 1, cut_tl=fc, cut_br=fc)
        ImageDraw.Draw(img).line(fpoly + [fpoly[0]], fill=(56, 189, 248, 220), width=max(1, ss))

    img = img.resize((w, h), Image.Resampling.LANCZOS)
    photo = ImageTk.PhotoImage(img, master=widget)
    cache[key] = photo
    return photo


def _render_stat_card_bg(widget, w, h, accent, bg, hover=False, scale=1):
    bg_hex = _resolve_color(widget, bg)
    acc_hex = _resolve_color(widget, accent)
    key = ('stat_card', w, h, acc_hex, bg_hex, bool(hover))
    cache = _root_cache(widget)
    photo = cache.get(key)
    if photo is not None:
        return photo

    ss = 3
    sw, sh = w * ss, h * ss
    img = Image.new('RGBA', (sw, sh), (*_hex_to_rgb(bg_hex), 255))
    pad = ss
    x1, y1, x2, y2 = pad, pad, sw - pad - 1, sh - pad - 1
    cut = max(9, int(round(13 * scale * ss)))
    poly = _chamfer_polygon(x1, y1, x2, y2, cut_tr=cut, cut_bl=max(5, cut // 2))

    mask = Image.new('L', (sw, sh), 0)
    ImageDraw.Draw(mask).polygon(poly, fill=255)

    face = Image.new('RGBA', (sw, sh), (0, 0, 0, 0))
    fdraw = ImageDraw.Draw(face)
    fdraw.polygon(poly, fill=(255, 255, 255, 255))

    # Subtle tinted right corner wash + tactical dot matrix
    ar, ag, ab = _hex_to_rgb(acc_hex)
    fdraw.polygon([(int(sw * 0.62), 0), (sw, 0), (sw, sh), (int(sw * 0.48), sh)], fill=(ar, ag, ab, 14 if hover else 8))
    dot_step = max(6, int(round(8 * scale * ss)))
    dot_r = max(1, int(round(1.1 * ss)))
    dot_col = (ar, ag, ab, 34 if hover else 22)
    for dy in range(int(sh * 0.24), sh - pad * 3, dot_step):
        for dx in range(int(sw * 0.54), sw - pad * 3, dot_step):
            fdraw.ellipse([dx - dot_r, dy - dot_r, dx + dot_r, dy + dot_r], fill=dot_col)

    bar_w = max(4, int(round(4 * scale * ss)))
    fdraw.rectangle([x1, y1 + int(round(9 * scale * ss)), x1 + bar_w, y2 - int(round(9 * scale * ss))],
                    fill=(ar, ag, ab, 255))
    fdraw.polygon([(x2 - cut + 2, y1), (x2, y1), (x2, y1 + cut - 2)], fill=(ar, ag, ab, 70 if hover else 42))

    img = Image.alpha_composite(img, Image.composite(face, Image.new('RGBA', (sw, sh), (0, 0, 0, 0)), mask))
    border_col = (*_hex_to_rgb('#38bdf8' if hover else BORDER), 255)
    ImageDraw.Draw(img).line(poly + [poly[0]], fill=border_col, width=max(1, ss))

    img = img.resize((w, h), Image.Resampling.LANCZOS)
    photo = ImageTk.PhotoImage(img, master=widget)
    cache[key] = photo
    return photo


class TacticalStatCard(tk.Canvas):
    """Chamfered ACG KPI telemetry card with bold legible typography and hover highlight."""

    def __init__(self, master, code, title, sub='', accent=BLUE, command=None, scale=1, **kwargs):
        try:
            bg = master.cget('bg')
        except tk.TclError:
            bg = BG
        super().__init__(master, height=int(round(80 * scale)), bg=bg,
                         highlightthickness=0, bd=0, cursor='hand2' if command else 'arrow', **kwargs)
        self.code = code
        self.title = title
        self.sub = sub
        self.accent = accent
        self.command = command
        self.scale = scale
        self.value = '0'
        self.hover = False
        self._photo = None
        self.bind('<Configure>', lambda _: self.draw())
        if command:
            self.bind('<Enter>', lambda _: self._set_hover(True))
            self.bind('<Leave>', lambda _: self._set_hover(False))
            self.bind('<Button-1>', lambda _: self.command())

    def _set_hover(self, state):
        if self.hover != state:
            self.hover = state
            self.draw()

    def set_value(self, value):
        val = str(value)
        if self.value != val:
            self.value = val
            self.draw()

    def configure(self, cnf=None, **kwargs):
        if 'text' in kwargs:
            self.set_value(kwargs.pop('text'))
        if kwargs or cnf:
            return super().configure(cnf, **kwargs)
        return None

    config = configure

    def draw(self):
        self.delete('all')
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 10 or h < 10:
            return
        if HAS_PIL:
            self._photo = _render_stat_card_bg(self, w, h, self.accent, super().cget('bg'), self.hover, self.scale)
            self.create_image(0, 0, anchor='nw', image=self._photo)
        else:
            self.create_rectangle(1, 1, w - 1, h - 1, fill=SURFACE, outline=BORDER)

        p = lambda v: int(round(v * self.scale))
        self.create_text(
            p(16), p(14), anchor='nw', text=self.code,
            fill=self.accent, font=('Consolas', 9, 'bold'),
        )
        self.create_text(
            p(16) + p(42), p(12), anchor='nw', text=self.title,
            fill=INK_SOFT, font=('Microsoft YaHei UI', 10, 'bold'),
        )
        self.create_text(
            p(16), h - p(10), anchor='sw', text=self.value,
            fill=INK, font=('Consolas', 22, 'bold'),
        )
        if self.sub:
            self.create_text(
                w - p(14), h - p(13), anchor='se', text=self.sub,
                fill=SUBTLE, font=('Consolas', 8, 'bold'),
            )


class TacticalRadarWidget(tk.Canvas):
    """Dark-theme holographic ACG mini-radar display for the sidebar tactical rail."""

    def __init__(self, master, scale=1, width=186, height=116, **kwargs):
        try:
            bg = master.cget('bg')
        except tk.TclError:
            bg = SIDEBAR
        super().__init__(master, width=int(round(width * scale)), height=int(round(height * scale)),
                         bg=bg, highlightthickness=0, bd=0, **kwargs)
        self.scale = scale
        self._total = 0
        self._online = 0
        self._scanning = False
        self._photo = None
        self.bind('<Configure>', lambda _: self.draw())

    def update_state(self, total, online, scanning=False):
        if (self._total, self._online, self._scanning) != (total, online, scanning):
            self._total, self._online, self._scanning = total, online, scanning
            self.draw()

    def draw(self):
        self.delete('all')
        w = self.winfo_width() if self.winfo_width() > 1 else int(float(super().cget('width')))
        h = self.winfo_height() if self.winfo_height() > 1 else int(float(super().cget('height')))
        if w < 20 or h < 20:
            return
        p = lambda v: int(round(v * self.scale))
        if HAS_PIL:
            key = ('mini_radar', w, h, self._total, self._online, self._scanning)
            cache = _root_cache(self)
            photo = cache.get(key)
            if photo is None:
                ss = 2
                sw, sh = w * ss, h * ss
                img = Image.new('RGBA', (sw, sh), (*_hex_to_rgb(SIDEBAR), 255))
                pad = ss
                cut = int(10 * self.scale * ss)
                poly = _chamfer_polygon(pad, pad, sw - pad - 1, sh - pad - 1, cut_tr=cut, cut_bl=cut)
                d = ImageDraw.Draw(img)
                d.polygon(poly, fill=(*_hex_to_rgb('#142038'), 255))

                # Properly alpha-composited subtle grid & radar arcs (never overwrites alpha!)
                ov = Image.new('RGBA', (sw, sh), (0, 0, 0, 0))
                od = ImageDraw.Draw(ov)
                step = int(18 * self.scale * ss)
                for gx in range(step, sw - pad, step):
                    od.line([gx, pad + 2, gx, sh - pad - 2], fill=(56, 189, 248, 18), width=1)
                for gy in range(step, sh - pad, step):
                    od.line([pad + 2, gy, sw - pad - 2, gy], fill=(56, 189, 248, 18), width=1)

                cx = int(sw * 0.68)
                cy = int(sh * 0.54)
                max_r = int(min(sw * 0.25, sh * 0.38))
                sweep_color = (16, 185, 129) if self._scanning else (14, 165, 233)
                for i in range(18):
                    a0 = -50 - (i + 1) * 3
                    alpha = int(8 + 72 * (1 - i / 18.0) ** 1.6)
                    od.pieslice([cx - max_r, cy - max_r, cx + max_r, cy + max_r],
                                start=a0, end=a0 + 4, fill=(*sweep_color, alpha))
                for frac in (1.0, 0.65, 0.34):
                    rr = int(max_r * frac)
                    od.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(56, 189, 248, 76), width=ss)
                od.line([cx - max_r, cy, cx + max_r, cy], fill=(56, 189, 248, 38), width=1)
                od.line([cx, cy - max_r, cx, cy + max_r], fill=(56, 189, 248, 38), width=1)
                ang = math.radians(-50)
                od.line([cx, cy, cx + math.cos(ang) * max_r, cy + math.sin(ang) * max_r],
                        fill=(186, 230, 253, 215), width=max(2, ss))
                blip_coords = [(-0.55, -0.35), (0.45, -0.45), (0.52, 0.42), (-0.42, 0.52), (0.15, -0.68), (-0.65, 0.12)]
                shown = min(len(blip_coords), max(1, self._total))
                for idx in range(shown):
                    bx_f, by_f = blip_coords[idx]
                    bx, by = cx + bx_f * max_r, cy + by_f * max_r
                    col = (52, 211, 153, 255) if idx < self._online else (96, 165, 250, 225)
                    r_b = max(2, int(2.6 * self.scale * ss))
                    od.ellipse([bx - r_b, by - r_b, bx + r_b, by + r_b], fill=col)
                od.ellipse([cx - ss * 2, cy - ss * 2, cx + ss * 2, cy + ss * 2], fill=(255, 255, 255, 245))

                mask = Image.new('L', (sw, sh), 0)
                ImageDraw.Draw(mask).polygon(poly, fill=255)
                img = Image.alpha_composite(img, Image.composite(ov, Image.new('RGBA', (sw, sh), (0, 0, 0, 0)), mask))
                ImageDraw.Draw(img).line(poly + [poly[0]], fill=(*_hex_to_rgb('#284068'), 255), width=ss)

                img = img.resize((w, h), Image.Resampling.LANCZOS)
                photo = ImageTk.PhotoImage(img, master=self)
                cache[key] = photo
            self._photo = photo
            self.create_image(0, 0, anchor='nw', image=photo)

        status_txt = 'SCANNING' if self._scanning else 'STANDBY'
        status_col = '#34d399' if self._scanning else '#38bdf8'
        self.create_text(p(12), p(11), anchor='nw', text='RADAR // HUD', fill='#7dd3fc', font=('Consolas', 8, 'bold'))
        self.create_text(p(12), p(28), anchor='nw', text=status_txt, fill=status_col, font=('Consolas', 8, 'bold'))
        self.create_text(p(12), h - p(34), anchor='nw', text=f'ONLINE {self._online}/{self._total}',
                         fill='#e2ecfa', font=('Consolas', 9, 'bold'))
        self.create_text(p(12), h - p(18), anchor='nw', text='LAN SECTOR', fill='#7b93b8', font=('Consolas', 7, 'bold'))


class InspectorBanner(tk.Canvas):
    """Holographic dark-blue ACG banner header for the right-side live device inspector."""

    def __init__(self, master, scale=1, height=96, **kwargs):
        super().__init__(master, height=int(round(height * scale)), bg=SURFACE,
                         highlightthickness=0, bd=0, **kwargs)
        self.scale = scale
        self._title = '未选择设备'
        self._subtitle = '请在左侧列表点击任意设备'
        self._badge = 'READY'
        self._badge_color = SKY
        self._icon_kind = 'network'
        self._bg_photo = None
        self._icon_photo = None
        self.bind('<Configure>', lambda _: self.draw())

    def set_info(self, title, subtitle, badge, badge_color, icon_kind):
        state = (title, subtitle, badge, badge_color, icon_kind)
        if getattr(self, '_state', None) != state:
            self._state = state
            self._title, self._subtitle, self._badge, self._badge_color, self._icon_kind = state
            self.draw()

    def draw(self):
        self.delete('all')
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 20 or h < 20:
            return
        p = lambda v: int(round(v * self.scale))

        if HAS_PIL:
            key = ('insp_banner_light', w, h, self._badge_color)
            cache = _root_cache(self)
            photo = cache.get(key)
            if photo is None:
                # Clear Sky-White to Soft Azure gradient (Blue Archive clean glass aesthetic)
                img = Image.new('RGBA', (w, h), (242, 248, 255, 255))
                px = img.load()
                ar, ag, ab = _hex_to_rgb(self._badge_color)
                for y in range(h):
                    ty = y / max(1, h - 1)
                    for x in range(w):
                        tx = x / max(1, w - 1)
                        t = 0.78 * tx + 0.22 * ty
                        r = int(246 + (206 - 246) * t)
                        g = int(250 + (232 - 250) * t)
                        b = int(255 + (254 - 255) * t)
                        px[x, y] = (r, g, b, 255)
                # Subtle alpha-composited tactical grid + concentric arcs on light sky gradient
                ov = Image.new('RGBA', (w, h), (0, 0, 0, 0))
                od = ImageDraw.Draw(ov)
                step = max(14, int(round(18 * self.scale)))
                for gx in range(step, w, step):
                    od.line([gx, 0, gx, h], fill=(37, 99, 235, 20), width=1)
                for gy in range(step, h, step):
                    od.line([0, gy, w, gy], fill=(37, 99, 235, 20), width=1)
                cx, cy = int(w * 0.94), int(h * 0.16)
                for rr, alp in ((int(h * 0.45), 46), (int(h * 0.82), 34), (int(h * 1.18), 22)):
                    od.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(37, 99, 235, alp), width=1)
                # Subtle diagonal translucent highlight band on right side
                od.polygon([(int(w * 0.72), 0), (int(w * 0.86), 0), (int(w * 0.74), h), (int(w * 0.60), h)],
                           fill=(255, 255, 255, 72))
                # Soft bottom accent bar
                od.rectangle([0, h - max(2, int(2 * self.scale)), w, h], fill=(ar, ag, ab, 210))
                img = Image.alpha_composite(img, ov)
                photo = ImageTk.PhotoImage(img, master=self)
                cache[key] = photo
            self._bg_photo = photo
            self.create_image(0, 0, anchor='nw', image=photo)

            px_icon = max(24, int(round(46 * self.scale)))
            pal = {
                'nas': (TEAL, '#ffffff'), 'computer': (BLUE, '#ffffff'),
                'router': (AMBER, '#ffffff'), 'iot': (CORAL, '#ffffff'),
                'local': (SKY, '#ffffff'), 'mobile': ('#7c3aed', '#ffffff'),
                'network': (BLUE, '#ffffff'),
            }
            fg, tint = pal.get(self._icon_kind, (BLUE, '#ffffff'))
            ikey = ('insp_icon_v2', self._icon_kind, px_icon)
            iphoto = cache.get(ikey)
            if iphoto is None:
                glyph = _draw_glyph_pil(self._icon_kind, px_icon, fg, tint)
                iphoto = ImageTk.PhotoImage(glyph, master=self)
                cache[ikey] = iphoto
            self._icon_photo = iphoto
            self.create_image(p(14), h // 2, anchor='w', image=iphoto)
        else:
            self.create_rectangle(0, 0, w, h, fill=SURFACE_ALT, outline='')

        tx = p(70)
        self.create_text(tx, p(13), anchor='nw', text='TARGET // INSPECTOR', fill='#1d4ed8',
                         font=('Consolas', 8, 'bold'))
        title_show = self._title if len(self._title) <= 16 else self._title[:15] + '…'
        self.create_text(tx, p(30), anchor='nw', text=title_show, fill=INK,
                         font=('Microsoft YaHei UI', 13, 'bold'))
        sub_show = self._subtitle if len(self._subtitle) <= 22 else self._subtitle[:21] + '…'
        self.create_text(tx, p(58), anchor='nw', text=sub_show, fill='#334e73',
                         font=('Microsoft YaHei UI', 9, 'bold'))
        bw = max(p(58), int(round((14 + 7.5 * len(self._badge)) * self.scale)))
        bh = p(22)
        bx2 = w - p(12)
        bx1 = bx2 - bw
        by1 = p(11)
        rounded(self, bx1, by1, bx2, by1 + bh, p(5), fill=self._badge_color, outline='')
        self.create_text((bx1 + bx2) / 2, by1 + bh / 2, text=self._badge, fill='#ffffff',
                         font=('Microsoft YaHei UI', 8, 'bold'))


class TacticalAccentBar(tk.Canvas):
    """Minimal Japanese ACG diagonal slash strip."""

    def __init__(self, master, color='#b8d2ef', width=68, height=12, scale=1, **kwargs):
        try:
            bg = master.cget('bg')
        except tk.TclError:
            bg = BG
        super().__init__(master, width=int(round(width * scale)), height=int(round(height * scale)),
                         bg=bg, highlightthickness=0, bd=0, **kwargs)
        self._color = color
        self._scale = scale
        self.bind('<Configure>', lambda _: self.draw())
        self.draw()

    def draw(self):
        self.delete('all')
        w = self.winfo_width() if self.winfo_width() > 1 else int(float(super().cget('width')))
        h = self.winfo_height() if self.winfo_height() > 1 else int(float(super().cget('height')))
        step = max(6, int(round(9 * self._scale)))
        thick = max(2, int(round(3 * self._scale)))
        x = int(round(6 * self._scale))
        while x < w - 2:
            self.create_polygon(x, h - 1, x + thick, h - 1, x + thick + h * 0.55, 1, x + h * 0.55, 1,
                                fill=self._color, outline='')
            x += step


class AutoScrollbar(ttk.Scrollbar):
    """Scrollbar that automatically hides itself when all content fits."""

    def set(self, lo, hi):
        try:
            if float(lo) <= 0.0 and float(hi) >= 1.0:
                self.grid_remove()
            else:
                self.grid()
        except (ValueError, tk.TclError):
            pass
        super().set(lo, hi)


class SoftButton(tk.Canvas):
    # variant: (base_fill, hover_fill, fg, border, hover_border, accent_bar, is_dark)
    COLORS = {
        'primary':      ('#2563eb', '#1d4ed8', '#ffffff', '#1d4ed8', '#38bdf8', '#38bdf8', True),
        'secondary':    ('#e3effe', '#d1e5fe', '#1546c4', '#93c5fd', '#2563eb', '',        False),
        'plain':        ('#ffffff', '#f0f7ff', '#16253b', '#c6daf1', '#3b82f6', '',        False),
        'ghost':        ('#e8f0fa', '#dae7f7', '#253954', '',        '',        '',        False),
        'nas':          ('#e2faf3', '#c8f5e7', '#00735a', '#7de0c5', '#009676', '',        False),
        'router':       ('#fff5db', '#fee8b3', '#a35600', '#f9cf71', '#d97706', '',        False),
        'iot':          ('#ffede8', '#ffdbd1', '#c73a1d', '#ffb4a1', '#e65032', '',        False),
        'danger':       ('#feecec', '#fddada', '#c81e1e', '#f8b4b4', '#dc2626', '',        False),
        'danger_solid': ('#ef4444', '#dc2626', '#ffffff', '#dc2626', '#fca5a5', '#fecaca', True),
        'dark':         ('#101828', '#1a2944', '#d8e6fa', '',        '#334f7d', '',        True),
        'dark_tool':    ('#162238', '#203252', '#d8e6fa', '#263a5c', '#38bdf8', '',        True),
        'dark_active':  ('#1c335c', '#233f70', '#ffffff', '#38bdf8', '#7dd3fc', '#38bdf8', True),
    }

    def __init__(self, master, text='', command=None, variant='plain', width=104,
                 height=36, scale=1, state='normal', radius=8, align='center',
                 badge='', prefix='', font_size=10, bold=True, **kwargs):
        try:
            bg = master.cget('bg')
        except tk.TclError:
            bg = 'white'
        super().__init__(master, width=int(round(width * scale)), height=int(round(height * scale)),
                         bg=bg, highlightthickness=0, bd=0, takefocus=1, **kwargs)
        self.text = text
        self.command = command
        self.variant = variant
        self.state_value = state
        self.scale = scale
        self.radius = radius
        self.align = align
        self.badge = str(badge) if badge != '' else ''
        self.prefix = prefix
        self.font_size = font_size
        self.bold = bold
        self.hover = False
        self.pressed = False
        self._bg_photo = None
        self.bind('<Configure>', lambda _: self.draw())
        self.bind('<Enter>', lambda _: self.enter(True))
        self.bind('<Leave>', lambda _: self.enter(False))
        self.bind('<ButtonPress-1>', self._on_press)
        self.bind('<ButtonRelease-1>', self._on_release)
        self.bind('<Return>', lambda _: self.invoke())
        self.bind('<space>', lambda _: self.invoke())
        self.bind('<FocusIn>', lambda _: self.draw())
        self.bind('<FocusOut>', lambda _: self.draw())
        self.draw()

    def enter(self, hover):
        changed = self.hover != hover or (not hover and self.pressed)
        self.hover = hover
        if not hover:
            self.pressed = False
        if changed:
            self.draw()

    def _on_press(self, _):
        if self.state_value != 'disabled':
            self.pressed = True
            self.draw()

    def _on_release(self, event):
        was_pressed = self.pressed
        self.pressed = False
        self.draw()
        if was_pressed and self.state_value != 'disabled':
            if 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height():
                self.invoke()

    def configure(self, cnf=None, **kwargs):
        changed = False
        for key, attr in (
            ('text', 'text'),
            ('command', 'command'),
            ('state', 'state_value'),
            ('variant', 'variant'),
            ('badge', 'badge'),
            ('prefix', 'prefix'),
            ('align', 'align'),
        ):
            if key in kwargs:
                val = kwargs.pop(key)
                if attr == 'badge':
                    val = str(val) if val not in ('', None) else ''
                if getattr(self, attr, None) != val:
                    setattr(self, attr, val)
                    changed = True
        if 'bg' in kwargs or 'background' in kwargs:
            changed = True
        result = super().configure(cnf, **kwargs)
        if changed:
            self.draw()
        return result

    config = configure

    def cget(self, key):
        if key == 'state' and hasattr(self, 'state_value'):
            return self.state_value
        return super().cget(key)

    def draw(self):
        self.delete('all')
        base, hover_fill, fg, border, hover_border, accent, is_dark = self.COLORS.get(
            self.variant, self.COLORS['plain']
        )
        disabled = self.state_value == 'disabled'
        if disabled:
            fill = '#eef3fa' if not is_dark else '#162033'
            bdr = '#d4e1f0' if border else ''
            color = '#7b90ad'
            accent = ''
        else:
            fill = hover_fill if (self.hover or self.pressed) else base
            bdr = (hover_border or border) if (self.hover or self.pressed) else border
            color = fg

        w = self.winfo_width() if self.winfo_width() > 1 else int(float(super().cget('width')))
        h = self.winfo_height() if self.winfo_height() > 1 else int(float(super().cget('height')))
        w, h = max(4, w), max(4, h)
        focused = self.focus_get() == self
        bg = super().cget('bg')

        if HAS_PIL:
            self._bg_photo = _render_tactical_pill(
                self, w, h, self.radius * self.scale, fill, bdr, bg, accent,
                focused, self.hover and not disabled, self.pressed, is_dark, self.scale,
            )
            self.create_image(0, 0, anchor='nw', image=self._bg_photo)
        else:
            rounded(self, 1, 1, w - 1, h - 1, self.radius * self.scale, fill=fill, outline=bdr)

        weight = 'bold' if self.bold else 'normal'
        dy = int(round(1 * self.scale)) if self.pressed else 0
        if self.align == 'left':
            pad_x = int(round(14 * self.scale))
            if self.prefix:
                pcol = '#38bdf8' if self.variant == 'dark_active' else '#6889b8'
                self.create_text(
                    pad_x, h / 2 + dy, anchor='w', text=self.prefix,
                    fill=pcol, font=('Consolas', 9, 'bold'),
                )
                pad_x += int(round(24 * self.scale))
            self.create_text(
                pad_x, h / 2 + dy, anchor='w', text=self.text, fill=color,
                font=('Microsoft YaHei UI', self.font_size, weight),
            )
            if self.badge:
                badge_bg = '#0ea5e9' if self.variant == 'dark_active' else '#203252'
                badge_fg = '#ffffff' if self.variant == 'dark_active' else '#c2d6f2'
                bw = max(int(round(26 * self.scale)), int(round((14 + 7.5 * len(self.badge)) * self.scale)))
                bh = int(round(21 * self.scale))
                bx2 = w - int(round(10 * self.scale))
                bx1 = bx2 - bw
                by1 = (h - bh) / 2 + dy
                by2 = by1 + bh
                rounded(self, bx1, by1, bx2, by2, 5 * self.scale, fill=badge_bg, outline='')
                self.create_text(
                    (bx1 + bx2) / 2, h / 2 + dy, text=self.badge, fill=badge_fg,
                    font=('Consolas', 9, 'bold'),
                )
        else:
            self.create_text(
                w / 2, h / 2 + dy, text=self.text, fill=color,
                font=('Microsoft YaHei UI', self.font_size, weight),
            )
        super().configure(cursor='arrow' if disabled else 'hand2')

    def invoke(self):
        if self.state_value != 'disabled' and self.command:
            return self.command()


def _draw_glyph_pil(kind, px, fg, bg_tint):
    """Render an anti-aliased chamfered badge with crisp tactical device glyph."""
    ss = 3
    s = px * ss
    img = Image.new('RGBA', (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    n = lambda v: v * s / 48.0
    lw = max(2, int(round(n(2.5))))
    poly = _chamfer_polygon(n(2), n(2), n(46), n(46), cut_tl=n(9), cut_br=n(9))
    d.polygon(poly, fill=(*_hex_to_rgb(bg_tint), 255))
    d.line(poly + [poly[0]], fill=(*_hex_to_rgb(fg), 85), width=max(1, ss))
    col = (*_hex_to_rgb(fg), 255)

    if kind == 'nas':
        d.rounded_rectangle([n(13), n(10), n(35), n(38)], radius=int(n(3)), outline=col, width=lw)
        d.line([n(18), n(18), n(30), n(18)], fill=col, width=lw)
        d.line([n(18), n(25), n(30), n(25)], fill=col, width=lw)
        d.ellipse([n(27), n(30.5), n(31), n(34.5)], fill=col)
        d.line([n(18), n(32.5), n(23), n(32.5)], fill=col, width=lw)
    elif kind == 'computer':
        d.rounded_rectangle([n(10), n(12), n(38), n(31)], radius=int(n(3)), outline=col, width=lw)
        d.line([n(24), n(31), n(24), n(37)], fill=col, width=lw)
        d.line([n(16), n(37), n(32), n(37)], fill=col, width=lw)
    elif kind == 'router':
        d.rounded_rectangle([n(9), n(26), n(39), n(37)], radius=int(n(3)), outline=col, width=lw)
        d.line([n(16), n(26), n(16), n(14)], fill=col, width=lw)
        d.line([n(32), n(26), n(32), n(16)], fill=col, width=lw)
        d.arc([n(10), n(9), n(22), n(20)], start=210, end=330, fill=col, width=max(1, lw - 1))
        for cx in (16, 23, 32):
            d.ellipse([n(cx - 1.5), n(30), n(cx + 1.5), n(33)], fill=col)
    elif kind == 'iot':
        d.line([n(19), n(10), n(19), n(17)], fill=col, width=lw)
        d.line([n(29), n(10), n(29), n(17)], fill=col, width=lw)
        d.rounded_rectangle([n(14), n(17), n(34), n(31)], radius=int(n(4)), outline=col, width=lw)
        d.line([n(24), n(31), n(24), n(39)], fill=col, width=lw)
        d.ellipse([n(22), n(22), n(26), n(26)], fill=col)
    elif kind == 'local':
        d.rounded_rectangle([n(11), n(12), n(37), n(30)], radius=int(n(3)), outline=col, width=lw)
        d.line([n(8), n(35), n(40), n(35)], fill=col, width=lw)
        d.ellipse([n(22), n(19), n(26), n(23)], fill=col)
    elif kind == 'mobile':
        d.rounded_rectangle([n(16), n(9), n(32), n(39)], radius=int(n(3)), outline=col, width=lw)
        d.ellipse([n(22.5), n(33), n(25.5), n(36)], fill=col)
    else:
        d.ellipse([n(11), n(11), n(37), n(37)], outline=(*_hex_to_rgb(fg), 130), width=max(1, lw - 1))
        d.ellipse([n(17), n(17), n(31), n(31)], outline=(*_hex_to_rgb(fg), 180), width=max(1, lw - 1))
        d.line([n(24), n(24), n(33), n(14)], fill=col, width=lw)
        d.ellipse([n(21.5), n(21.5), n(26.5), n(26.5)], fill=col)
        d.ellipse([n(31), n(12), n(35.5), n(16.5)], fill=col)

    return img.resize((px, px), Image.Resampling.LANCZOS)


def brand_badge(master, size=40, bg=SIDEBAR, scale=1):
    """Render the high-resolution compass-halo app logo onto a Tk Label."""
    px = max(16, int(round(size * scale)))
    if HAS_PIL:
        bg_hex = _resolve_color(master, bg)
        cache = _root_cache(master)
        key = ('brand', px, bg_hex)
        photo = cache.get(key)
        if photo is None:
            ico = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent / 'assets')) / 'app.ico'
            base = Image.new('RGBA', (px, px), (*_hex_to_rgb(bg_hex), 255))
            if ico.exists():
                try:
                    with Image.open(ico) as src:
                        src = src.convert('RGBA').resize((px, px), Image.Resampling.LANCZOS)
                        base = Image.alpha_composite(base, src)
                except OSError:
                    base = Image.alpha_composite(base, _draw_glyph_pil('network', px, '#ffffff', BLUE))
            else:
                base = Image.alpha_composite(base, _draw_glyph_pil('network', px, '#ffffff', BLUE))
            photo = ImageTk.PhotoImage(base, master=master)
            cache[key] = photo
        lbl = tk.Label(master, image=photo, bg=bg, bd=0, highlightthickness=0)
        lbl._photo = photo
        return lbl
    return device_icon(master, kind='network', size=size, bg=bg, accent=BLUE, scale=scale)


def device_icon(master, kind='network', size=42, bg='white', accent=BLUE, scale=1):
    px = max(16, int(round(size * scale)))
    palette = {
        'nas':      (TEAL,   '#e2faf3'),
        'computer': (BLUE,   '#e3effe'),
        'router':   (AMBER,  '#fff5db'),
        'iot':      (CORAL,  '#ffede8'),
        'local':    (SKY,    '#e0f2fe'),
        'mobile':   ('#7c3aed', '#f5f3ff'),
        'network':  (accent, '#e3effe' if accent == BLUE else '#e2faf3'),
    }
    fg, tint = palette.get(kind, (accent, '#eef3fa'))
    if HAS_PIL:
        bg_hex = _resolve_color(master, bg)
        cache = _root_cache(master)
        key = ('dev_icon', kind, px, fg, tint, bg_hex)
        photo = cache.get(key)
        if photo is None:
            canvas_img = Image.new('RGBA', (px, px), (*_hex_to_rgb(bg_hex), 255))
            canvas_img = Image.alpha_composite(canvas_img, _draw_glyph_pil(kind, px, fg, tint))
            photo = ImageTk.PhotoImage(canvas_img, master=master)
            cache[key] = photo
        lbl = tk.Label(master, image=photo, bg=bg, bd=0, highlightthickness=0)
        lbl._photo = photo
        return lbl

    c = tk.Canvas(master, width=px, height=px, bg=bg, highlightthickness=0)
    n = lambda v: v * px / 48
    rounded(c, n(1), n(1), n(47), n(47), n(10), fill=tint, outline=fg)
    return c


def make_tree_icons(root, scale=1):
    """Build crisp Treeview row icons cached on the Tk root."""
    if not HAS_PIL:
        return {}
    px = max(18, int(round(24 * scale)))
    specs = {
        'nas':      (TEAL,      '#e2faf3'),
        'computer': (BLUE,      '#e3effe'),
        'router':   (AMBER,     '#fff5db'),
        'iot':      (CORAL,     '#ffede8'),
        'local':    (SKY,       '#e0f2fe'),
        'mobile':   ('#7c3aed', '#f5f3ff'),
        'other':    ('#475569', '#eef3fa'),
    }
    cache = _root_cache(root)
    result = {}
    for kind, (fg, tint) in specs.items():
        key = ('tree_icon', kind, px)
        photo = cache.get(key)
        if photo is None:
            glyph = _draw_glyph_pil(kind if kind != 'other' else 'network', px, fg, tint)
            photo = ImageTk.PhotoImage(glyph, master=root)
            cache[key] = photo
        result[kind] = photo
    return result
