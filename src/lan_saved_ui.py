"""Saved devices, debounced local writeback, manual editing, and context menu."""
import socket
from copy import deepcopy
import tkinter as tk
from tkinter import ttk, messagebox

from lan_engine import Device
from lan_inventory import (
    InventoryStore, InventoryError, CATEGORIES, clean_text, mac_key,
    obsolete_local_record, address as validate_address,
)
from lan_widgets import (
    BG, SURFACE, BORDER, INK, MUTED, SELECT_BG, SELECT_FG,
    SoftButton, style_window_frame, center_dialog,
)


class SavedDevices:
    def init_history(self, enabled=True, path=None):
        self.history = InventoryStore(path)
        self._persist = enabled
        self._history_dirty = False
        self._save_id = None

    def restore_history(self):
        if not self._persist:
            return
        records = self.history.load()
        local = {a.address for a in self.interfaces}
        gateways = {a.gateway for a in self.interfaces}
        for raw in records:
            d = Device(**raw)
            original = Device(**self.history.records[d.address],
                              manual_category=d.manual_category, alias=d.alias)
            if obsolete_local_record(original, local, socket.gethostname()):
                self._history_dirty = True
                continue
            d.local = d.address in local
            d.gateway = d.address in gateways
            if d.local:
                d.remembered = d.cached = False
                d.evidence = ['本机网卡']
            self.devices[d.address] = d
        if records:
            self.render()
            self.status.set(f'已载入 {len(self.devices)} 台历史设备，可直接连接；“待验证”表示尚未确认当前在线。')
        self.request_save()
        if self.history.error:
            self.status.set(self.history.error)

    def prune_old_local_devices(self):
        local = {a.address for a in self.interfaces}
        removed = [a for a, d in self.devices.items() if local and d.local and a not in local]
        for a in removed:
            self.devices.pop(a)
        if removed:
            self._history_dirty = True
        return removed

    def apply_saved_profile(self, d):
        profile = self.history.profile(d.address, d.mac)
        if (mac_key(d.mac) and mac_key(d.mac) not in self.history.shared_macs and
                'address' in profile and not profile.get('mac')):
            self.history.set_profile(d.address, d.mac, profile['category'], profile['alias'])
        d.manual_category = profile['category']
        d.alias = profile['alias']

    def request_save(self):
        if not self._persist or not self._history_dirty:
            return
        if self._save_id is not None:
            self.after_cancel(self._save_id)
        self._save_id = self.after(900, self.save_history)

    def save_history(self):
        if self._save_id is not None:
            self.after_cancel(self._save_id)
            self._save_id = None
        if not self._persist or not self._history_dirty:
            return True
        try:
            self.history.save(self.devices)
            self._history_dirty = False
            return True
        except (InventoryError, OSError, ValueError) as exc:
            self.status.set(str(exc))
            return False

    def set_device_profile(self, address, category, alias=None):
        d = self.devices[address]
        if alias is None:
            alias = d.alias
        self.history.set_profile(d.address, d.mac, category, alias)
        self.apply_saved_profile(d)
        self._history_dirty = True
        self.render()
        success = self.save_history()
        if success:
            self.status.set(f'已记住 {d.alias or d.address} 的分类：{CATEGORIES[category]}')
        return success

    def add_manual_device(self, ip, category='computer', alias='', *, original=None, port='', scheme='http'):
        try:
            ip = validate_address(ip.strip())
        except ValueError:
            raise ValueError('请输入有效的内网 IPv4 地址，例如 192.168.0.68。') from None
        if port and (not port.isascii() or not port.isdigit() or len(port) > 5 or not 1 <= int(port) <= 65535):
            raise ValueError('网页端口应在 1 到 65535 之间，留空则自动选择。')
        moving = original is not None and original != ip
        if original is not None and original not in self.devices:
            raise ValueError('原设备已不存在，请重新选择。')
        if moving:
            if self.running:
                raise ValueError('请先停止查找，再修改 IP。')
            if self.devices[original].local or ip in {i.address for i in self.interfaces}:
                raise ValueError('本机地址由网卡管理，请使用其他地址。')
            if ip in self.devices:
                raise ValueError('该 IP 已在列表中，请编辑对应设备。')
        if category not in CATEGORIES:
            raise ValueError('请选择有效分类。')
        previous = deepcopy(self.devices.get(ip))
        profiles = deepcopy(self.history.profiles)
        dirty = self._history_dirty
        if moving:
            old = self.devices.pop(original)
            for key, profile in list(self.history.profiles.items()):
                if profile['address'] == original:
                    del self.history.profiles[key]
            self.devices[ip] = Device(ip, cached=True, remembered=True, evidence=['地址已修改，待验证'])
        elif previous is None:
            local = ip in {i.address for i in self.interfaces}
            self.devices[ip] = Device(
                ip, local=local, cached=not local, remembered=not local,
                evidence=['本机网卡'] if local else ['手动添加（尚未验证在线）'],
            )
        d = self.devices[ip]
        if original is not None or port:
            d.web_port = int(port) if port else None
            d.web_scheme = scheme
        self.history.set_profile(ip, d.mac, category, alias)
        self.apply_saved_profile(d)
        self._history_dirty = True
        if not self.save_history():
            if previous is None:
                self.devices.pop(ip)
            else:
                self.devices[ip] = previous
            if moving:
                self.devices[original] = old
            self.history.profiles = profiles
            self._history_dirty = dirty
            self.render()
            return False
        # Reveal the added row even if a search or category filter hid it.
        self.render()
        if not self.tree.exists(ip):
            self.search_text.set('')
            self.set_filter('all')
        self.tree.selection_set(ip)
        self.tree.see(ip)
        self.details()
        self.status.set(f'已保存 {clean_text(alias, 80) or ip}')
        return True

    def delete_device(self, address=None):
        if self.running:
            messagebox.showinfo('正在查找', '请先停止查找，再删除设备。', parent=self)
            return False
        d = self.devices.get(address) if address else self.selected()
        if not d:
            return False
        if d.local:
            messagebox.showinfo('无法删除', '本机网卡地址由系统自动维护，无需手动删除。', parent=self)
            return False
        label = d.alias or d.name or d.address
        if not messagebox.askyesno('删除设备', f'从列表中移除“{label} ({d.address})”？\n下次重新扫描时仍可再次发现。',
                                   default='no', parent=self):
            return False
        removed = self.devices.pop(d.address)
        self._history_dirty = True
        if not self.save_history():
            self.devices[removed.address] = removed
            self._history_dirty = False
            return False
        self.render()
        self.status.set(f'已移除 {label} ({removed.address})')
        return True

    def edit_device(self):
        d = self.selected()
        if d:
            self.add_device(d)

    def add_device(self, d=None):
        p = lambda v: int(round(v * self.ui_scale))
        dialog = tk.Toplevel(self)
        dialog.title('编辑设备' if d else '添加设备')
        dialog.configure(bg=BG)
        dialog.resizable(False, False)

        box = tk.Frame(dialog, bg=BG, padx=p(22), pady=p(20))
        box.pack(fill='both', expand=True)

        tk.Label(box, text='DEVICE // EDIT' if d else 'DEVICE // REGISTER',
                 bg=BG, fg='#2563eb', font=('Consolas', 8, 'bold'), anchor='w').pack(anchor='w')
        tk.Label(box, text='编辑设备信息' if d else '手动添加内网设备',
                 bg=BG, fg=INK, font=('Microsoft YaHei UI', 14, 'bold'), anchor='w').pack(anchor='w')
        tk.Label(box, text='修改 IP 后需再次探测确认在线状态。' if d else '无需先扫描，保存后即可一键网页管理或远程桌面。',
                 bg=BG, fg=MUTED, font=('Microsoft YaHei UI', 9), anchor='w').pack(anchor='w', pady=(p(4), p(14)))

        card = tk.Frame(box, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=p(16), pady=p(14))
        card.pack(fill='x', pady=(0, p(16)))

        def field_label(text, first=False):
            tk.Label(card, text=text, bg=SURFACE, fg=MUTED,
                     font=('Microsoft YaHei UI', 9, 'bold'), anchor='w').pack(
                anchor='w', pady=(0 if first else p(10), p(5))
            )

        field_label('设备 IP 地址', first=True)
        ip = tk.StringVar(value=d.address if d else '')
        entry = ttk.Entry(card, textvariable=ip, width=38)
        entry.pack(fill='x')

        field_label('设备分类')
        category = ttk.Combobox(card, state='readonly', values=list(CATEGORIES.values()), width=36)
        initial = d.manual_category if d else 'computer'
        category.current(list(CATEGORIES).index(initial))
        category.pack(fill='x')

        field_label('备注名称（可选）')
        alias = tk.StringVar(value=d.alias if d else '')
        ttk.Entry(card, textvariable=alias, width=38).pack(fill='x')

        field_label('网页管理端口（留空自动选择）')
        line = tk.Frame(card, bg=SURFACE)
        line.pack(fill='x')
        scheme = ttk.Combobox(line, state='readonly', values=['http', 'https'], width=7)
        scheme.set(d.web_scheme if d else 'http')
        scheme.pack(side='left')
        port = ttk.Entry(line, width=10)
        port.insert(0, str(d.web_port) if d and d.web_port else '')
        port.pack(side='left', fill='x', expand=True, padx=(p(8), 0))

        def save(_=None):
            try:
                if not d and ip.get().strip() in self.devices:
                    raise ValueError('该地址已存在，请选中后点击编辑。')
                choice = list(CATEGORIES)[category.current()]
                if d and ip.get().strip() != d.address and initial == choice == 'auto':
                    choice = (
                        'computer' if d.computer_hint else 'nas' if d.nas_hint else
                        'router' if d.router_hint else 'iot' if d.iot_hint else 'auto'
                    )
                success = self.add_manual_device(
                    ip.get(), choice, alias.get(),
                    original=d.address if d else None, port=port.get().strip(), scheme=scheme.get(),
                )
            except ValueError as exc:
                messagebox.showerror('无法保存', str(exc), parent=dialog)
                entry.focus_set()
                return
            if success:
                dialog.destroy()
            else:
                messagebox.showerror('保存失败', self.status.get(), parent=dialog)

        actions = tk.Frame(box, bg=BG)
        actions.pack(fill='x')
        SoftButton(actions, text='取消', command=dialog.destroy,
                   variant='plain', width=92, height=36, scale=self.ui_scale).pack(side='left')
        SoftButton(actions, text='保存修改' if d else '添加并保存', command=save,
                   variant='primary', width=180, height=36, scale=self.ui_scale).pack(side='right')

        dialog.bind('<Return>', save)
        dialog.bind('<Escape>', lambda _: dialog.destroy())
        dialog.transient(self)
        dialog.grab_set()
        entry.focus_set()
        style_window_frame(dialog)
        center_dialog(dialog, self)

    def popup_device_menu(self, event, address=None):
        address = address or self.tree.identify_row(event.y)
        if not address or not self.tree.exists(address):
            return
        self.tree.selection_set(address)
        self.details()
        d = self.devices[address]
        prev = getattr(self, '_context_menu', None)
        if prev is not None:
            try:
                prev.destroy()
            except tk.TclError:
                pass
        menu = tk.Menu(
            self, tearoff=False, bg=SURFACE, fg=INK,
            activebackground=SELECT_BG, activeforeground=SELECT_FG, relief='flat', bd=1,
        )
        self._context_menu = menu
        if not d.local:
            if d.connection_mode != 'iot':
                menu.add_command(label=f'  {d.connection_label.strip()}', command=lambda a=address: self.connect_address(a))
            menu.add_command(label='  快速探测在线状态', command=lambda a=address: self.probe_device(a))
            menu.add_separator()
        menu.add_command(label='  编辑设备', command=self.edit_device)
        menu.add_command(label='  查看详情', command=self.show_device_details)
        menu.add_command(label='  复制 IP', command=self.copy_ip)
        if d.mac:
            menu.add_command(label='  复制 MAC', command=lambda a=address: self.copy_mac(a))
        if not d.local:
            menu.add_command(label='  其他连接方式…', command=lambda dev=d: self.manual_connect(dev))
            menu.add_separator()
            menu.add_command(label='  删除此设备…', command=lambda a=address: self.delete_device(a))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def stop_history(self):
        if hasattr(self, 'history'):
            self.save_history()
