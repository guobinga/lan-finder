"""LAN Finder desktop application for Windows 10/11."""
import concurrent.futures as cf
import csv
from dataclasses import asdict
from datetime import datetime
import ipaddress
import json
from pathlib import Path
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import webbrowser

from lan_engine import Device, Scanner, get_interfaces, networks_from_text, arp_table
from lan_connections import saved_rdp_targets
from lan_actions import ConnectionActions
from lan_layout import styles, build
from lan_display import ResponsiveDisplay, enable_monitor_dpi, monitor_metrics, fit_geometry
from lan_tray import TraySupport
from lan_saved_ui import SavedDevices
from lan_inventory import now, mac_key
from lan_widgets import BG, SURFACE, BORDER, INK, MUTED, TEAL, BLUE, SoftButton, style_window_frame, center_dialog

from lan_launcher import confirm_exit

VERSION = '1.5.0'
FG = INK


class App(SavedDevices, TraySupport, ResponsiveDisplay, ConnectionActions, tk.Tk):
    def __init__(self, persist=True, storage_path=None):
        super().__init__()
        self.title('内网寻踪 · 局域网设备查找器')
        try:
            asset = Path(getattr(sys, '_MEIPASS', Path(__file__).parent / 'assets')) / 'app.ico'
            self.iconbitmap(str(asset))
        except tk.TclError:
            pass
        self.ui_scale = max(1, float(self.tk.call('tk', 'scaling')) / (96 / 72))
        work, _ = monitor_metrics(self)
        width, height, x, y, minimum = fit_geometry(work, self.ui_scale)
        self.geometry(f'{width}x{height}{x:+d}{y:+d}')
        self.minsize(*minimum)
        self.configure(bg=BG)
        self.devices = {}
        self.init_history(persist, storage_path)
        self.rdp_targets = saved_rdp_targets()
        self.interfaces = []
        self.messages = queue.Queue()
        self.running = False
        self.stop_event = threading.Event()
        self.worker = None
        self.network_text = tk.StringVar()
        self.search_text = tk.StringVar()
        self.status = tk.StringVar(value='准备就绪')
        self.summary = tk.StringVar(value='0 台设备')
        self.nic_info = tk.StringVar()
        self.thorough = tk.BooleanVar(value=False)
        self.nas_only = tk.BooleanVar(value=False)
        self.notes = []
        self._styles()
        self._build()
        self.refresh_networks()
        self.init_display()
        self.init_tray()
        self._poll_id = self.after(100 if self.running else 300, self.poll)
        self.restore_history()
        self.render()
        self.protocol('WM_DELETE_WINDOW', self.hide_or_exit)

    def _styles(self):
        styles(self)

    def _build(self):
        build(self)

    def _set_status_dot(self, color):
        dot = self.layout_refs.get('status_dot')
        if dot and dot.winfo_exists():
            dot.configure(fg=color)

    def refresh_networks(self):
        if self.running:
            return
        try:
            self.interfaces = get_interfaces()
        except Exception as e:
            self.interfaces = []
            self.status.set(f'读取网络失败：{e}')
        self.nic['values'] = [f'{i.address}  ·  {i.name}' for i in self.interfaces]
        if self.interfaces:
            self.nic.current(0)
            self.select_network()
            if self.prune_old_local_devices():
                self.render()
                self.request_save()
        else:
            self.nic.set('未发现已连接的内网 IPv4 网卡')
            self.nic_info.set('请连接 Wi-Fi 或网线后点击“刷新网卡”。')
            if 'side_ip' in self.layout_refs:
                self.layout_refs['side_ip'].configure(text='未连接')
                self.layout_refs['side_gw'].configure(text='网关：无')
                self.layout_refs['side_net_dot'].configure(fg='#ef4444')

    def update_sidebar_network(self):
        index = self.nic.current()
        if 'side_ip' not in self.layout_refs:
            return
        if 0 <= index < len(self.interfaces):
            a = self.interfaces[index]
            self.layout_refs['side_ip'].configure(text=a.address)
            gw_text = f'GW {a.gateway} ↗' if a.gateway and a.gateway != '0.0.0.0' else 'GW —'
            self.layout_refs['side_gw'].configure(text=gw_text)
            self.layout_refs['side_net_dot'].configure(fg='#10b981')
        else:
            self.layout_refs['side_ip'].configure(text='未连接')
            self.layout_refs['side_gw'].configure(text='GW —')
            self.layout_refs['side_net_dot'].configure(fg='#ef4444')

    def select_network(self, _=None):
        index = self.nic.current()
        if index < 0:
            return
        a = self.interfaces[index]
        self.network_text.set(str(a.quick_network))
        self.nic_info.set(f'本机 {a.address}    网关 {a.gateway or "无"}    子网 {a.network}')
        self.update_sidebar_network()

    def expanded(self):
        if self.running or self.nic.current() < 0:
            return
        interface = self.interfaces[self.nic.current()]
        nets = [str(interface.quick_network)]
        nets.extend(f'192.168.{v}.0/24' for v in (0, 1, 2, 3, 5, 8, 10, 31, 50, 100))
        nets.extend(('10.0.0.0/24', '10.0.1.0/24', '172.16.0.0/24'))
        self.network_text.set(', '.join(dict.fromkeys(nets)))
        self.start()

    def start(self):
        if self.running:
            return
        if self.nic.current() < 0:
            messagebox.showinfo('请先联网', '未检测到已连接的内网网卡，请先连接 Wi-Fi 或网线。')
            return
        try:
            nets = networks_from_text(self.network_text.get())
        except ValueError as e:
            messagebox.showerror('范围有误', str(e))
            return
        self.prune_old_local_devices()
        for d in self.devices.values():
            d.remembered = d.cached = True
            d.local = d.address in {a.address for a in self.interfaces}
            d.latency = None
            d.evidence = ['上次结果（本次尚未验证在线）']
        self.render()
        self.notes.clear()
        self.stop_event = threading.Event()
        self.running = True
        self.set_busy(True)
        self.status.set('正在发现设备，结果会陆续显示；可随时停止…')
        scanner = Scanner(self.interfaces[self.nic.current()], nets, self.enqueue, self.stop_event, self.thorough.get())
        self.worker = threading.Thread(target=self.run_scanner, args=(scanner,), daemon=True)
        self.worker.start()

    def probe_selected_device(self):
        d = self.selected()
        if d:
            self.probe_device(d.address)

    def probe_device(self, address):
        if self.running:
            messagebox.showinfo('正在查找', '全网查找进行中，请稍候。', parent=self)
            return
        if self.nic.current() < 0:
            messagebox.showinfo('请先联网', '未检测到已连接的内网网卡。', parent=self)
            return
        d = self.devices.get(address)
        if not d or d.local:
            return
        interface = self.interfaces[self.nic.current()]
        self.status.set(f'正在快速探测 {address} …')
        self._set_status_dot(BLUE)

        def task():
            try:
                scanner = Scanner(interface, networks_from_text(address), lambda *_: None, threading.Event(), self.thorough.get())
                found = scanner.inspect(address)
                if found:
                    found.mac = found.mac or arp_table().get(address, '')
                    self.enqueue('probe_device', found)
                self.enqueue('probe_done', (address, bool(found and not found.cached)))
            except Exception as exc:
                self.enqueue('probe_done', (address, f'探测异常：{exc}'))

        threading.Thread(target=task, daemon=True).start()

    def probe_all_devices(self):
        if self.running:
            messagebox.showinfo('正在查找', '当前任务进行中，请稍候或先停止。', parent=self)
            return
        if self.nic.current() < 0:
            messagebox.showinfo('请先联网', '未检测到已连接的内网网卡，请先连接 Wi-Fi 或网线。', parent=self)
            return
        targets = [
            a for a in sorted(self.devices, key=ipaddress.ip_address)
            if not self.devices[a].local
        ]
        if not targets:
            messagebox.showinfo('暂无设备', '列表中还没有可探测的远程设备，请先添加或开始查找。', parent=self)
            return
        for addr in targets:
            d = self.devices[addr]
            d.remembered = d.cached = True
            d.latency = None
            d.evidence = ['正在探测在线状态…']
        self.render()
        self.stop_event = threading.Event()
        self.running = True
        self.set_busy(True)
        self.progress.configure(maximum=len(targets), value=0)
        self.status.set(f'正在并行探测列表中的 {len(targets)} 台设备…')
        interface = self.interfaces[self.nic.current()]
        thorough = self.thorough.get()

        def task():
            started = time.monotonic()
            done = 0
            online = 0
            scanner = Scanner(interface, [interface.quick_network], lambda *_: None, self.stop_event, thorough)
            pool = cf.ThreadPoolExecutor(max_workers=min(16, len(targets)))
            futures = {}
            try:
                for addr in targets:
                    if self.stop_event.is_set():
                        break
                    futures[pool.submit(scanner.inspect, addr)] = addr
                while futures and not self.stop_event.is_set():
                    finished, _ = cf.wait(futures, timeout=0.1, return_when=cf.FIRST_COMPLETED)
                    for fut in finished:
                        addr = futures.pop(fut)
                        done += 1
                        try:
                            found = fut.result()
                            if found:
                                found.mac = found.mac or arp_table().get(addr, '')
                                if not found.cached:
                                    online += 1
                                self.enqueue('probe_device', found)
                        except Exception as exc:
                            self.enqueue('note', f'探测 {addr} 失败：{exc}')
                        self.enqueue('progress', (done, len(targets)))
            finally:
                for fut in futures:
                    fut.cancel()
                pool.shutdown(wait=True, cancel_futures=True)
            self.enqueue('probe_all_done', {
                'stopped': self.stop_event.is_set(),
                'done': done,
                'total': len(targets),
                'online': online,
                'seconds': round(time.monotonic() - started, 1),
            })

        self.worker = threading.Thread(target=task, daemon=True)
        self.worker.start()

    def run_scanner(self, scanner):
        try:
            scanner.run()
        except Exception as e:
            self.enqueue('fatal', str(e))

    def enqueue(self, kind, payload):
        # Snapshot mutable discovery results before crossing the GUI thread boundary.
        self.messages.put((kind, Device(**asdict(payload)) if kind in ('device', 'probe_device') else payload))

    def set_busy(self, busy):
        for widget in (self.scan_btn, self.expand_btn, self.refresh_btn, self.range_entry, self.retry_check):
            widget.configure(state='disabled' if busy else 'normal')
        self.nic.configure(state='disabled' if busy else 'readonly')
        if '探测全部' in self.layout_refs:
            has_targets = any(not d.local for d in self.devices.values())
            self.layout_refs['探测全部'].configure(state='normal' if (not busy and has_targets) else 'disabled')
        if '探测' in self.layout_refs:
            sel = self.tree.selection()
            can_probe = not busy and bool(sel) and sel[0] in self.devices and not self.devices[sel[0]].local
            self.layout_refs['探测'].configure(state='normal' if can_probe else 'disabled')
            if 'insp_probe' in self.layout_refs:
                self.layout_refs['insp_probe'].configure(state='normal' if can_probe else 'disabled')
        if 'side_radar' in self.layout_refs:
            all_d = list(self.devices.values())
            online_n = sum(1 for d in all_d if d.local or (not d.cached and not d.remembered))
            self.layout_refs['side_radar'].update_state(len(all_d), online_n, busy)
        settings_btn = self.layout_refs.get('settings_btn')
        if busy:
            self.scan_btn.pack_forget()
            if settings_btn and settings_btn.winfo_ismapped():
                self.stop_btn.pack(side='right', before=settings_btn)
            else:
                self.stop_btn.pack(side='right')
            self.progress.pack(fill='x', pady=(0, int(6 * self.ui_scale)), before=self.layout_refs['foot'].pack_slaves()[-1])
            self._set_status_dot(BLUE)
        else:
            self.stop_btn.pack_forget()
            if settings_btn and settings_btn.winfo_ismapped():
                self.scan_btn.pack(side='right', before=settings_btn)
            else:
                self.scan_btn.pack(side='right')
            self.progress.pack_forget()
        self.stop_btn.configure(state='normal' if busy else 'disabled')

    def stop(self):
        if self.running:
            self.stop_event.set()
            self.status.set('正在停止并收尾，请稍候…')
            self.stop_btn.configure(state='disabled')

    def merge(self, new, preserve_profile=False):
        new.saved_rdp |= new.address.lower() in self.rdp_targets
        live = bool(new.evidence) and not new.cached and not new.remembered
        # Repeaters and proxy ARP can expose several IPs behind a single MAC.
        # IPs stay independent; a shared MAC must never evict a discovered host.
        self.history.observe_macs([*self.devices.values(), new])
        new_mac = mac_key(new.mac)
        shared_new = new_mac in self.history.shared_macs
        if shared_new:
            for d in self.devices.values():
                if mac_key(d.mac) == new_mac:
                    self.apply_saved_profile(d)
        old = self.devices.get(new.address)
        if old is None:
            self.apply_saved_profile(new)
            if live:
                new.last_seen = now()
            self.devices[new.address] = new
            self._history_dirty = True
            return
        old_mac = mac_key(old.mac)
        same_radio = bool(new_mac and old_mac and new_mac[:11] == old_mac[:11])
        changed_mac = (
            not preserve_profile and not shared_new and not same_radio
            and bool(new_mac and old_mac and new_mac != old_mac)
        )
        saved_alias, saved_category = old.alias, old.manual_category
        if changed_mac:
            old.alias = ''
            old.manual_category = 'auto'
            old.name = old.title = ''
        for attr in ('name', 'title', 'mac'):
            if getattr(new, attr):
                setattr(old, attr, getattr(new, attr))
        probe = live and any(v in new.evidence for v in ('Ping 响应', 'TCP 响应'))
        old.ports = list(new.ports) if probe else sorted(set(old.ports + new.ports))
        if live:
            old.evidence = list(dict.fromkeys([v for v in old.evidence if '上次结果' not in v] + new.evidence))
            old.cached = old.remembered = False
            old.last_seen = now()
        elif old.cached:
            old.evidence = list(dict.fromkeys(old.evidence + new.evidence))
        old.local |= new.local
        old.gateway |= new.gateway
        old.saved_rdp |= new.saved_rdp
        if not live and not old.remembered:
            old.cached = bool(old.evidence) and all(x == '邻居缓存' for x in old.evidence)
        if new.latency is not None:
            old.latency = new.latency
        if (preserve_profile or shared_new or same_radio) and (saved_alias or saved_category != 'auto'):
            # Keep user alias & category pinned to this IP across proxy-ARP / single-device probes.
            if not self.history.profile(old.address, old.mac).get('alias') and saved_alias or (
                self.history.profile(old.address, old.mac).get('category') == 'auto' and saved_category != 'auto'
            ):
                self.history.set_profile(old.address, '' if (shared_new or preserve_profile) else old.mac, saved_category, saved_alias)
        self.apply_saved_profile(old)
        self._history_dirty = True

    def poll(self):
        self.after_cancel(self._poll_id)
        changed = False
        for _ in range(1000):
            try:
                kind, data = self.messages.get_nowait()
            except queue.Empty:
                break
            if kind == 'device':
                self.merge(data)
                changed = True
            elif kind == 'probe_device':
                self.merge(data, preserve_profile=True)
                changed = True
            elif kind == 'progress':
                done, total = data
                self.progress.configure(maximum=max(1, total), value=done)
                if not self.stop_event.is_set():
                    self.status.set(f'正在查找  {done} / {total} 个地址  ·  已发现 {len(self.devices)} 台设备')
            elif kind == 'probe_done':
                addr, outcome = data
                if outcome is True:
                    self._set_status_dot(TEAL)
                    self.status.set(f'探测完成：{addr} 当前在线响应')
                elif outcome is False:
                    self._set_status_dot('#f59e0b')
                    self.status.set(f'探测完成：{addr} 暂未收到在线响应（可能已关机、休眠或防火墙拦截）')
                else:
                    self._set_status_dot('#ef4444')
                    self.status.set(f'{addr} {outcome}')
            elif kind == 'probe_all_done':
                self.running = False
                self.set_busy(False)
                self._set_status_dot(TEAL if data['online'] else '#f59e0b')
                prefix = '已停止探测' if data['stopped'] else '全部探测完成'
                self.status.set(
                    f'{prefix} · 用时 {data["seconds"]} 秒 · {data["online"]}/{data["total"]} 台设备在线响应'
                )
                self.save_history()
            elif kind == 'note':
                self.notes.append(data)
            elif kind == 'done':
                self.running = False
                self.set_busy(False)
                self._set_status_dot(TEAL if not data['denied'] else '#f59e0b')
                prefix = '已停止' if data['stopped'] else '查找完成'
                self.status.set(f'{prefix} · 用时 {data["seconds"]} 秒 · 已探测 {data["scanned"]}/{data["total"]} 个地址')
                if data['denied']:
                    self.status.set(self.status.get() + ' · 网络探测被系统或安全软件拒绝，结果可能不完整')
                elif not any(not d.local and not d.cached for d in self.devices.values()):
                    self.status.set(self.status.get() + ' · 未发现其他在线设备，可尝试耐心模式或查看帮助')
                self.save_history()
            elif kind == 'fatal':
                self.running = False
                self.set_busy(False)
                self._set_status_dot('#ef4444')
                self.status.set(f'查找未完成：{data}')
                messagebox.showerror('查找失败', data)
            elif kind == 'tray_restore':
                self.restore_from_tray()
            elif kind == 'tray_exit':
                if confirm_exit():
                    self.close()
                    return
            elif kind == 'tray_error':
                self.restore_from_tray()
                self.status.set(f'托盘图标不可用，已恢复窗口：{data}')
        if changed:
            self.render()
            self.request_save()
        self._poll_id = self.after(100 if self.running else 300, self.poll)

    def render(self):
        self.render_devices()

    def sort_by(self, column):
        prev_col, prev_desc = getattr(self, '_sort_state', ('ip', False))
        desc = (not prev_desc) if prev_col == column else False
        self._sort_state = (column, desc)
        items = list(self.tree.get_children())
        if column == 'ip':
            key = lambda a: ipaddress.ip_address(a)
        elif column == 'latency':
            key = lambda a: self.devices[a].latency if self.devices[a].latency is not None else 999999
        else:
            key = lambda a: self.tree.set(a, column).lower()
        items.sort(key=key, reverse=desc)
        self._row_stripe = {}
        for pos, item in enumerate(items):
            self.tree.move(item, '', pos)
            is_stripe = pos % 2 == 1
            self._row_stripe[item] = is_stripe
            tags = [t for t in self.tree.item(item, 'tags') if t != 'stripe']
            if is_stripe:
                tags.insert(0, 'stripe')
            self.tree.item(item, tags=tags)
        for col, title in getattr(self, '_col_titles', {}).items():
            arrow = ('  ▾' if desc else '  ▴') if col == column else ''
            self.tree.heading(col, text=title + arrow)
        self.schedule_buttons()

    def selected(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo('选择设备', '请先在列表里选择一台设备。')
            return None
        return self.devices[selected[0]]

    def details(self, _=None):
        self.update_details()

    def open_device(self, mode=None):
        self.connect_device(mode)

    def copy_ip(self):
        d = self.selected()
        if d:
            self.clipboard_clear()
            self.clipboard_append(d.address)
            self.status.set(f'已复制 IP：{d.address}')

    def copy_mac(self, address=None):
        d = self.devices.get(address) if address else self.selected()
        if d and d.mac:
            self.clipboard_clear()
            self.clipboard_append(d.mac)
            self.status.set(f'已复制 MAC：{d.mac}')

    def open_gateway(self):
        if self.nic.current() >= 0:
            gateway = self.interfaces[self.nic.current()].gateway
            if gateway and gateway != '0.0.0.0':
                webbrowser.open('http://' + gateway)
                self.status.set(f'已打开当前网关管理页：http://{gateway}')
                return
        messagebox.showinfo('没有网关', '当前网卡没有 IPv4 网关。')

    def clear(self):
        if self.running:
            messagebox.showinfo('正在查找', '请先停止查找，再清空结果。')
            return
        self.devices.clear()
        self._history_dirty = True
        self.render()
        self.progress['value'] = 0
        self.detail_text.set('选中设备查看发现依据；双击可打开检测到的管理页面。')
        if self.save_history():
            self.status.set('已清空设备记录；手动分类和备注仍会保留。')

    def export(self):
        if not self.devices:
            messagebox.showinfo('没有结果', '请先查找设备再导出。')
            return
        path = filedialog.asksaveasfilename(
            title='导出当前全部设备', defaultextension='.csv',
            initialfile=f'内网设备_{datetime.now():%Y%m%d_%H%M%S}.csv',
            filetypes=[('CSV 表格', '*.csv')],
        )
        if not path:
            return
        try:
            with open(path, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f)
                writer.writerow(['IP', '设备线索', '备注', '名称', '网页标题', 'MAC', '开放端口', '延迟ms', '发现依据', '管理地址'])
                for a in sorted(self.devices, key=ipaddress.ip_address):
                    d = self.devices[a]
                    row = [d.address, d.kind, d.alias, d.name, d.title, d.mac, ' '.join(map(str, d.ports)),
                           d.latency, ' / '.join(d.evidence), d.url]
                    writer.writerow(["'" + str(v) if str(v).startswith(('=', '+', '-', '@', '\t', '\r', '\n')) else v for v in row])
            self.status.set(f'已导出 {len(self.devices)} 台设备：{path}')
        except OSError as e:
            messagebox.showerror('导出失败', str(e))

    def help(self):
        p = lambda v: int(round(v * self.ui_scale))
        dialog = tk.Toplevel(self)
        dialog.title(f'使用与连接帮助 · 内网寻踪 v{VERSION}')
        dialog.configure(bg=BG)
        dialog.resizable(False, False)

        wrap = tk.Frame(dialog, bg=BG, padx=p(22), pady=p(20))
        wrap.pack(fill='both', expand=True)
        tk.Label(wrap, text='GUIDE // SYSTEM HELP', bg=BG, fg=BLUE,
                 font=('Consolas', 8, 'bold')).pack(anchor='w')
        tk.Label(wrap, text='使用指南与排查建议', bg=BG, fg=INK,
                 font=('Microsoft YaHei UI', 14, 'bold')).pack(anchor='w')
        tk.Label(wrap, text='纯本机探测 · 不保存密码 · 不改动路由器与网络配置', bg=BG, fg=MUTED,
                 font=('Microsoft YaHei UI', 9)).pack(anchor='w', pady=(p(3), p(14)))

        sections = [
            ('快捷连接与管理',
             '• 绿色 NAS 条目打开网页管理；蓝色电脑条目调用系统远程桌面（mstsc）。\n'
             '• 右键任意设备可快速单机探测在线状态、编辑分类/端口、复制 IP/MAC 或删除条目。\n'
             '• 远程桌面直接沿用 Windows 已保存凭据，本应用不读取也不存储密码。'),
            ('中继路由器与跨网段',
             '• 桥接 / AP 模式：设备通常在同一网段，直接点击“开始查找”即可发现。\n'
             '• WISP / 路由 / NAT 二级路由：请连接二级路由器 Wi-Fi 或 LAN 口后刷新网卡重扫。\n'
             '• “扩展查找”会尝试常见私网网段，无法穿透 NAT、访客隔离或防火墙。'),
            ('识别说明与小贴士',
             '• 弱信号环境可在“查找设置”里勾选“耐心模式”。MAC 地址仅同链路可见。\n'
             '• “待验证”表示历史记录或邻居缓存，不影响直接点击连接；可点“探测”即时验证。'),
        ]
        if self.notes:
            sections.append(('最近诊断记录', '\n'.join(f'• {n}' for n in self.notes[-4:])))

        for title, body in sections:
            card = tk.Frame(wrap, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1,
                            padx=p(14), pady=p(11))
            card.pack(fill='x', pady=(0, p(10)))
            tk.Label(card, text=title, bg=SURFACE, fg=INK,
                     font=('Microsoft YaHei UI', 10, 'bold')).pack(anchor='w', pady=(0, p(4)))
            tk.Label(card, text=body, bg=SURFACE, fg=MUTED, justify='left', anchor='w',
                     wraplength=p(430), font=('Microsoft YaHei UI', 9)).pack(anchor='w')

        SoftButton(wrap, text='我知道了', command=dialog.destroy, variant='primary',
                   width=110, height=34, scale=self.ui_scale).pack(anchor='e', pady=(p(4), 0))
        dialog.bind('<Escape>', lambda _: dialog.destroy())
        dialog.transient(self)
        style_window_frame(dialog)
        center_dialog(dialog, self)

    def hide_or_exit(self):
        if not self.minimize_to_tray(quiet=True):
            self.deiconify()
            if messagebox.askyesno('托盘不可用', '无法创建托盘图标。确定退出程序吗？', default='no', parent=self):
                self.close()

    def close(self):
        self.stop_event.set()
        self.destroy()

    def destroy(self):
        self.stop_history()
        self.stop_tray()
        self.stop_display()
        if getattr(self, '_overlay_id', None) is not None:
            self.after_cancel(self._overlay_id)
        if hasattr(self, '_poll_id'):
            self.after_cancel(self._poll_id)
        super().destroy()


def main():
    enable_monitor_dpi()
    if '--self-test' in sys.argv:
        # Packaged-binary smoke test: no network probing and no user-visible test data.
        app = App(persist=False)
        app.withdraw()
        app.merge(Device('192.168.0.88', ports=[5666], evidence=['TCP 响应']))
        app.render()
        assert len(app.tree.get_children()) == 1
        assert '飞牛' in app.devices['192.168.0.88'].kind
        app.nas_only.set(True)
        app.render()
        app.update()
        result = {'version': VERSION, 'gui': 'ok', 'interfaces': [a.address for a in app.interfaces],
                  'device_rendering': 'ok'}
        if '--tray-check' in sys.argv:
            tray_ok = app.minimize_to_tray(quiet=True)
            app.update()
            if tray_ok:
                assert app._tray_hidden and app.state() == 'withdrawn'
                assert app._tray_icon.visible
                app.restore_from_tray()
                app.update()
                assert not app._tray_hidden and app.state() in ('normal', 'zoomed')
                result['tray_hide_restore'] = 'ok'
            else:
                result['tray_hide_restore'] = 'unverified'
                result['tray_error'] = app._tray_error
        if '--report' in sys.argv:
            target = Path(sys.argv[sys.argv.index('--report') + 1])
            target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        app.destroy()
        return
    App().mainloop()


if __name__ == '__main__':
    main()
