import unittest
from unittest.mock import patch
import win32con
import win32gui

from lan_finder import App
from lan_engine import Device
from lan_tray import WindowsTray


class FakeTray:
    def __init__(self,emit):
        self.emit=emit
        self.visible=False
        self.closed=False
    def show(self):
        self.visible=True
    def close(self):
        self.visible=False
        self.closed=True


class TrayTests(unittest.TestCase):
    def test_hide_restore_preserves_running_scan_and_results(self):
        app=App(persist=False)
        try:
            app.update()
            app.running=True
            app.set_busy(True)
            app.progress.configure(maximum=254,value=80)
            with patch('lan_tray.WindowsTray',FakeTray):
                app.minimize_to_tray()
            tray=app._tray_icon
            app.update()
            self.assertEqual(app.state(),'withdrawn')
            self.assertTrue(app._tray_hidden)
            self.assertTrue(tray.visible)
            self.assertFalse(app.stop_event.is_set())
            app.enqueue('device',Device('192.168.88.12',ports=[5666],evidence=['TCP response']))
            app.poll()
            self.assertIn('192.168.88.12',app.devices)
            app.enqueue('tray_restore',None)
            app.poll()
            app.update()
            self.assertFalse(app._tray_hidden)
            self.assertEqual(app.state(),'normal')
            self.assertTrue(app.running)
            self.assertEqual(float(app.progress.cget('value')),80)
        finally:
            app.destroy()
        self.assertTrue(tray.closed)

    def test_caption_minimize_goes_to_tray(self):
        app=App(persist=False)
        try:
            app.update()
            with patch('lan_tray.WindowsTray',FakeTray):
                app.iconify()
                app.after(120,app.quit)
                app.mainloop()
            self.assertTrue(app._tray_hidden)
            self.assertEqual(app.state(),'withdrawn')
        finally:
            app.destroy()

    def test_failure_keeps_window_accessible(self):
        app=App(persist=False)
        try:
            app.update()
            with patch('lan_tray.WindowsTray',side_effect=OSError('Tray unavailable')),patch('tkinter.messagebox.showerror') as showerror:
                app.minimize_to_tray()
            app.update()
            self.assertFalse(app._tray_hidden)
            self.assertEqual(app.state(),'normal')
            showerror.assert_called_once()
        finally:
            app.destroy()

    def test_native_messages_menu_and_cleanup(self):
        app=App(persist=False)
        events=[]
        tray=WindowsTray(lambda kind,data:events.append((kind,data)))
        hwnd=tray.hwnd
        try:
            with patch('lan_tray.win32gui.Shell_NotifyIcon') as notify:
                tray.show()
                tray.show()
                self.assertEqual(notify.call_count,1)
                win32gui.PostMessage(hwnd,tray.callback_message,1,win32con.WM_LBUTTONUP)
                app.update()
                self.assertIn(('tray_restore',None),events)
                with patch('lan_tray.win32gui.TrackPopupMenu',return_value=1002),patch('lan_tray.win32gui.SetForegroundWindow'):
                    tray.popup_menu()
                self.assertIn(('tray_exit',None),events)
                tray.window_proc(hwnd,tray.restart_message,0,0)
                self.assertEqual(notify.call_count,2)
                tray.close()
                self.assertEqual(notify.call_args.args[0],win32gui.NIM_DELETE)
            self.assertFalse(win32gui.IsWindow(hwnd))
        finally:
            tray.close()
            app.destroy()

    @patch('lan_finder.confirm_exit',return_value=True)
    def test_exit_event_stops_background_work(self,confirm):
        app=App(persist=False)
        with patch('lan_tray.WindowsTray',FakeTray):
            app.minimize_to_tray()
        tray=app._tray_icon
        app.enqueue('tray_exit',None)
        app.poll()
        self.assertTrue(app.stop_event.is_set())
        self.assertTrue(tray.closed)


if __name__=='__main__':
    unittest.main()
