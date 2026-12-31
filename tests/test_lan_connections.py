import unittest
from unittest.mock import patch
from lan_engine import Device
from lan_connections import rdp_command, launch_rdp
from lan_finder import App


class ConnectionTests(unittest.TestCase):
    def test_nas_and_pc_choose_different_connections(self):
        self.assertEqual(Device('192.168.0.2', ports=[5666,3389]).connection_mode,'web')
        self.assertEqual(Device('192.168.0.3', ports=[3389,80]).connection_mode,'rdp')
        self.assertEqual(Device('192.168.0.4', saved_rdp=True).connection_mode,'rdp')
        self.assertEqual(Device('192.168.0.5', ports=[445]).connection_mode,'choose')
        self.assertFalse(Device('192.168.0.5', ports=[445]).nas_hint)
        self.assertEqual(Device('192.168.0.6', local=True).connection_mode,'local')

    def test_rdp_uses_system_client_without_password_or_prompt_flags(self):
        command=rdp_command('192.168.0.68')
        self.assertTrue(command[0].lower().endswith('system32\\mstsc.exe'))
        self.assertEqual(command[1:],['/v:192.168.0.68'])
        with self.assertRaises(ValueError):
            rdp_command('192.168.0.68 & calc.exe')
        with patch('lan_connections.subprocess.Popen') as popen:
            launch_rdp('192.168.0.114')
        self.assertEqual(popen.call_args.args[0][1],'/v:192.168.0.114')
        self.assertNotIn('shell',popen.call_args.kwargs)

    def test_row_buttons_launch_expected_handler(self):
        app=App(persist=False)
        try:
            app.merge(Device('192.168.0.10',title='fnOS',ports=[5666],evidence=['TCP 响应']))
            app.merge(Device('192.168.0.20',ports=[3389],evidence=['TCP 响应']))
            app.render()
            app.update()
            app.position_buttons()
            self.assertEqual(len(app._row_buttons),2)
            self.assertTrue(app.layout_refs['编辑'].winfo_ismapped() or app.layout_refs['insp_edit'].winfo_ismapped())
            self.assertTrue(app.layout_refs['详情'].winfo_ismapped() or app.layout_refs['inspector'].winfo_ismapped())
            with patch('lan_actions.webbrowser.open',return_value=True) as browser, patch('lan_actions.launch_rdp') as remote:
                app._row_buttons['192.168.0.10'].invoke()
                browser.assert_called_once_with('http://192.168.0.10:5666')
                remote.assert_not_called()
                app._row_buttons['192.168.0.20'].invoke()
                remote.assert_called_once_with('192.168.0.20')
            self.assertIn('远程桌面',app._row_buttons['192.168.0.20'].text)
            app.set_filter('nas')
            app.update()
            self.assertEqual(app.tree.get_children(),('192.168.0.10',))
            self.assertNotIn('192.168.0.20',app._row_buttons)
            app.set_filter('computer')
            self.assertEqual(app.tree.get_children(),('192.168.0.20',))
        finally:
            app.destroy()

    def test_scroll_buttons_remain_attached_to_correct_device(self):
        app=App(persist=False)
        try:
            for i in range(1,41):
                app.merge(Device(f'192.168.88.{i}',ports=[3389],evidence=['TCP 响应']))
            app.render()
            app.update()
            app.scroll_table('y','moveto',1)
            app.update()
            app.position_buttons()
            self.assertIn('192.168.88.40',app._row_buttons)
            self.assertNotIn('192.168.88.1',app._row_buttons)
            with patch('lan_actions.launch_rdp') as remote:
                app._row_buttons['192.168.88.40'].invoke()
                remote.assert_called_once_with('192.168.88.40')
        finally:
            app.destroy()

    def test_context_menu_stays_alive_for_async_windows_command_dispatch(self):
        app=App(persist=False)
        try:
            app.merge(Device('192.168.88.15',mac='18:60:24:00:00:01',ports=[3389],evidence=['TCP 响应']))
            app.render()
            app.update()
            class FakeEvent:
                x_root=100
                y_root=100
                y=0
            with patch('tkinter.Menu.tk_popup'):
                app.popup_device_menu(FakeEvent(),address='192.168.88.15')
            # Menu must NOT be destroyed immediately after tk_popup, otherwise Windows WM_COMMAND drops the callback.
            self.assertTrue(app._context_menu.winfo_exists())
            with patch('lan_actions.launch_rdp') as remote:
                app._context_menu.invoke(0)
                remote.assert_called_once_with('192.168.88.15')
        finally:
            app.destroy()


if __name__=='__main__':
    unittest.main()
