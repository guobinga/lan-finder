"""Clear Tactical ACG dashboard layout with Right-Side Live Inspector & Sidebar HUD."""
import tkinter as tk
from tkinter import ttk, messagebox
from lan_widgets import (
    AutoScrollbar, SoftButton, TacticalStatCard, TacticalAccentBar,
    TacticalRadarWidget, InspectorBanner,
    brand_badge, make_tree_icons,
    BG, SURFACE, SURFACE_ALT, BORDER, BORDER_STRONG,
    SIDEBAR, SIDEBAR_CARD, SIDEBAR_BORDER, SIDEBAR_TEXT, SIDEBAR_MUTED,
    INK, INK_SOFT, MUTED, SUBTLE, BLUE, SKY, TEAL, AMBER, CORAL, STRIPE, SELECT_BG, SELECT_FG,
)


def styles(app):
    s = ttk.Style(app)
    s.theme_use('clam')
    app.option_add('*Font', ('Microsoft YaHei UI', 10))
    app.option_add('*TCombobox*Listbox.font', ('Microsoft YaHei UI', 10))
    app.option_add('*TCombobox*Listbox.background', SURFACE)
    app.option_add('*TCombobox*Listbox.foreground', INK)
    app.option_add('*TCombobox*Listbox.selectBackground', SELECT_BG)
    app.option_add('*TCombobox*Listbox.selectForeground', SELECT_FG)

    s.configure('.', font=('Microsoft YaHei UI', 10), background=BG, foreground=INK)
    s.configure('TFrame', background=BG)
    s.configure('TLabel', background=BG, foreground=INK)
    s.configure('TCheckbutton', background=SURFACE, foreground=INK_SOFT, font=('Microsoft YaHei UI', 10))
    s.map('TCheckbutton', background=[('active', SURFACE)], foreground=[('active', BLUE)])

    s.configure('TEntry', padding=(10, 7), fieldbackground=SURFACE_ALT, foreground=INK,
                bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER, insertcolor=BLUE)
    s.map('TEntry',
          bordercolor=[('focus', SKY), ('hover', BORDER_STRONG)],
          lightcolor=[('focus', SKY)],
          fieldbackground=[('focus', SURFACE), ('disabled', '#eef3f9')])

    s.configure('TCombobox', padding=(8, 6), fieldbackground=SURFACE_ALT, foreground=INK,
                background='#e3effe', bordercolor=BORDER, arrowcolor=INK_SOFT, arrowsize=14)
    s.map('TCombobox',
          fieldbackground=[('readonly', SURFACE_ALT), ('disabled', '#eef3f9')],
          selectbackground=[('readonly', SURFACE_ALT)],
          selectforeground=[('readonly', INK)],
          bordercolor=[('focus', SKY), ('hover', BORDER_STRONG)])

    # Frameless crisp Treeview with larger 11pt high-contrast rows
    s.layout('Treeview', [('Treeview.treearea', {'sticky': 'nswe'})])
    s.configure('Treeview',
                rowheight=int(50 * app.ui_scale),
                font=('Microsoft YaHei UI', 11),
                background=SURFACE,
                fieldbackground=SURFACE,
                foreground=INK,
                borderwidth=0,
                relief='flat',
                indent=0)
    s.map('Treeview',
          background=[('selected', SELECT_BG)],
          foreground=[('selected', SELECT_FG)])

    s.configure('Treeview.Heading',
                font=('Microsoft YaHei UI', 10, 'bold'),
                background='#eef5fe',
                foreground='#2a405e',
                borderwidth=0,
                relief='flat',
                padding=(10, 11))
    s.map('Treeview.Heading',
          background=[('active', '#e0ecfc')],
          foreground=[('active', BLUE)])

    s.configure('Horizontal.TProgressbar',
                background=SKY,
                troughcolor='#cfe0f5',
                borderwidth=0,
                thickness=max(4, int(5 * app.ui_scale)))

    # Slim modern arrowless scrollbars
    s.layout('Slim.Vertical.TScrollbar', [
        ('Vertical.Scrollbar.trough', {'sticky': 'ns', 'children': [
            ('Vertical.Scrollbar.thumb', {'expand': '1', 'sticky': 'nswe'})
        ]})
    ])
    s.configure('Slim.Vertical.TScrollbar',
                background='#aecae8',
                troughcolor=SURFACE,
                borderwidth=0,
                bordercolor=SURFACE,
                lightcolor='#aecae8',
                darkcolor='#aecae8',
                width=max(6, int(7 * app.ui_scale)))
    s.map('Slim.Vertical.TScrollbar', background=[('active', SKY)])

    s.layout('Slim.Horizontal.TScrollbar', [
        ('Horizontal.Scrollbar.trough', {'sticky': 'ew', 'children': [
            ('Horizontal.Scrollbar.thumb', {'expand': '1', 'sticky': 'nswe'})
        ]})
    ])
    s.configure('Slim.Horizontal.TScrollbar',
                background='#aecae8',
                troughcolor=SURFACE,
                borderwidth=0,
                bordercolor=SURFACE,
                lightcolor='#aecae8',
                darkcolor='#aecae8',
                width=max(6, int(7 * app.ui_scale)))
    s.map('Slim.Horizontal.TScrollbar', background=[('active', SKY)])


def build(app):
    p = lambda v: int(round(v * app.ui_scale))
    app.configure(bg=BG)
    app._row_buttons = {}
    app._overlay_id = None
    app._tree_icons = make_tree_icons(app, app.ui_scale)
    if not hasattr(app, 'filter_mode'):
        app.filter_mode = 'all'
    app.layout_refs = {}
    refs = app.layout_refs

    def label(parent, text='', size=10, fg=INK, bold=False, font_family='Microsoft YaHei UI', **kw):
        return tk.Label(
            parent, text=text, bg=parent.cget('bg'), fg=fg,
            font=(font_family, size, 'bold' if bold else 'normal'), **kw
        )

    def button(parent, text, command, variant='plain', width=100, **kw):
        return SoftButton(parent, text=text, command=command, variant=variant,
                          width=width, scale=app.ui_scale, **kw)

    # ── Left Tactical Rail ────────────────────────────────────────
    side = tk.Frame(app, bg=SIDEBAR, width=p(218))
    app.side_panel = side
    side.pack(side='left', fill='y')
    side.pack_propagate(False)

    # Top cyan accent line
    tk.Frame(side, bg=SKY, height=max(3, p(3))).pack(fill='x')

    side_inner = tk.Frame(side, bg=SIDEBAR, padx=p(14), pady=p(16))
    refs['side_inner'] = side_inner
    side_inner.pack(fill='both', expand=True)

    brand = tk.Frame(side_inner, bg=SIDEBAR)
    brand.pack(fill='x', pady=(0, p(12)))
    brand_badge(brand, size=42, bg=SIDEBAR, scale=app.ui_scale).pack(side='left')
    brand_txt = tk.Frame(brand, bg=SIDEBAR)
    brand_txt.pack(side='left', padx=(p(10), 0))
    label(brand_txt, '内网寻踪', 14, '#ffffff', True).pack(anchor='w')
    label(brand_txt, 'SYS // LAN FINDER', 8, '#38bdf8', True, font_family='Consolas').pack(anchor='w', pady=(p(1), 0))

    tk.Frame(side_inner, bg=SIDEBAR_BORDER, height=1).pack(fill='x', pady=(0, p(12)))

    nav_head = tk.Frame(side_inner, bg=SIDEBAR)
    nav_head.pack(fill='x', pady=(0, p(8)))
    label(nav_head, 'NAV // 设备分类', 8, '#85a3cf', True, font_family='Consolas').pack(side='left', padx=(p(4), 0))
    TacticalAccentBar(nav_head, color='#2a4068', width=48, height=10, scale=app.ui_scale).pack(side='right')

    app.nav_buttons = {}
    nav_items = (
        ('all',      '01', '全部设备'),
        ('nas',      '02', 'NAS / 存储'),
        ('computer', '03', '电脑 / 远程'),
        ('gateway',  '04', '网关 / 路由'),
        ('iot',      '05', '智能家居'),
    )
    for key, idx_code, title in nav_items:
        is_active = app.filter_mode == key
        btn = button(
            side_inner, title, lambda k=key: app.set_filter(k),
            'dark_active' if is_active else 'dark',
            width=188, height=40, align='left', prefix=idx_code, badge='0', radius=8, font_size=10,
        )
        btn.pack(fill='x', pady=(0, p(4)))
        app.nav_buttons[key] = btn

    # Quick Tools section inside sidebar (fills space with practical one-click shortcuts)
    tools_wrap = tk.Frame(side_inner, bg=SIDEBAR)
    refs['side_tools'] = tools_wrap
    tools_wrap.pack(fill='x', pady=(p(10), 0))
    tk.Frame(tools_wrap, bg=SIDEBAR_BORDER, height=1).pack(fill='x', pady=(0, p(10)))
    th = tk.Frame(tools_wrap, bg=SIDEBAR)
    th.pack(fill='x', pady=(0, p(6)))
    label(th, 'TOOLS // 快捷操作', 8, '#85a3cf', True, font_family='Consolas').pack(side='left', padx=(p(4), 0))
    tool_row = tk.Frame(tools_wrap, bg=SIDEBAR)
    tool_row.pack(fill='x')
    tool_row.columnconfigure(0, weight=1)
    tool_row.columnconfigure(1, weight=1)
    button(tool_row, '临时直连', app.manual_connect, 'dark_tool', width=86, height=32, radius=6, font_size=9).grid(
        row=0, column=0, sticky='ew', padx=(0, p(4))
    )
    button(tool_row, '导出列表', app.export, 'dark_tool', width=86, height=32, radius=6, font_size=9).grid(
        row=0, column=1, sticky='ew', padx=(p(4), 0)
    )

    # Bottom Telemetry Stack (Holographic Radar HUD + NET.LINK card)
    side_foot = tk.Frame(side_inner, bg=SIDEBAR)
    side_foot.pack(side='bottom', fill='x')

    radar = TacticalRadarWidget(side_foot, scale=app.ui_scale, width=188, height=112)
    radar.pack(fill='x', pady=(0, p(10)))
    refs['side_radar'] = radar

    net_card = tk.Frame(
        side_foot, bg=SIDEBAR_CARD,
        highlightbackground=SIDEBAR_BORDER, highlightthickness=1,
        padx=p(12), pady=p(10),
    )
    net_card.pack(fill='x', pady=(0, p(8)))
    refs['side_net_card'] = net_card
    nc_head = tk.Frame(net_card, bg=SIDEBAR_CARD)
    nc_head.pack(fill='x')
    refs['side_net_dot'] = label(nc_head, '●', 9, '#10b981')
    refs['side_net_dot'].pack(side='left')
    label(nc_head, ' NET.LINK', 8, '#38bdf8', True, font_family='Consolas').pack(side='left')
    label(nc_head, 'ACTIVE', 7, '#85a3cf', True, font_family='Consolas').pack(side='right')
    refs['side_ip'] = label(net_card, '未连接', 11, '#ffffff', True, font_family='Consolas')
    refs['side_ip'].pack(anchor='w', pady=(p(5), p(2)))
    gw_row = tk.Frame(net_card, bg=SIDEBAR_CARD)
    gw_row.pack(fill='x')
    refs['side_gw'] = label(gw_row, 'GW —', 9, '#b8cde8', font_family='Consolas', cursor='hand2')
    refs['side_gw'].pack(side='left')
    refs['side_gw'].bind('<Button-1>', lambda _: app.open_gateway())
    refs['side_gw'].bind('<Enter>', lambda _: refs['side_gw'].configure(fg='#38bdf8'))
    refs['side_gw'].bind('<Leave>', lambda _: refs['side_gw'].configure(fg='#b8cde8'))

    from lan_finder import VERSION
    label(side_foot, f'VER {VERSION} // CLEAR-UI', 8, '#6e88b0', True, font_family='Consolas').pack(anchor='w', padx=p(4))

    # ── Main Workspace ────────────────────────────────────────────
    main = tk.Frame(app, bg=BG, padx=p(22), pady=p(16))
    refs['main'] = main
    main.pack(side='left', fill='both', expand=True)
    main.columnconfigure(0, weight=1)
    main.rowconfigure(3, weight=1)

    # Row 0: Top Command Header Card
    top = tk.Frame(main, bg=BG)
    refs['top'] = top
    top.grid(row=0, column=0, sticky='ew', pady=(0, p(12)))
    heading = tk.Frame(top, bg=BG)
    heading.pack(side='left')
    tag_row = tk.Frame(heading, bg=BG)
    tag_row.pack(anchor='w')
    refs['section_code'] = label(tag_row, '01 / ALL DEVICES', 9, BLUE, True, font_family='Consolas')
    refs['section_code'].pack(side='left')
    TacticalAccentBar(tag_row, color='#b0cceb', width=64, height=11, scale=app.ui_scale).pack(side='left', padx=(p(8), 0))
    refs['title'] = label(heading, '局域网设备', 20, INK, True)
    refs['title'].pack(anchor='w', pady=(p(1), 0))
    refs['subtitle'] = label(heading, size=10, fg=MUTED, textvariable=app.summary)
    refs['subtitle'].pack(anchor='w', pady=(p(2), 0))

    def toggle():
        if scan.grid_info():
            scan.grid_remove()
            settings.configure(text='查找设置 ▾')
        else:
            scan.grid()
            settings.configure(text='收起设置 ▴')

    app.stop_btn = button(top, '■  停止查找', app.stop, 'danger_solid', width=120, height=40, state='disabled', radius=8, font_size=10)
    app.scan_btn = button(top, '▶  开始查找', app.start, 'primary', width=124, height=40, radius=8, font_size=10)
    app.scan_btn.pack(side='right')
    settings = button(top, '查找设置 ▾', toggle, 'plain', width=114, height=40, radius=8, font_size=10)
    settings.pack(side='right', padx=(0, p(8)))
    refs['settings_btn'] = settings

    # Row 1: 4 Chamfered ACG KPI Telemetry Cards
    stats = tk.Frame(main, bg=BG)
    refs['stats'] = stats
    stats.grid(row=1, column=0, sticky='ew', pady=(0, p(12)))
    refs['stat_values'] = {}
    stat_specs = (
        ('total',    '01 //', '设备总数',    'NODES',    BLUE,      'all'),
        ('online',   '02 //', '在线响应',    'ACTIVE',   TEAL,      None),
        ('nas',      '03 //', 'NAS / 存储',  'STORAGE',  SKY,       'nas'),
        ('computer', '04 //', '电脑 / 远程', 'TERMINAL', '#4f46e5', 'computer'),
    )
    for idx, (skey, scode, stitle, ssub, scolor, target_filter) in enumerate(stat_specs):
        stats.columnconfigure(idx, weight=1, uniform='kpi')
        card = TacticalStatCard(
            stats, code=scode, title=stitle, sub=ssub, accent=scolor,
            command=(lambda f=target_filter: app.set_filter(f)) if target_filter else None,
            scale=app.ui_scale,
        )
        card.grid(row=0, column=idx, sticky='ew', padx=(0 if idx == 0 else p(10), 0))
        refs['stat_values'][skey] = card

    # Row 2: Collapsible Scan Settings Card
    scan = tk.Frame(
        main, bg=SURFACE,
        highlightbackground=BORDER, highlightthickness=1,
        padx=p(16), pady=p(12),
    )
    refs['scan'] = scan
    scan.grid(row=2, column=0, sticky='ew', pady=(0, p(12)))
    line = tk.Frame(scan, bg=SURFACE)
    refs['nic_line'] = line
    line.pack(fill='x')
    label(line, '网络适配器', 10, INK_SOFT, True).pack(side='left', padx=(0, p(12)))
    app.nic = ttk.Combobox(line, state='readonly', width=38)
    app.nic.pack(side='left', fill='x', expand=True)
    app.nic.bind('<<ComboboxSelected>>', app.select_network)

    refs['nic_info'] = label(scan, size=9, fg=MUTED, textvariable=app.nic_info)
    refs['nic_info'].pack(anchor='w', pady=(p(6), p(10)))

    line = tk.Frame(scan, bg=SURFACE)
    line.pack(fill='x')
    label(line, '查找范围　', 10, INK_SOFT, True).pack(side='left', padx=(0, p(12)))
    app.range_entry = ttk.Entry(line, textvariable=app.network_text)
    app.range_entry.pack(side='left', fill='x', expand=True)
    app.refresh_btn = button(line, '刷新网卡', app.refresh_networks, 'plain', width=92, height=34, radius=7, font_size=9)
    app.refresh_btn.pack(side='left', padx=p(8))
    app.expand_btn = button(line, '扩展查找', app.expanded, 'secondary', width=92, height=34, radius=7, font_size=9)
    app.expand_btn.pack(side='left')
    scan.grid_remove()

    line = tk.Frame(scan, bg=SURFACE)
    refs['scan_hint'] = line
    line.pack(fill='x', pady=(p(8), 0))
    label(line, '支持输入单个 IP 或多个网段（如 192.168.1.0/24），以逗号分隔', 9, MUTED).pack(side='left')
    app.retry_check = ttk.Checkbutton(scan, text='耐心模式（弱信号适用）', variable=app.thorough)
    app.retry_check.pack(in_=line, side='right')

    # Row 3: Split Workspace (Left: Device Table Card, Right: Live Tactical Inspector Panel)
    split = tk.Frame(main, bg=BG)
    refs['split'] = split
    split.grid(row=3, column=0, sticky='nsew')
    split.columnconfigure(0, weight=1)
    split.columnconfigure(1, weight=0)
    split.rowconfigure(0, weight=1)

    # ── Left Card: Device Table ──
    left = tk.Frame(split, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
    refs['left'] = left
    left.grid(row=0, column=0, sticky='nsew')
    left.rowconfigure(3, weight=1)
    left.columnconfigure(0, weight=1)

    tk.Frame(left, bg=SKY, height=2).grid(row=0, column=0, sticky='ew')

    toolbar = tk.Frame(left, bg=SURFACE, padx=p(14), pady=p(10))
    refs['toolbar'] = toolbar
    toolbar.grid(row=1, column=0, sticky='ew')

    # Styled Search Box
    search_box = tk.Frame(
        toolbar, bg=SURFACE_ALT,
        highlightbackground=BORDER, highlightthickness=1,
        padx=p(8), pady=p(4),
    )
    search_box.pack(side='left')
    refs['search_box'] = search_box
    label(search_box, '⌕', 12, BLUE).pack(side='left', padx=(0, p(4)))
    search_inner = tk.Frame(search_box, bg=SURFACE_ALT)
    search_inner.pack(side='left')
    search_entry = tk.Entry(
        search_inner, textvariable=app.search_text, width=20,
        bg=SURFACE_ALT, fg=INK, insertbackground=BLUE,
        relief='flat', bd=0, highlightthickness=0,
        font=('Microsoft YaHei UI', 10),
    )
    search_entry.pack(side='left', ipady=p(2))
    refs['search_entry'] = search_entry
    placeholder = tk.Label(
        search_inner, text='搜索名称、IP、MAC…',
        bg=SURFACE_ALT, fg=SUBTLE, font=('Microsoft YaHei UI', 10), cursor='xterm',
    )
    placeholder.bind('<Button-1>', lambda _: search_entry.focus_set())
    clear_search = tk.Label(
        search_box, text='✕', bg=SURFACE_ALT, fg=MUTED,
        font=('Microsoft YaHei UI', 9, 'bold'), cursor='hand2', padx=p(4),
    )
    clear_search.bind('<Button-1>', lambda _: (app.search_text.set(''), search_entry.focus_set()))
    clear_search.bind('<Enter>', lambda _: clear_search.configure(fg=INK))
    clear_search.bind('<Leave>', lambda _: clear_search.configure(fg=MUTED))

    def sync_search_ui(*_):
        if app.search_text.get():
            placeholder.place_forget()
            clear_search.pack(side='left')
        else:
            clear_search.pack_forget()
            placeholder.place(x=1, rely=0.5, anchor='w')

    search_entry.bind('<FocusIn>', lambda _: search_box.configure(highlightbackground=SKY, bg=SURFACE) or
                      search_inner.configure(bg=SURFACE) or search_entry.configure(bg=SURFACE) or
                      placeholder.configure(bg=SURFACE) or clear_search.configure(bg=SURFACE))
    search_entry.bind('<FocusOut>', lambda _: search_box.configure(highlightbackground=BORDER, bg=SURFACE_ALT) or
                      search_inner.configure(bg=SURFACE_ALT) or search_entry.configure(bg=SURFACE_ALT) or
                      placeholder.configure(bg=SURFACE_ALT) or clear_search.configure(bg=SURFACE_ALT))
    sync_search_ui()
    refs['sync_search_ui'] = sync_search_ui

    filters = ttk.Combobox(toolbar, state='readonly', width=8, values=('全部设备', 'NAS', '电脑', '网关', '智能家居'))
    filters.current(('all', 'nas', 'computer', 'gateway', 'iot').index(app.filter_mode))
    filters.bind('<<ComboboxSelected>>',
                 lambda _: app.set_filter(('all', 'nas', 'computer', 'gateway', 'iot')[filters.current()]))
    refs['filter_combo'] = filters

    def more():
        prev = getattr(app, '_more_menu', None)
        if prev is not None:
            try:
                prev.destroy()
            except tk.TclError:
                pass
        menu = tk.Menu(app, tearoff=False, bg=SURFACE, fg=INK, activebackground=SELECT_BG,
                       activeforeground=SELECT_FG, relief='flat', bd=1)
        app._more_menu = menu
        if not app.side_panel.winfo_ismapped():
            menu.add_command(label='  临时直连…', command=app.manual_connect)
            menu.add_command(label='  打开当前网关管理页', command=app.open_gateway)
            menu.add_command(label='  导出 CSV 列表…', command=app.export)
            menu.add_separator()
        menu.add_command(label='  使用与连接帮助', command=app.help)
        menu.add_separator()
        menu.add_command(
            label='  清空设备列表…',
            command=lambda: messagebox.askyesno(
                '清空列表', '清空所有设备记录？手动分类和备注仍会保留。',
                default='no', parent=app
            ) and app.clear(),
        )
        try:
            menu.tk_popup(options.winfo_rootx(), options.winfo_rooty() + options.winfo_height() + 2)
        finally:
            menu.grab_release()

    options = button(toolbar, '更多 ▾', more, 'plain', width=70, height=34, radius=7, font_size=10)
    options.pack(side='right')
    refs['更多'] = options
    # Narrow-only single-device toolbar buttons (hidden automatically when Right Inspector is visible)
    for title, fn, variant, bw in [
        ('详情', app.show_device_details, 'plain', 56),
        ('编辑', app.edit_device, 'plain', 56),
        ('探测', app.probe_selected_device, 'plain', 56),
    ]:
        btn = button(toolbar, title, fn, variant, width=bw, height=34, radius=7, font_size=10)
        btn.pack(side='right', padx=(0, p(6)))
        refs[title] = btn
    for title, fn, variant, bw in [
        ('探测全部', app.probe_all_devices, 'plain', 84),
        ('＋ 添加', app.add_device, 'secondary', 82),
    ]:
        btn = button(toolbar, title, fn, variant, width=bw, height=34, radius=7, font_size=10)
        btn.pack(side='right', padx=(0, p(6)))
        refs[title] = btn

    app._search_trace = app.search_text.trace_add('write', lambda *_: (sync_search_ui(), app.render()))

    tk.Frame(left, bg=BORDER, height=1).grid(row=2, column=0, sticky='ew')

    table = tk.Frame(left, bg=SURFACE)
    table.grid(row=3, column=0, sticky='nsew')
    table.rowconfigure(0, weight=1)
    table.columnconfigure(0, weight=1)

    columns = ('name', 'ip', 'kind', 'status', 'action')
    app.tree = ttk.Treeview(table, columns=columns, show='tree headings', selectmode='browse', height=3)
    app.tree.heading('#0', text='', anchor='center')
    app.tree.column('#0', width=p(42), minwidth=p(36), stretch=False, anchor='center')
    col_specs = (
        ('name',   '设备名称 / 备注', 180),
        ('ip',     'IP 地址',         142),
        ('kind',   '类型',             94),
        ('status', '状态',            104),
        ('action', '快捷操作',        122),
    )
    app._col_titles = {col: title for col, title, _ in col_specs}
    app._sort_state = ('ip', False)
    for col, title, width in col_specs:
        app.tree.heading(
            col, text=title, anchor='w',
            command=(lambda c=col: app.sort_by(c)) if col != 'action' else '',
        )
        app.tree.column(col, width=p(width), minwidth=p(68), stretch=(col == 'name'), anchor='w')

    # High-contrast row tags (cache is crisp dark slate #1e2f47, NOT faint washed-out grey!)
    app.tree.tag_configure('nas', foreground='#007058')
    app.tree.tag_configure('computer', foreground='#1546c4')
    app.tree.tag_configure('router', foreground='#a35600')
    app.tree.tag_configure('iot', foreground='#c73a1d')
    app.tree.tag_configure('local', foreground='#0369a1')
    app.tree.tag_configure('cache', foreground='#24364f')
    app.tree.tag_configure('stripe', background=STRIPE)

    scroll = AutoScrollbar(table, orient='vertical', style='Slim.Vertical.TScrollbar',
                           command=lambda *a: app.scroll_table('y', *a))
    hscroll = AutoScrollbar(table, orient='horizontal', style='Slim.Horizontal.TScrollbar',
                            command=lambda *a: app.scroll_table('x', *a))
    app.tree.configure(
        yscrollcommand=lambda *a: (scroll.set(*a), app.schedule_buttons()),
        xscrollcommand=lambda *a: (hscroll.set(*a), app.schedule_buttons()),
    )
    app.tree.grid(row=0, column=0, sticky='nsew')
    scroll.grid(row=0, column=1, sticky='ns', padx=(0, 2), pady=2)
    hscroll.grid(row=1, column=0, sticky='ew', padx=2, pady=(0, 2))

    app.tree.bind('<Double-1>', lambda _: app.open_device())
    app.tree.bind('<<TreeviewSelect>>', app.details)
    app.tree.bind('<Button-3>', app.popup_device_menu)
    for event in ('<Configure>', '<MouseWheel>', '<KeyRelease>'):
        app.tree.bind(event, lambda _: app.schedule_buttons(), add='+')

    detail_sep = tk.Frame(left, bg='#dbe8f7', height=1)
    detail_sep.grid(row=4, column=0, sticky='ew')
    refs['detail_sep'] = detail_sep
    detail_bar = tk.Frame(left, bg='#f3f8ff', padx=p(14), pady=p(9))
    detail_bar.grid(row=5, column=0, sticky='ew')
    refs['detail_bar'] = detail_bar
    app.detail_text = tk.StringVar(value='双击设备或点击右侧按钮即可连接，右键查看更多操作。')
    refs['detail_note'] = label(
        detail_bar, size=9, fg=INK_SOFT, textvariable=app.detail_text,
        anchor='w', wraplength=p(560),
    )
    refs['detail_note'].pack(fill='x')

    app.empty_frame = tk.Frame(table, bg=SURFACE, padx=p(24), pady=p(20))
    brand_badge(app.empty_frame, size=60, bg=SURFACE, scale=app.ui_scale).pack(pady=(0, p(12)))
    label(app.empty_frame, 'EMPTY // 暂无匹配设备', 12, INK, True).pack()
    label(app.empty_frame, '点击右上角“开始查找”扫描局域网，或手动添加常用设备。', 10, MUTED).pack(pady=(p(6), 0))
    app.empty_frame.place(relx=0.5, rely=0.48, anchor='center')

    # ── Right Panel: Live Tactical Device Inspector ───────────────
    inspector = tk.Frame(split, bg=SURFACE, width=p(322), highlightbackground=BORDER, highlightthickness=1)
    refs['inspector'] = inspector
    inspector.grid(row=0, column=1, sticky='nsew', padx=(p(14), 0))
    inspector.pack_propagate(False)

    banner = InspectorBanner(inspector, scale=app.ui_scale, height=96)
    banner.pack(fill='x')
    refs['insp_banner'] = banner

    insp_body = tk.Frame(inspector, bg=SURFACE, padx=p(16), pady=p(14))
    insp_body.pack(fill='both', expand=True)

    sec_head = tk.Frame(insp_body, bg=SURFACE)
    sec_head.pack(fill='x', pady=(0, p(8)))
    label(sec_head, 'TELEMETRY // 设备参数', 8, BLUE, True, font_family='Consolas').pack(side='left')
    TacticalAccentBar(sec_head, color='#d6e5f7', width=56, height=9, scale=app.ui_scale).pack(side='right')

    spec_grid = tk.Frame(insp_body, bg=SURFACE)
    spec_grid.pack(fill='x')
    spec_grid.columnconfigure(1, weight=1)
    refs['insp_fields'] = {}
    spec_rows = (
        ('ip',       'IP 地址',   True),
        ('mac',      'MAC / 厂商', True),
        ('url',      '管理地址',  True),
        ('latency',  '网络延迟',  True),
        ('host',     '主机 / 标题', False),
        ('evidence', '发现依据',  False),
        ('seen',     '上次响应',  True),
    )
    for idx, (fkey, ftitle, is_mono) in enumerate(spec_rows):
        if idx > 0:
            tk.Frame(spec_grid, bg='#ebf2fb', height=1).grid(row=idx * 2 - 1, column=0, columnspan=2, sticky='ew', pady=p(5))
        label(spec_grid, ftitle, 9, MUTED, True).grid(row=idx * 2, column=0, sticky='nw', padx=(0, p(10)), pady=p(1))
        val_lbl = tk.Label(
            spec_grid, text='—', bg=SURFACE, fg=INK,
            font=('Consolas' if is_mono else 'Microsoft YaHei UI', 10, 'bold' if fkey == 'ip' else 'normal'),
            anchor='w', justify='left', wraplength=p(195),
        )
        val_lbl.grid(row=idx * 2, column=1, sticky='ew', pady=p(1))
        refs['insp_fields'][fkey] = val_lbl

    # Open Ports Chip Strip
    tk.Frame(insp_body, bg='#ebf2fb', height=1).pack(fill='x', pady=(p(10), p(10)))
    label(insp_body, 'OPEN PORTS // 服务端口', 8, BLUE, True, font_family='Consolas').pack(anchor='w', pady=(0, p(7)))
    ports_box = tk.Frame(insp_body, bg=SURFACE)
    ports_box.pack(fill='x')
    refs['insp_ports'] = ports_box

    # Inspector Bottom Action Deck
    insp_actions = tk.Frame(inspector, bg=SURFACE_ALT, padx=p(16), pady=p(14))
    insp_actions.pack(side='bottom', fill='x')
    tk.Frame(inspector, bg=BORDER, height=1).pack(side='bottom', fill='x')

    insp_primary = button(insp_actions, '请选择设备', app.open_device, 'primary', width=286, height=38, radius=8, font_size=10, state='disabled')
    insp_primary.pack(fill='x', pady=(0, p(8)))
    refs['insp_primary'] = insp_primary

    sub_acts = tk.Frame(insp_actions, bg=SURFACE_ALT)
    sub_acts.pack(fill='x')
    sub_acts.columnconfigure(0, weight=1)
    sub_acts.columnconfigure(1, weight=1)
    sub_acts.columnconfigure(2, weight=1)
    b_probe = button(sub_acts, '探测', app.probe_selected_device, 'plain', width=86, height=33, radius=7, font_size=9, state='disabled')
    b_edit = button(sub_acts, '编辑', app.edit_device, 'plain', width=86, height=33, radius=7, font_size=9, state='disabled')
    b_copy = button(sub_acts, '复制 IP', app.copy_ip, 'plain', width=86, height=33, radius=7, font_size=9, state='disabled')
    b_probe.grid(row=0, column=0, sticky='ew', padx=(0, p(4)))
    b_edit.grid(row=0, column=1, sticky='ew', padx=p(2))
    b_copy.grid(row=0, column=2, sticky='ew', padx=(p(4), 0))
    refs['insp_probe'] = b_probe
    refs['insp_edit'] = b_edit
    refs['insp_copy'] = b_copy

    # Row 4: Footer Status & Progress
    foot = tk.Frame(main, bg=BG)
    refs['foot'] = foot
    foot.grid(row=4, column=0, sticky='ew', pady=(p(10), 0))
    app.progress = ttk.Progressbar(foot, mode='determinate', style='Horizontal.TProgressbar')
    if app.running:
        app.progress.pack(fill='x', pady=(0, p(6)))
    foot_row = tk.Frame(foot, bg=BG)
    foot_row.pack(fill='x')
    refs['status_dot'] = label(foot_row, '◆', 9, BLUE)
    refs['status_dot'].pack(side='left', padx=(0, p(6)))
    refs['status_label'] = label(foot_row, size=10, fg=INK_SOFT, textvariable=app.status, anchor='w', wraplength=p(960))
    refs['status_label'].pack(side='left', fill='x', expand=True)
