from pathlib import Path
import sys
import winreg
import win32api, win32con, win32gui

RUN=r'Software\Microsoft\Windows\CurrentVersion\Run'
NAME='LanFinderTray'
CLASS='LanFinderDesktopTray143'
WAKE=win32con.WM_APP+46

def startup_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,RUN) as key:
            return winreg.QueryValueEx(key,NAME)[0]==command()
    except OSError:
        return False

def command():
    return f'"{sys.executable}" --tray'

def startup(enable):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,RUN,0,winreg.KEY_SET_VALUE) as key:
        if enable:
            winreg.SetValueEx(key,NAME,0,winreg.REG_SZ,command())
        else:
            try:
                winreg.DeleteValue(key,NAME)
            except FileNotFoundError:
                pass

def confirm_exit():
    return win32gui.MessageBox(0,'退出后将停止后台运行和当前查找。确定退出吗？','退出内网寻踪',
        win32con.MB_YESNO|win32con.MB_DEFBUTTON2|win32con.MB_ICONQUESTION|win32con.MB_TOPMOST)==win32con.IDYES

def ask_startup():
    return win32gui.MessageBox(
        0,
        '是否开启「开机静默启动」？\n开启后系统登录时将在托盘静默常驻（不自动扫描），随时可在托盘图标右键开关。',
        '内网寻踪 · 首次运行设置',
        win32con.MB_YESNO|win32con.MB_DEFBUTTON2|win32con.MB_ICONQUESTION|win32con.MB_TOPMOST,
    )==win32con.IDYES

def launch():
    if '--self-test' in sys.argv:
        from lan_finder import main
        return main()
    import win32event
    silent='--tray' in sys.argv
    mutex=win32event.CreateMutex(None,False,r'Local\LanFinderDesktop143')
    if win32api.GetLastError()==183:
        if not silent:
            for _ in range(50):
                hwnd=win32gui.FindWindow(CLASS,None)
                if hwnd:
                    win32gui.PostMessage(hwnd,WAKE,0,0)
                    break
                win32api.Sleep(100)
        return
    from lan_tray import WindowsTray
    error=''
    marker=Path(sys.executable).parent/'data'/'startup-prompted'
    if not silent and getattr(sys,'frozen',False) and not marker.exists():
        try:
            marker.parent.mkdir(parents=True,exist_ok=True)
            marker.touch()
            if not startup_enabled() and ask_startup():
                startup(True)
        except OSError as exc:
            error=f'开机启动设置失败，请右键托盘图标重新开启。{exc}'
    events=[]
    def pending(kind,data):
        events.append((kind,data))
        win32gui.PostQuitMessage(0)
    tray=WindowsTray(pending)
    try:
        if silent:
            import time
            for attempt in range(15):
                try:
                    tray.show()
                    break
                except Exception:
                    time.sleep(1)
            if not tray.visible:
                return
            while True:
                win32gui.PumpMessages()
                if not events:
                    return
                kind,_=events.pop(0)
                if kind=='tray_exit':
                    if confirm_exit():
                        return
                elif kind=='tray_restore':
                    break
                elif kind=='tray_error':
                    return
        else:
            try:
                tray.show()
            except Exception:
                error='托盘暂不可用，关闭窗口时会重试。'
        from lan_finder import App,enable_monitor_dpi
        enable_monitor_dpi()
        app=App()
        tray.emit=app.enqueue
        app._tray_icon=tray
        if error:
            app.status.set(error)
        app.mainloop()
    finally:
        tray.close()

if __name__=='__main__':
    launch()
