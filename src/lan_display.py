"""Monitor metrics, responsive desktop layout, and modern device inspector."""
import ctypes as C
from ctypes import wintypes as W
from dataclasses import dataclass
import tkinter as tk
from tkinter import ttk
from lan_inventory import display_time, mac_vendor
from lan_widgets import (
    SoftButton, device_icon, style_window_frame, center_dialog,
    BG, SURFACE, BORDER, INK, MUTED, SUBTLE, BLUE, TEAL, AMBER,
)


def enable_monitor_dpi():
    try:
        user = C.windll.user32
        user.SetProcessDpiAwarenessContext.argtypes = [C.c_void_p]
        user.SetProcessDpiAwarenessContext(C.c_void_p(-4))
        user.SetThreadDpiAwarenessContext.argtypes = [C.c_void_p]
        user.SetThreadDpiAwarenessContext.restype = C.c_void_p
        user.SetThreadDpiAwarenessContext(C.c_void_p(-4))
    except (OSError, AttributeError):
        try:
            C.windll.shcore.SetProcessDpiAwareness(2)
        except (OSError, AttributeError):
            pass


def monitor_metrics(app):
    class MonitorInfo(C.Structure):
        _fields_ = [('size', W.DWORD), ('monitor', W.RECT), ('work', W.RECT), ('flags', W.DWORD)]
    try:
        user = C.windll.user32
        user.GetAncestor.argtypes = [W.HWND, W.UINT]
        user.GetAncestor.restype = W.HWND
        hwnd = user.GetAncestor(app.winfo_id(), 2)
        user.MonitorFromWindow.argtypes = [W.HWND, W.DWORD]
        user.MonitorFromWindow.restype = W.HANDLE
        handle = user.MonitorFromWindow(hwnd, 2)
        user.GetMonitorInfoW.argtypes = [W.HANDLE, C.POINTER(MonitorInfo)]
        info = MonitorInfo()
        info.size = C.sizeof(info)
        if not user.GetMonitorInfoW(handle, C.byref(info)):
            raise OSError('Monitor metrics unavailable')
        user.GetDpiForWindow.argtypes = [W.HWND]
        user.GetDpiForWindow.restype = W.UINT
        dpi = user.GetDpiForWindow(hwnd) or 96
        r = info.work
        return (r.left, r.top, r.right, r.bottom), dpi
    except (AttributeError, OSError):
        return (0, 0, app.winfo_screenwidth(), app.winfo_screenheight()), round(float(app.tk.call('tk', 'scaling')) * 72)


def fit_geometry(work, scale):
    left, top, right, bottom = work
    available_w = max(1, right - left - 24)
    # Leave room for the caption and bottom resize border as well as the taskbar.
    available_h = max(1, bottom - top - round(46 * scale))
    width = min(round(1300 * scale), available_w)
    height = min(round(840 * scale), available_h)
    minimum = (min(round(900 * scale), available_w), min(round(560 * scale), available_h))
    return width, height, left + (right - left - width) // 2, top + 8, minimum


@dataclass(frozen=True)
class LayoutMode:
    compact: bool
    tiny: bool
    narrow: bool
    hide_sidebar: bool
    show_stats: bool
    show_inspector: bool
    show_radar: bool
    row_height: int


def layout_mode(width, height, scale):
    width, height = width / scale, height / scale
    compact = height < 1000 or width < 1180
    tiny = height < 760
    show_stats = height >= 640 and width >= 880
    show_inspector = width >= 1120 and height >= 600
    show_radar = height >= 700
    row_height = 30 if height < 520 else (35 if tiny else (46 if compact else 50))
    return LayoutMode(compact, tiny, width < 1160, width < 940, show_stats, show_inspector, show_radar, row_height)


class ResponsiveDisplay:
    def init_display(self):
        self._layout_id = None
        self._monitor_id = None
        self._layout_mode = None
        self._monitor_work, self._monitor_dpi = monitor_metrics(self)
        style_window_frame(self)
        self.bind('<Configure>', self._window_changed, add='+')
        self._layout_id = self.after_idle(self.adapt_layout)
        self._monitor_id = self.after(750, self.check_monitor)

    def _window_changed(self, event):
        if event.widget is self:
            if self._layout_id is not None:
                self.after_cancel(self._layout_id)
            self._layout_id = self.after(70, self.adapt_layout)

    def check_monitor(self):
        self._monitor_id = None
        work, dpi = monitor_metrics(self)
        previous = self._monitor_work
        self._monitor_work = work
        if dpi != self._monitor_dpi:
            self._monitor_dpi = dpi
            self.rebuild_for_dpi(dpi)
        if work != previous:
            self.fit_current_monitor()
        self._monitor_id = self.after(750, self.check_monitor)

    def fit_current_monitor(self):
        work, _ = monitor_metrics(self)
        w, h, x, y, minimum = fit_geometry(work, self.ui_scale)
        self.minsize(*minimum)
        if self.state() != 'zoomed':
            left, top, right, bottom = work
            current_w = min(self.winfo_width(), right - left - 24)
            current_h = min(self.winfo_height(), bottom - top - round(46 * self.ui_scale))
            current_x = max(left, min(self.winfo_x(), right - current_w - 12))
            current_y = max(top, min(self.winfo_y(), bottom - current_h - round(36 * self.ui_scale)))
            self.geometry(f'{current_w}x{current_h}{current_x:+d}{current_y:+d}')
        self.adapt_layout()

    def rebuild_for_dpi(self, dpi):
        selected = self.tree.selection()
        nic = self.nic.current()
        current_filter = self.filter_mode
        progress = (self.progress.cget('maximum'), self.progress.cget('value'))
        yview = self.tree.yview()
        if getattr(self, '_overlay_id', None) is not None:
            self.after_cancel(self._overlay_id)
        if getattr(self, '_search_trace', None):
            self.search_text.trace_remove('write', self._search_trace)
        for widget in self.winfo_children():
            if not isinstance(widget, tk.Toplevel):
                widget.destroy()
        self.tk.call('tk', 'scaling', dpi / 72)
        self.ui_scale = dpi / 96
        self._layout_mode = None
        self._styles()
        self._build()
        self.nic['values'] = [f'{a.address}  ·  {a.name}' for a in self.interfaces]
        if 0 <= nic < len(self.interfaces):
            self.nic.current(nic)
            self.update_sidebar_network()
        self.set_filter(current_filter)
        self.progress.configure(maximum=progress[0], value=progress[1])
        self.set_busy(self.running)
        if selected and self.tree.exists(selected[0]):
            self.tree.selection_set(selected[0])
            self.details()
        if yview:
            self.tree.yview_moveto(yview[0])
        self.fit_current_monitor()

    def adapt_layout(self):
        if self._layout_id is not None:
            self.after_cancel(self._layout_id)
        self._layout_id = None
        if not self.winfo_exists() or self.winfo_width() < 100:
            return
        p = lambda v: round(v * self.ui_scale)
        mode = layout_mode(self.winfo_width(), self.winfo_height(), self.ui_scale)
        refs = self.layout_refs
        if mode != self._layout_mode:
            self._layout_mode = mode
            pad_x = 12 if mode.compact else 24
            pad_y = 8 if mode.tiny else (12 if mode.compact else 18)
            refs['main'].configure(padx=p(pad_x), pady=p(pad_y))
            refs['top'].grid_configure(pady=(0, p(6 if mode.tiny else 12)))
            refs['title'].configure(font=('Microsoft YaHei UI', 15 if mode.tiny else 18, 'bold'))
            if mode.tiny and not mode.show_stats:
                refs['subtitle'].pack_forget()
            else:
                refs['subtitle'].pack(anchor='w', pady=(p(2), 0))

            if mode.show_stats:
                refs['stats'].grid(row=1, column=0, sticky='ew', pady=(0, p(12)))
            else:
                refs['stats'].grid_remove()
            if hasattr(self, 'render'):
                self.after_idle(self._sync_summary_text)

            if 'inspector' in refs:
                if mode.show_inspector:
                    refs['inspector'].configure(width=p(326 if self.winfo_width() / self.ui_scale >= 1260 else 298))
                    refs['inspector'].grid(row=0, column=1, sticky='nsew', padx=(p(14), 0))
                    # Avoid duplicating single-device buttons & summary strip when Inspector is visible.
                    for key in ('探测', '编辑', '详情'):
                        if key in refs:
                            refs[key].pack_forget()
                    if 'detail_sep' in refs:
                        refs['detail_sep'].grid_remove()
                    refs['detail_bar'].grid_remove()
                else:
                    refs['inspector'].grid_remove()
                    for key in ('详情', '编辑', '探测'):
                        if key in refs and not refs[key].winfo_ismapped():
                            refs[key].pack(side='right', padx=(0, p(6)), before=refs['探测全部'])
                    if 'detail_sep' in refs:
                        refs['detail_sep'].grid(row=4, column=0, sticky='ew')
                    refs['detail_bar'].grid(row=5, column=0, sticky='ew')

            if 'side_radar' in refs:
                if mode.show_radar:
                    refs['side_radar'].pack(fill='x', pady=(0, p(10)), before=refs['side_net_card'])
                else:
                    refs['side_radar'].pack_forget()
            if 'side_tools' in refs:
                if mode.tiny:
                    refs['side_tools'].pack_forget()
                else:
                    refs['side_tools'].pack(fill='x', pady=(p(10), 0))

            refs['scan'].configure(padx=p(10 if mode.compact else 16), pady=p(7 if mode.compact else 12))
            if refs['scan'].grid_info():
                refs['scan'].grid_configure(pady=(0, p(10)))
            if mode.tiny:
                refs['nic_info'].pack_forget()
                refs['scan_hint'].pack_forget()
                self.retry_check.pack(in_=refs['nic_line'], side='right', padx=(p(8), 0))
            else:
                refs['nic_info'].pack(anchor='w', pady=(p(5), p(8)), before=self.range_entry.master)
                refs['scan_hint'].pack(fill='x', pady=(p(8), 0))
                self.retry_check.pack(in_=refs['scan_hint'], side='right')

            refs['toolbar'].configure(pady=p(7 if mode.tiny else 10), padx=p(12))
            refs['foot'].grid_configure(pady=(p(5 if mode.tiny else 10), 0))
            refs['detail_bar'].configure(pady=p(5 if mode.tiny else 9))
            ttk.Style(self).configure('Treeview', rowheight=p(mode.row_height),
                                      font=('Microsoft YaHei UI', 10 if mode.tiny else 11))
            ttk.Style(self).configure('Treeview.Heading', padding=(8, 6 if mode.tiny else 11))
            self.side_panel.configure(width=p(196 if mode.compact else 218))
            if 'side_inner' in refs:
                refs['side_inner'].configure(padx=p(10 if mode.compact else 14))
            if mode.hide_sidebar:
                self.side_panel.pack_forget()
                refs['filter_combo'].pack(side='left', padx=(p(8), 0))
            else:
                self.side_panel.pack(side='left', fill='y', before=refs['main'])
                refs['filter_combo'].pack_forget()

        available = max(1, self.tree.winfo_width() - p(6))
        logical_w = self.winfo_width() / self.ui_scale
        refs['search_entry'].configure(width=12 if logical_w < 1000 else (16 if mode.show_inspector else 22))
        self.tree.column('#0', width=p(42), stretch=False)
        for col, w in [('ip', 142), ('kind', 94), ('status', 104), ('action', 122)]:
            self.tree.column(col, width=p(w), stretch=False)
        self.tree.column('name', width=max(p(96), available - p(504)), stretch=True)
        self.tree.xview_moveto(0)
        refs['detail_note'].configure(wraplength=max(120, available - p(24)))
        self.schedule_buttons()

    def show_device_details(self):
        d = self.selected()
        if not d:
            return
        p = lambda v: int(round(v * self.ui_scale))
        dialog = tk.Toplevel(self)
        dialog.title(f'设备详情 · {d.address}')
        dialog.configure(bg=BG)
        dialog.resizable(False, False)

        wrap = tk.Frame(dialog, bg=BG, padx=p(20), pady=p(18))
        wrap.pack(fill='both', expand=True)

        # Header Card
        tk.Label(wrap, text='DEVICE // INSPECTOR', bg=BG, fg=BLUE,
                 font=('Consolas', 8, 'bold'), anchor='w').pack(anchor='w', pady=(0, p(6)))
        head = tk.Frame(wrap, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=p(16), pady=p(14))
        head.pack(fill='x', pady=(0, p(12)))
        icon_kind = (
            'local' if d.local else 'nas' if d.nas_hint else 'router' if d.router_hint else
            'iot' if d.iot_hint else 'computer' if d.computer_hint else
            'mobile' if d.manual_category == 'mobile' else 'network'
        )
        device_icon(head, kind=icon_kind, size=44, bg=SURFACE, scale=self.ui_scale).pack(side='left')
        info = tk.Frame(head, bg=SURFACE)
        info.pack(side='left', fill='x', expand=True, padx=(p(12), 0))
        tk.Label(
            info, text=d.alias or d.title or d.name or d.address,
            bg=SURFACE, fg=INK, font=('Microsoft YaHei UI', 13, 'bold'), anchor='w',
        ).pack(anchor='w')
        sub = f'{d.kind}  ·  {d.availability}'
        sub_fg = TEAL if (not d.cached and not d.remembered and not d.local) else (BLUE if d.local else MUTED)
        tk.Label(info, text=sub, bg=SURFACE, fg=sub_fg, font=('Microsoft YaHei UI', 9), anchor='w').pack(anchor='w', pady=(p(2), 0))

        # Details Spec Card
        card = tk.Frame(wrap, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=p(16), pady=p(12))
        card.pack(fill='x', pady=(0, p(14)))
        card.columnconfigure(1, weight=1)

        vendor = mac_vendor(d.mac)
        mac_display = f'{d.mac}  ({vendor})' if (d.mac and vendor) else (d.mac or '暂未取得')
        latency_display = f'{d.latency} ms' if d.latency is not None else '—'
        host_parts = [x for x in (d.name, d.title) if x]
        host_display = '  /  '.join(dict.fromkeys(host_parts)) or '—'
        rows = [
            ('IP 地址', d.address),
            ('MAC 地址', mac_display),
            ('主机 / 标题', host_display),
            ('网络延迟', latency_display),
            ('开放端口', ', '.join(map(str, d.ports)) if d.ports else '未发现常用服务端口'),
            ('管理地址', d.url or '自动选择'),
            ('发现依据', ' / '.join(d.evidence) or '—'),
            ('上次响应', display_time(d.last_seen)),
        ]
        for r, (k, v) in enumerate(rows):
            if r > 0:
                tk.Frame(card, bg='#f1f5f9', height=1).grid(row=r * 2 - 1, column=0, columnspan=2, sticky='ew', pady=p(5))
            tk.Label(card, text=k, bg=SURFACE, fg=MUTED, font=('Microsoft YaHei UI', 9), anchor='w').grid(
                row=r * 2, column=0, sticky='nw', padx=(0, p(16)), pady=p(2)
            )
            mono = k in ('IP 地址', 'MAC 地址', '开放端口', '管理地址')
            tk.Label(
                card, text=v, bg=SURFACE, fg=INK,
                font=('Consolas' if mono else 'Microsoft YaHei UI', 9),
                anchor='w', justify='left', wraplength=p(310),
            ).grid(row=r * 2, column=1, sticky='ew', pady=p(2))

        # Action Bar
        actions = tk.Frame(wrap, bg=BG)
        actions.pack(fill='x')

        def copy_all():
            text = '\n'.join(f'{k}：{v}' for k, v in rows)
            self.clipboard_clear()
            self.clipboard_append(text)
            self.status.set(f'已复制 {d.address} 的设备详情')

        SoftButton(actions, text='复制信息', command=copy_all, variant='plain', width=84, height=34, scale=self.ui_scale).pack(side='left')
        if not d.local:
            SoftButton(
                actions, text='立即探测',
                command=lambda: (dialog.destroy(), self.probe_device(d.address)),
                variant='plain', width=84, height=34, scale=self.ui_scale,
            ).pack(side='left', padx=(p(8), p(18)))
            if d.connection_mode != 'iot':
                var = 'nas' if d.nas_hint else ('router' if d.router_hint else ('primary' if d.computer_hint else 'secondary'))
                SoftButton(
                    actions, text=d.connection_label,
                    command=lambda: (dialog.destroy(), self.connect_address(d.address)),
                    variant=var, width=116, height=34, scale=self.ui_scale,
                ).pack(side='right')
        SoftButton(
            actions, text='编辑',
            command=lambda: (dialog.destroy(), self.add_device(d)),
            variant='plain', width=68, height=34, scale=self.ui_scale,
        ).pack(side='right', padx=(0, p(8)))

        dialog.bind('<Escape>', lambda _: dialog.destroy())
        dialog.transient(self)
        style_window_frame(dialog)
        center_dialog(dialog, self)

    def stop_display(self):
        for key in ('_layout_id', '_monitor_id'):
            timer = getattr(self, key, None)
            if timer is not None:
                self.after_cancel(timer)
