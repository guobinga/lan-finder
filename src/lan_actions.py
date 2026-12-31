"""Device actions, dashboard counters, and interactive connection controls."""
import ipaddress
import tkinter as tk
from tkinter import ttk, messagebox
from urllib.parse import urlsplit
import webbrowser

from lan_connections import launch_rdp
from lan_engine import private
from lan_inventory import display_time, mac_vendor
from lan_widgets import (
    SoftButton, style_window_frame, center_dialog,
    BG, SURFACE, SURFACE_ALT, BORDER, INK, MUTED, BLUE, SKY, TEAL, AMBER, CORAL, STRIPE, SELECT_BG,
)

FILTER_MODES = ('all', 'nas', 'computer', 'gateway', 'iot')
FILTER_META = {
    'all':      ('01 / ALL DEVICES',  '局域网设备'),
    'nas':      ('02 / NAS STORAGE',  'NAS / 存储设备'),
    'computer': ('03 / WORKSTATIONS', '电脑与远程桌面'),
    'gateway':  ('04 / GATEWAYS',     '网关与路由器'),
    'iot':      ('05 / SMART IOT',    '智能家居 / IoT'),
}


class ConnectionActions:
    def set_filter(self, mode):
        if mode not in FILTER_MODES:
            mode = 'all'
        self.filter_mode = mode
        self.layout_refs['filter_combo'].current(FILTER_MODES.index(mode))
        self.nas_only.set(mode == 'nas')
        for key, btn in self.nav_buttons.items():
            btn.configure(variant='dark_active' if key == mode else 'dark')
        code, title = FILTER_META.get(mode, FILTER_META['all'])
        if 'section_code' in self.layout_refs:
            self.layout_refs['section_code'].configure(text=code)
        if 'title' in self.layout_refs:
            self.layout_refs['title'].configure(text=title)
        self.render()

    def _device_icon_key(self, d):
        if d.local:
            return 'local'
        if d.nas_hint:
            return 'nas'
        if d.router_hint:
            return 'router'
        if d.iot_hint:
            return 'iot'
        if d.computer_hint:
            return 'computer'
        if d.manual_category == 'mobile':
            return 'mobile'
        return 'other'

    def _update_counters(self):
        all_devices = list(self.devices.values())
        counts = {
            'all': len(all_devices),
            'online': sum(1 for d in all_devices if d.local or (not d.cached and not d.remembered)),
            'nas': sum(1 for d in all_devices if d.nas_hint),
            'computer': sum(1 for d in all_devices if d.computer_hint),
            'gateway': sum(1 for d in all_devices if d.router_hint),
            'iot': sum(1 for d in all_devices if d.iot_hint),
        }
        for key, btn in self.nav_buttons.items():
            btn.configure(badge=str(counts.get(key, 0)))
        stat_vals = self.layout_refs.get('stat_values', {})
        if stat_vals:
            stat_vals['total'].configure(text=str(counts['all']))
            stat_vals['online'].configure(text=str(counts['online']))
            stat_vals['nas'].configure(text=str(counts['nas']))
            stat_vals['computer'].configure(text=str(counts['computer']))
        radar = self.layout_refs.get('side_radar')
        if radar:
            radar.update_state(counts['all'], counts['online'], self.running)
        if '探测全部' in self.layout_refs:
            has_targets = any(not d.local for d in all_devices)
            self.layout_refs['探测全部'].configure(state='normal' if (not self.running and has_targets) else 'disabled')

    def _sync_summary_text(self):
        if not self.winfo_exists():
            return
        shown = len(self.tree.get_children())
        mode = getattr(self, '_layout_mode', None)
        if mode and mode.show_stats:
            self.summary.set(f'当前视图显示 {shown} 台设备  ·  双击设备或使用右侧面板快速操作')
        else:
            online_n = sum(1 for d in self.devices.values() if d.local or (not d.cached and not d.remembered))
            self.summary.set(f'共 {len(self.devices)} 台设备  ·  在线 {online_n} 台  ·  当前显示 {shown} 台')

    def render_devices(self):
        selected = self.tree.selection()
        selected = selected[0] if selected else ''
        query = self.search_text.get().strip().lower()
        desired = []
        for address in sorted(self.devices, key=ipaddress.ip_address):
            d = self.devices[address]
            if (self.nas_only.get() and not d.nas_hint or
                self.filter_mode == 'computer' and not d.computer_hint or
                self.filter_mode == 'gateway' and not d.router_hint or
                self.filter_mode == 'iot' and not d.iot_hint):
                continue
            if query and query not in f'{address} {d.kind} {d.alias} {d.name} {d.title} {d.mac} {d.ports}'.lower():
                continue
            desired.append(address)

        wanted = set(desired)
        for address in self.tree.get_children():
            if address not in wanted:
                self.tree.delete(address)

        self._row_stripe = {}
        icons = getattr(self, '_tree_icons', {})
        for i, address in enumerate(desired):
            d = self.devices[address]
            kind = (
                '本机' if d.local else 'NAS' if d.nas_hint else '路由器' if d.router_hint else
                '智能家居' if d.iot_hint else '电脑' if d.computer_hint else
                '手机 / 平板' if d.manual_category == 'mobile' else
                '其他' if d.manual_category == 'other' else '未识别'
            )
            if d.local:
                status = '◆ 本机'
            elif d.cached or d.remembered:
                status = '○ 待验证'
            elif d.latency is not None:
                status = f'● 在线 {d.latency}ms'
            else:
                status = '● 已响应'

            label_name = d.alias or d.title or d.name or '未命名设备'
            if d.alias and d.title and d.title.lower() not in d.alias.lower() and len(d.alias) + len(d.title) <= 28:
                label_name = f'{d.alias} · {d.title}'

            values = (label_name, address, kind, status, '')
            is_stripe = i % 2 == 1
            self._row_stripe[address] = is_stripe
            tags = ['stripe'] if is_stripe else []
            if d.local:
                tags.append('local')
            elif d.cached:
                tags.append('cache')
            elif d.nas_hint:
                tags.append('nas')
            elif d.router_hint:
                tags.append('router')
            elif d.iot_hint:
                tags.append('iot')
            elif d.computer_hint:
                tags.append('computer')

            icon = icons.get(self._device_icon_key(d), '')
            if self.tree.exists(address):
                self.tree.item(address, image=icon, values=values, tags=tags)
            else:
                self.tree.insert('', 'end', iid=address, image=icon, values=values, tags=tags)
            self.tree.move(address, '', i)

        self._update_counters()
        mode = getattr(self, '_layout_mode', None)
        if mode and mode.show_stats:
            self.summary.set(f'当前视图显示 {len(desired)} 台设备  ·  双击设备或使用右侧面板快速操作')
        else:
            online_n = sum(1 for d in self.devices.values() if d.local or (not d.cached and not d.remembered))
            self.summary.set(f'共 {len(self.devices)} 台设备  ·  在线 {online_n} 台  ·  当前显示 {len(desired)} 台')
        if desired:
            self.empty_frame.place_forget()
        else:
            self.empty_frame.place(relx=0.5, rely=0.48, anchor='center')
        if selected and self.tree.exists(selected):
            self.tree.selection_set(selected)
            self.update_details()
        elif desired and not self.tree.selection():
            # Keep the right-side Tactical Inspector rich by auto-focusing the first visible row.
            self.tree.selection_set(desired[0])
            self.update_details()
        elif not self.tree.selection():
            self.reset_details()
        self.schedule_buttons()

    def schedule_buttons(self):
        if self._overlay_id is not None:
            self.after_cancel(self._overlay_id)
        self._overlay_id = self.after_idle(self.position_buttons)

    def position_buttons(self):
        self._overlay_id = None
        visible = set()
        selected_ids = set(self.tree.selection())
        row_stripe = getattr(self, '_row_stripe', {})
        for address in self.tree.get_children():
            bbox = self.tree.bbox(address, 'action')
            if not bbox:
                continue
            x, y, width, height = bbox
            if x >= self.tree.winfo_width() or x + width <= 0:
                continue
            visible.add(address)
            d = self.devices[address]
            variant = (
                'nas' if d.nas_hint else
                'router' if d.router_hint else
                'iot' if d.iot_hint else
                'secondary' if d.computer_hint else
                'plain'
            )
            row_bg = SELECT_BG if address in selected_ids else (STRIPE if row_stripe.get(address) else SURFACE)
            btn = self._row_buttons.get(address)
            if btn is None:
                btn = SoftButton(
                    self.tree, command=lambda a=address: self.connect_address(a),
                    scale=self.ui_scale, width=104, height=30, radius=7, font_size=9,
                )
                self._row_buttons[address] = btn
                btn.bind('<MouseWheel>', lambda event: self.scroll_table('y', 'scroll', -int(event.delta / 120), 'units'))
                btn.bind('<Button-3>', lambda event, a=address: self.popup_device_menu(event, a))
            btn.configure(
                text=d.connection_label, variant=variant,
                state='disabled' if d.local else 'normal', bg=row_bg,
            )
            inset_x = int(round(5 * self.ui_scale))
            inset_y = int(round(4 * self.ui_scale))
            btn.place(
                x=x + inset_x, y=y + inset_y,
                width=max(1, width - 2 * inset_x),
                height=max(1, height - 2 * inset_y),
            )
        for address in list(self._row_buttons):
            if address not in visible:
                self._row_buttons.pop(address).destroy()

    def scroll_table(self, axis, *args):
        (self.tree.yview if axis == 'y' else self.tree.xview)(*args)
        self.schedule_buttons()

    def _render_inspector_ports(self, ports):
        box = self.layout_refs.get('insp_ports')
        if not box or not box.winfo_exists():
            return
        for child in box.winfo_children():
            child.destroy()
        p = lambda v: int(round(v * self.ui_scale))
        if not ports:
            tk.Label(box, text='暂未发现开放服务端口', bg=SURFACE, fg=MUTED,
                     font=('Microsoft YaHei UI', 9)).pack(anchor='w')
            return
        row = None
        for idx, port in enumerate(ports[:12]):
            if idx % 4 == 0:
                row = tk.Frame(box, bg=SURFACE)
                row.pack(fill='x', pady=(0, p(4)))
            is_web = port in (5666, 5667, 80, 443, 5000, 5001, 8000, 8001, 8080, 8096)
            is_rdp = port == 3389
            bg_c = '#e2faf3' if is_web else ('#e3effe' if is_rdp else '#eef3fa')
            fg_c = '#00735a' if is_web else ('#1546c4' if is_rdp else '#334155')
            bd_c = '#99e6d0' if is_web else ('#93c5fd' if is_rdp else BORDER)
            tk.Label(
                row, text=str(port), bg=bg_c, fg=fg_c,
                highlightbackground=bd_c, highlightthickness=1,
                font=('Consolas', 9, 'bold'), padx=p(7), pady=p(2),
            ).pack(side='left', padx=(0, p(5)))
        if len(ports) > 12:
            tk.Label(box, text=f'+ 其余 {len(ports) - 12} 个端口', bg=SURFACE, fg=MUTED,
                     font=('Microsoft YaHei UI', 8)).pack(anchor='w')

    def _update_inspector(self, d=None):
        banner = self.layout_refs.get('insp_banner')
        fields = self.layout_refs.get('insp_fields')
        if not banner or not fields:
            return
        if d is None:
            banner.set_info('等待选择目标', '在左侧列表中点击设备查看详情', 'STANDBY', SKY, 'network')
            for lbl in fields.values():
                lbl.configure(text='—')
            self._render_inspector_ports([])
            self.layout_refs['insp_primary'].configure(text='请选择设备', variant='plain', state='disabled')
            for k in ('insp_probe', 'insp_edit', 'insp_copy'):
                self.layout_refs[k].configure(state='disabled')
            return

        icon_kind = self._device_icon_key(d)
        title = d.alias or d.title or d.name or d.address
        if d.local:
            badge, bcol = '本机', SKY
        elif d.cached or d.remembered:
            badge, bcol = '待验证', '#64748b'
        elif d.latency is not None:
            badge, bcol = f'在线 {d.latency}ms', TEAL
        else:
            badge, bcol = '已响应', TEAL
        banner.set_info(title, d.kind, badge, bcol, icon_kind)

        vendor = mac_vendor(d.mac)
        mac_str = f'{d.mac} ({vendor})' if (d.mac and vendor) else (d.mac or '暂未取得')
        host_parts = [x for x in (d.name, d.title) if x]
        fields['ip'].configure(text=d.address)
        fields['mac'].configure(text=mac_str)
        if 'url' in fields:
            fields['url'].configure(text=d.url or ('无需管理页' if d.iot_hint else '自动选择'))
        fields['latency'].configure(text=f'{d.latency} ms' if d.latency is not None else '尚未测速')
        fields['host'].configure(text=' / '.join(dict.fromkeys(host_parts)) or '—')
        fields['evidence'].configure(text=' / '.join(d.evidence) or '—')
        fields['seen'].configure(text=display_time(d.last_seen))
        self._render_inspector_ports(d.ports)

        if d.connection_mode == 'iot':
            self.layout_refs['insp_primary'].configure(
                text='立即探测在线状态', variant='iot',
                command=self.probe_selected_device,
                state='disabled' if self.running else 'normal',
            )
            self.layout_refs['insp_probe'].configure(
                text='删除设备', command=self.delete_device,
                variant='danger', state='disabled' if self.running else 'normal',
            )
        else:
            var = (
                'nas' if d.nas_hint else
                'router' if d.router_hint else
                'primary' if d.computer_hint else
                'secondary'
            )
            self.layout_refs['insp_primary'].configure(
                text=d.connection_label, variant=var,
                command=self.open_device,
                state='disabled' if d.local else 'normal',
            )
            self.layout_refs['insp_probe'].configure(
                text='探测', command=self.probe_selected_device,
                variant='plain', state='disabled' if (d.local or self.running) else 'normal',
            )
        self.layout_refs['insp_edit'].configure(state='normal')
        self.layout_refs['insp_copy'].configure(state='normal')

    def reset_details(self):
        self.detail_text.set('双击连接设备，右键可快速探测、复制 IP 或更换连接方式。')
        for name in ('编辑', '详情', '探测'):
            if name in self.layout_refs:
                self.layout_refs[name].configure(state='disabled')
        self._update_inspector(None)

    def update_details(self, _=None):
        selection = self.tree.selection()
        if not selection or selection[0] not in self.devices:
            self.schedule_buttons()
            return self.reset_details()
        d = self.devices[selection[0]]
        for name in ('编辑', '详情'):
            if name in self.layout_refs:
                self.layout_refs[name].configure(state='normal')
        if '探测' in self.layout_refs:
            self.layout_refs['探测'].configure(state='disabled' if (d.local or self.running) else 'normal')
        parts = [d.address, d.availability]
        if d.mac:
            parts.append(f'MAC {d.mac}')
        if d.ports:
            shown = ', '.join(map(str, d.ports[:6]))
            if len(d.ports) > 6:
                shown += f' +{len(d.ports) - 6}'
            parts.append(f'端口 {shown}')
        if d.url:
            parts.append(d.url)
        self.detail_text.set('   ·   '.join(parts))
        self._update_inspector(d)
        self.schedule_buttons()

    def connect_address(self, address):
        if self.tree.exists(address):
            self.tree.selection_set(address)
            self.update_details()
            self.connect_device()

    def connect_device(self, mode=None):
        d = self.selected()
        if not d:
            return
        mode = mode or d.connection_mode
        try:
            if mode == 'rdp':
                launch_rdp(d.address)
                self.status.set(f'已打开 {d.address} 的 Windows 远程桌面')
            elif mode == 'web':
                url = d.url or f'http://{d.address}:{5666 if d.nas_hint else 80}'
                if not webbrowser.open(url):
                    raise OSError('无法调用默认浏览器，请复制 IP 后手动打开。')
                self.status.set(f'已打开管理页面：{url}')
            elif mode == 'iot':
                self.show_device_details()
            elif mode != 'local':
                self.manual_connect(d)
        except (OSError, ValueError) as e:
            messagebox.showerror('连接未能启动', str(e), parent=self)

    def manual_connect(self, device=None):
        p = lambda v: int(round(v * self.ui_scale))
        dialog = tk.Toplevel(self)
        dialog.title('直接连接设备')
        dialog.configure(bg=BG)
        dialog.resizable(False, False)

        content = tk.Frame(dialog, bg=BG, padx=p(22), pady=p(20))
        content.pack(fill='both', expand=True)
        tk.Label(content, text='DIRECT // CONNECT', font=('Consolas', 8, 'bold'), fg=BLUE, bg=BG).pack(anchor='w')
        tk.Label(content, text='快速直连设备', font=('Microsoft YaHei UI', 14, 'bold'), fg=INK, bg=BG).pack(anchor='w')
        tk.Label(content, text='输入内网 IP 或网页地址，选择网页管理或 Windows 远程桌面。',
                 fg=MUTED, bg=BG, font=('Microsoft YaHei UI', 9)).pack(anchor='w', pady=(p(4), p(14)))

        card = tk.Frame(content, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=p(16), pady=p(14))
        card.pack(fill='x', pady=(0, p(16)))
        tk.Label(card, text='目标地址', bg=SURFACE, fg=MUTED, font=('Microsoft YaHei UI', 9, 'bold')).pack(anchor='w', pady=(0, p(6)))
        value = tk.StringVar(value=(device.url or device.address) if device else '')
        entry = ttk.Entry(card, textvariable=value, width=40)
        entry.pack(fill='x')
        tk.Label(card, text='远程桌面直接调用系统 mstsc，沿用 Windows 已保存的凭据。',
                 fg=MUTED, bg=SURFACE, font=('Microsoft YaHei UI', 8)).pack(anchor='w', pady=(p(8), 0))

        def connect(mode):
            try:
                raw = value.get().strip()
                parsed = urlsplit(raw if '://' in raw else 'http://' + raw)
                address = str(ipaddress.IPv4Address(parsed.hostname or ''))
                if not private(address):
                    raise ValueError('请输入内网 IPv4 地址。')
                if mode == 'rdp':
                    if '://' in raw or ':' in raw or '/' in raw:
                        raise ValueError('远程桌面请仅输入 IP 地址，例如 192.168.0.68。')
                    launch_rdp(address)
                else:
                    if parsed.scheme not in ('http', 'https') or parsed.username or parsed.password:
                        raise ValueError('管理页面仅支持不含账号密码的 HTTP / HTTPS 地址。')
                    port = parsed.port
                    if port is not None and not 1 <= port <= 65535:
                        raise ValueError('端口范围应为 1–65535。')
                    url = parsed.geturl()
                    if not webbrowser.open(url):
                        raise OSError('无法调用默认浏览器。')
                self.status.set(f'已启动 {address} 的连接')
                dialog.destroy()
            except (ValueError, OSError) as e:
                messagebox.showerror('无法连接', str(e), parent=dialog)

        actions = tk.Frame(content, bg=BG)
        actions.pack(fill='x')
        SoftButton(actions, text='网页管理  ↗', command=lambda: connect('web'),
                   variant='nas', width=148, height=36, scale=self.ui_scale).pack(side='left')
        SoftButton(actions, text='远程桌面  ↗', command=lambda: connect('rdp'),
                   variant='primary', width=148, height=36, scale=self.ui_scale).pack(side='right')

        dialog.bind('<Escape>', lambda _: dialog.destroy())
        entry.focus_set()
        dialog.transient(self)
        dialog.grab_set()
        style_window_frame(dialog)
        center_dialog(dialog, self)
