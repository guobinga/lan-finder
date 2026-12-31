"""Windows notification-area icon, serviced by Tk's existing Windows event loop."""
from pathlib import Path
import sys
from lan_launcher import CLASS,WAKE,startup,startup_enabled

import win32api
import win32con
import win32gui


class WindowsTray:
    def __init__(self,emit,icon_path=None):
        self.emit=emit
        self.hwnd=None
        self.icon=None
        self.visible=False
        self.instance=win32api.GetModuleHandle(None)
        self.class_name=CLASS
        self.callback_message=win32con.WM_APP+23
        self.restart_message=win32gui.RegisterWindowMessage('TaskbarCreated')
        self.registered=False
        try:
            wc=win32gui.WNDCLASS()
            wc.hInstance=self.instance
            wc.lpszClassName=self.class_name
            wc.lpfnWndProc=self.window_proc
            win32gui.RegisterClass(wc)
            self.registered=True
            self.hwnd=win32gui.CreateWindow(self.class_name,'内网寻踪托盘',0,0,0,0,0,0,0,self.instance,None)
            path=icon_path or Path(getattr(sys,'_MEIPASS',Path(__file__).parent/'assets'))/'app.ico'
            self.icon=win32gui.LoadImage(0,str(path),win32con.IMAGE_ICON,32,32,win32con.LR_LOADFROMFILE)
        except Exception:
            self.close()
            raise

    def show(self):
        if not self.visible:
            flags=win32gui.NIF_ICON|win32gui.NIF_MESSAGE|win32gui.NIF_TIP
            win32gui.Shell_NotifyIcon(win32gui.NIM_ADD,
                (self.hwnd,1,flags,self.callback_message,self.icon,'内网寻踪 · 点击恢复，右键退出'))
            self.visible=True

    def window_proc(self,hwnd,message,wparam,lparam):
        if message==WAKE:
            self.emit('tray_restore',None)
            return 0
        if message==self.callback_message:
            if lparam in (win32con.WM_LBUTTONUP,win32con.WM_LBUTTONDBLCLK):
                self.emit('tray_restore',None)
            elif lparam==win32con.WM_RBUTTONUP:
                self.popup_menu()
            return 0
        if message==self.restart_message:
            self.visible=False
            try:
                self.show()
            except Exception as exc:
                self.emit('tray_error',str(exc))
            return 0
        if message==win32con.WM_DESTROY:
            # Do not PostQuitMessage: this thread also hosts the main Tk window.
            return 0
        return win32gui.DefWindowProc(hwnd,message,wparam,lparam)

    def popup_menu(self):
        menu=win32gui.CreatePopupMenu()
        try:
            win32gui.AppendMenu(menu,win32con.MF_STRING,1001,'显示主窗口')
            checked=startup_enabled()
            win32gui.AppendMenu(menu,win32con.MF_CHECKED if checked else 0,1003,'开机静默启动')
            win32gui.AppendMenu(menu,win32con.MF_SEPARATOR,0,'')
            win32gui.AppendMenu(menu,win32con.MF_STRING,1002,'退出程序')
            win32gui.SetForegroundWindow(self.hwnd)
            x,y=win32gui.GetCursorPos()
            choice=win32gui.TrackPopupMenu(menu,win32con.TPM_RETURNCMD|win32con.TPM_NONOTIFY|win32con.TPM_RIGHTBUTTON,
                                          x,y,0,self.hwnd,None)
            win32gui.PostMessage(self.hwnd,win32con.WM_NULL,0,0)
            if choice==1003:
                try:
                    startup(not checked)
                except OSError as exc:
                    win32gui.MessageBox(0,str(exc),'启动项设置失败',win32con.MB_ICONERROR)
            elif choice==1001:
                self.emit('tray_restore',None)
            elif choice==1002:
                self.emit('tray_exit',None)
        finally:
            win32gui.DestroyMenu(menu)

    def close(self):
        if self.visible and self.hwnd:
            try:
                win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE,(self.hwnd,1))
            except win32gui.error:
                pass
        self.visible=False
        if self.hwnd:
            if win32gui.IsWindow(self.hwnd):
                win32gui.DestroyWindow(self.hwnd)
            self.hwnd=None
        if self.icon:
            win32gui.DestroyIcon(self.icon)
            self.icon=None
        if self.registered:
            win32gui.UnregisterClass(self.class_name,self.instance)
            self.registered=False


class TraySupport:
    def init_tray(self):
        self._tray_icon=None
        self._tray_hidden=False
        self._tray_restore_state='normal'
        self._closing=False
        self.bind('<Unmap>',self._on_window_unmap,add='+')
        self.bind('<Map>',self._on_window_map,add='+')
        self.bind('<Configure>',self._on_window_map,add='+')

    def _on_window_map(self,event):
        if event.widget is self and not self._closing:
            state=self.state()
            if state in ('normal','zoomed'):
                self._tray_restore_state=state

    def _on_window_unmap(self,event):
        if event.widget is self and not self._closing and self.state()=='iconic':
            self.minimize_to_tray()

    def minimize_to_tray(self,quiet=False):
        if self._closing or self._tray_hidden:
            return self._tray_hidden
        state=self.state()
        if state in ('normal','zoomed'):
            self._tray_restore_state=state
        try:
            if self._tray_icon is None:
                self._tray_icon=WindowsTray(self.enqueue)
            # Register the icon before hiding so a failed tray cannot strand the app.
            self._tray_icon.show()
        except Exception as exc:
            if self._tray_icon:
                self._tray_icon.close()
                self._tray_icon=None
            self._tray_error=str(exc)
            if not quiet:
                self.deiconify()
                from tkinter import messagebox
                messagebox.showerror('无法最小化到托盘',
                    f'Windows 未允许添加托盘图标，窗口已保留。\n'
                    f'若通过受限工具启动，请关闭后从文件夹直接双击 EXE 重试。\n\n{exc}',parent=self)
            return False
        self._tray_hidden=True
        self.withdraw()
        return True

    def restore_from_tray(self):
        if self._closing:
            return
        self._tray_hidden=False
        self.deiconify()
        self.state(self._tray_restore_state)
        self.lift()
        self.focus_force()
        self.fit_current_monitor()

    def stop_tray(self):
        self._closing=True
        if getattr(self,'_tray_icon',None) is not None:
            self._tray_icon.close()
            self._tray_icon=None
