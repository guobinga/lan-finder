from contextlib import contextmanager
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lan_engine import Device,Interface
from lan_finder import App
from lan_inventory import InventoryStore,InventoryError,mac_vendor


class InventoryTests(unittest.TestCase):
    def test_manual_add_is_saved_without_scan_and_restores_as_pending(self):
        with self.app() as app:
            app.set_filter('nas')
            app.search_text.set('no-match')
            with patch('lan_finder.Scanner') as scanner:
                self.assertTrue(app.add_manual_device(' 192.168.88.68 ','computer','工作电脑'))
                scanner.assert_not_called()
            self.assertEqual(app.tree.selection(),('192.168.88.68',))
            self.assertTrue(app.devices['192.168.88.68'].remembered)
            self.assertEqual(app.devices['192.168.88.68'].last_seen,'')
        with self.app() as app:
            d=app.devices['192.168.88.68']
            self.assertEqual(d.alias,'工作电脑')
            self.assertEqual(d.connection_mode,'rdp')
            self.assertTrue(d.cached)
            app.merge(Device(d.address,ports=[3389],evidence=['TCP 响应']))
            self.assertFalse(d.remembered)
            self.assertEqual(d.alias,'工作电脑')

    def test_manual_add_existing_ip_preserves_live_discovery(self):
        with self.app() as app:
            app.merge(Device('192.168.88.68',ports=[5666],evidence=['TCP 响应']))
            self.assertTrue(app.add_manual_device('192.168.88.68','nas','飞牛'))
            self.assertEqual(len(app.devices),1)
            d=app.devices['192.168.88.68']
            self.assertFalse(d.cached)
            self.assertEqual(d.ports,[5666])
            self.assertEqual(d.connection_mode,'web')

    def test_invalid_manual_add_does_not_change_history(self):
        with self.app() as app:
            for ip in ('','8.8.8.8','127.0.0.1','192.168.0.999','http://192.168.0.68'):
                with self.subTest(ip=ip),self.assertRaises(ValueError):
                    app.add_manual_device(ip)
            self.assertEqual(app.devices,{})
            self.assertFalse(self.path.exists())

    def test_manual_add_save_failure_rolls_back(self):
        with self.app() as app:
            with patch.object(app.history,'save',side_effect=InventoryError('disk error')):
                self.assertFalse(app.add_manual_device('192.168.88.68','computer','失败'))
            self.assertNotIn('192.168.88.68',app.devices)
            self.assertEqual(app.history.profiles,{})

    def test_edit_address_and_web_connection(self):
        with self.app() as app:
            app.merge(Device('192.168.88.8',mac='18:60:24:00:00:01',ports=[80],evidence=['TCP 响应']))
            app.set_device_profile('192.168.88.8','nas','飞牛')
            app.add_manual_device('192.168.88.9','computer','电脑')
            with self.assertRaises(ValueError):
                app.add_manual_device('192.168.88.9','nas',original='192.168.88.8')
            with patch.object(app.history,'save',side_effect=InventoryError('error')):
                self.assertFalse(app.add_manual_device('192.168.88.10','nas',original='192.168.88.8'))
            self.assertIn('192.168.88.8',app.devices)
            self.assertTrue(app.add_manual_device('192.168.88.10','nas','飞牛',original='192.168.88.8',port='9443',scheme='https'))
        with self.app() as app:
            self.assertNotIn('192.168.88.8',app.devices)
            d=app.devices['192.168.88.10']
            self.assertEqual((d.alias,d.url,d.cached,d.mac,d.ports),('飞牛','https://192.168.88.10:9443',True,'',[]))
            self.assertEqual(app.devices['192.168.88.9'].alias,'电脑')

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='lanfinder-test-')
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'data'/'devices.json'

    @contextmanager
    def app(self):
        app=App(storage_path=self.path)
        app.withdraw()
        try:
            yield app
        finally:
            app.destroy()

    def test_restart_restores_devices_without_scanning_or_claiming_online(self):
        with self.app() as app:
            app.merge(Device('192.168.88.12',title='fnOS',ports=[5666],evidence=['TCP 响应']))
            self.assertTrue(app.save_history())
        with self.app() as app:
            self.assertFalse(app.running)
            d=app.devices['192.168.88.12']
            self.assertTrue(d.remembered)
            self.assertTrue(d.cached)
            self.assertIn('待验证',d.availability)
            self.assertEqual(d.connection_mode,'web')
            app.tree.selection_set(d.address)
            with patch('lan_actions.webbrowser.open',return_value=True) as browser:
                app.open_device()
                browser.assert_called_once_with('http://192.168.88.12:5666')

    def test_manual_category_alias_connection_and_filter_survive_restart(self):
        with self.app() as app:
            app.merge(Device('192.168.88.28',ports=[80],mac='18:60:24:00:00:01',evidence=['TCP 响应']))
            app.set_device_profile('192.168.88.28','computer','实验电脑')
            self.assertEqual(app.devices['192.168.88.28'].connection_mode,'rdp')
        with self.app() as app:
            d=app.devices['192.168.88.28']
            self.assertEqual(d.alias,'实验电脑')
            self.assertEqual(d.manual_category,'computer')
            app.set_filter('computer')
            self.assertEqual(app.tree.get_children(),(d.address,))
            app.merge(Device(d.address,title='Web service',ports=[80],evidence=['TCP 响应']))
            self.assertEqual(d.connection_mode,'rdp')
            self.assertFalse(d.remembered)
            self.assertEqual(d.alias,'实验电脑')

    def test_shared_mac_does_not_remove_an_ip_or_copy_its_category(self):
        with self.app() as app:
            mac='18:60:24:00:00:01'
            app.merge(Device('192.168.88.28',mac=mac,evidence=['TCP 响应']))
            app.set_device_profile('192.168.88.28','computer','工作站')
            app.merge(Device('192.168.88.29',mac=mac,evidence=['TCP 响应']))
            self.assertIn('192.168.88.28',app.devices)
            self.assertEqual(app.devices['192.168.88.28'].alias,'工作站')
            self.assertEqual(app.devices['192.168.88.29'].alias,'')
            self.assertEqual(app.devices['192.168.88.29'].manual_category,'auto')
            app.set_device_profile('192.168.88.29','nas','飞牛')
        with self.app() as app:
            self.assertEqual(set(app.devices),{'192.168.88.28','192.168.88.29'})
            self.assertEqual(app.devices['192.168.88.28'].manual_category,'computer')
            self.assertEqual(app.devices['192.168.88.29'].manual_category,'nas')
            self.assertEqual(app.devices['192.168.88.29'].alias,'飞牛')

    def test_new_mac_on_old_ip_does_not_inherit_category(self):
        with self.app() as app:
            app.merge(Device('192.168.88.28',mac='18:60:24:00:00:01',evidence=['TCP 响应']))
            app.set_device_profile('192.168.88.28','computer','工作站')
            app.merge(Device('192.168.88.28',mac='74:56:3C:00:00:02',ports=[5666],evidence=['TCP 响应']))
            d=app.devices['192.168.88.28']
            self.assertEqual(d.alias,'')
            self.assertEqual(d.manual_category,'auto')
            self.assertEqual(d.connection_mode,'web')

    def test_unknown_mac_preference_is_promoted_when_mac_is_learned(self):
        with self.app() as app:
            app.merge(Device('192.168.88.28',evidence=['TCP 响应']))
            app.set_device_profile('192.168.88.28','computer')
            app.merge(Device('192.168.88.28',mac='18:60:24:00:00:01',evidence=[]))
            app.merge(Device('192.168.88.29',mac='18:60:24:00:00:01',evidence=['TCP 响应']))
            self.assertEqual(app.devices['192.168.88.28'].manual_category,'computer')
            self.assertEqual(app.devices['192.168.88.29'].manual_category,'auto')

    def test_scan_retains_old_results_and_closed_ports_are_refreshed(self):
        with self.app() as app:
            app.merge(Device('192.168.88.28',ports=[80,3389],evidence=['TCP 响应']))
            app.render()
            with patch('lan_finder.Scanner'),patch('lan_finder.threading.Thread'):
                app.start()
            self.assertIn('192.168.88.28',app.devices)
            self.assertTrue(app.devices['192.168.88.28'].remembered)
            app.merge(Device('192.168.88.28',ports=[3389],evidence=['TCP 响应']))
            self.assertEqual(app.devices['192.168.88.28'].ports,[3389])
            self.assertFalse(app.devices['192.168.88.28'].remembered)

    def test_corrupt_file_is_not_overwritten(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(b'{broken')
        store=InventoryStore(self.path)
        self.assertEqual(store.load(),[])
        with self.assertRaises(InventoryError):
            store.save([])
        self.assertEqual(self.path.read_bytes(),b'{broken')

    def test_atomic_failure_keeps_previous_records(self):
        store=InventoryStore(self.path)
        store.save([Device('192.168.88.28')])
        before=self.path.read_bytes()
        with patch('lan_inventory.os.replace',side_effect=OSError('disk error')):
            with self.assertRaises(InventoryError):
                store.save([])
        self.assertEqual(self.path.read_bytes(),before)
        self.assertEqual(list(self.path.parent.glob('*.tmp')),[])

    def test_credentials_and_unknown_fields_are_not_saved(self):
        store=InventoryStore(self.path)
        store.save([{'address':'192.168.88.28','password':'do-not-save','credentials':'secret'}])
        saved=json.loads(self.path.read_text(encoding='utf-8'))
        self.assertNotIn('password',saved['devices'][0])
        self.assertNotIn('secret',self.path.read_text(encoding='utf-8'))

    def test_clear_records_keeps_manual_classification(self):
        with self.app() as app:
            app.merge(Device('192.168.88.28',mac='18:60:24:00:00:01',evidence=['TCP 响应']))
            app.set_device_profile('192.168.88.28','computer')
            app.clear()
        with self.app() as app:
            self.assertEqual(app.devices,{})
            app.merge(Device('192.168.88.28',mac='18:60:24:00:00:01',evidence=['TCP 响应']))
            self.assertEqual(app.devices['192.168.88.28'].connection_mode,'rdp')

    def test_legacy_self_addresses_are_removed_and_stay_removed_after_restart(self):
        store=InventoryStore(self.path)
        store.save([
            Device('192.168.2.83',name='demo-workstation',remembered=True,cached=True,
                   evidence=['上次结果（本次尚未验证在线）']),
            Device('192.168.0.204',name='demo-workstation',remembered=True,cached=True,
                   evidence=['上次结果（本次尚未验证在线）']),
            Device('192.168.0.102',name='demo-workstation',local=True,evidence=['本机网卡']),
            Device('192.168.0.112',ports=[80],evidence=['TCP 响应'])])
        interface=Interface('test','192.168.0.102','255.255.255.0','192.168.0.1')
        with patch('lan_finder.get_interfaces',return_value=[interface]), \
             patch('lan_saved_ui.socket.gethostname',return_value='demo-workstation'):
            for _ in range(2):
                with self.app() as app:
                    self.assertEqual(set(app.devices),{'192.168.0.102','192.168.0.112'})
                    self.assertTrue(app.devices['192.168.0.102'].local)
        saved=json.loads(self.path.read_text(encoding='utf-8'))
        self.assertEqual({d['address'] for d in saved['devices']},{'192.168.0.102','192.168.0.112'})

    def test_previous_local_flag_survives_load_until_address_is_checked(self):
        InventoryStore(self.path).save([Device('192.168.88.28',local=True,name='old-hostname')])
        interface=Interface('test','192.168.0.102','255.255.255.0','192.168.0.1')
        with patch('lan_finder.get_interfaces',return_value=[interface]):
            with self.app() as app:
                self.assertEqual(app.devices,{})

    def test_same_named_devices_with_identity_or_manual_profiles_are_kept(self):
        store=InventoryStore(self.path)
        devices=[Device('192.168.88.28',name='demo-workstation',ports=[3389]),
                 Device('192.168.88.29',name='demo-workstation',mac='18:60:24:00:00:01'),
                 Device('192.168.88.30',name='demo-workstation'),
                 Device('192.168.88.31',name='demo-workstation',evidence=['Ping 响应'])]
        store.set_profile('192.168.88.30','','computer','保留的电脑')
        store.save(devices)
        interface=Interface('test','192.168.0.102','255.255.255.0','192.168.0.1')
        with patch('lan_finder.get_interfaces',return_value=[interface]), \
             patch('lan_saved_ui.socket.gethostname',return_value='demo-workstation'):
            with self.app() as app:
                self.assertEqual(set(app.devices),{d.address for d in devices})
                self.assertEqual(app.devices['192.168.88.30'].alias,'保留的电脑')
                app.refresh_networks()
                self.assertEqual(set(app.devices),{d.address for d in devices})

    def test_unavailable_interfaces_do_not_erase_local_history(self):
        InventoryStore(self.path).save([Device('192.168.88.28',local=True)])
        with patch('lan_finder.get_interfaces',return_value=[]):
            with self.app() as app:
                self.assertIn('192.168.88.28',app.devices)

    def test_refresh_network_removes_previous_local_ip_in_same_session(self):
        first=Interface('test','192.168.88.28','255.255.255.0','192.168.88.1')
        second=Interface('test','192.168.0.102','255.255.255.0','192.168.0.1')
        with patch('lan_finder.get_interfaces',return_value=[first]):
            with self.app() as app:
                app.merge(Device(first.address,local=True,name='demo-workstation',evidence=['本机网卡']))
                app.render()
                with patch('lan_finder.Scanner'),patch('lan_finder.threading.Thread'):
                    app.start()
                self.assertTrue(app.devices[first.address].local)
                app.running=False
                with patch('lan_finder.get_interfaces',return_value=[second]):
                    app.refresh_networks()
                self.assertNotIn(first.address,app.devices)

    def test_delete_single_device_and_mac_vendor(self):
        self.assertEqual(mac_vendor('74:56:3C:00:00:02'), 'Gigabyte')
        self.assertEqual(mac_vendor('18-60-24-00-00-01'), 'HP')
        self.assertEqual(mac_vendor('invalid'), '')
        with self.app() as app:
            app.add_manual_device('192.168.88.50', 'computer', '待删电脑')
            app.add_manual_device('192.168.88.51', 'nas', '保留NAS')
            with patch('lan_saved_ui.messagebox.askyesno', return_value=True):
                self.assertTrue(app.delete_device('192.168.88.50'))
            self.assertNotIn('192.168.88.50', app.devices)
            self.assertIn('192.168.88.51', app.devices)

    def test_probe_and_proxy_arp_preserve_category_and_alias(self):
        with self.app() as app:
            app.merge(Device('192.168.0.112', mac='C0:B8:E6:00:10:01', ports=[80], evidence=['TCP 响应']))
            app.set_device_profile('192.168.0.112', 'router', '路由器')
            app.merge(Device('192.168.0.58', mac='C0:B8:E6:00:10:02', evidence=['Ping 响应']))
            app.set_device_profile('192.168.0.58', 'iot', '米家插座')
            # Probing 192.168.0.112 returns the repeater's proxy MAC C0:B8:E6:00:10:02 + latency
            app.enqueue('probe_device', Device('192.168.0.112', mac='C0:B8:E6:00:10:02', ports=[80], latency=3, evidence=['Ping 响应']))
            app.poll()
            d = app.devices['192.168.0.112']
            self.assertEqual(d.alias, '路由器')
            self.assertEqual(d.manual_category, 'router')
            self.assertEqual(d.latency, 3)
            # IoT filter works and connection mode is monitor-only
            app.set_filter('iot')
            self.assertEqual(app.tree.get_children(), ('192.168.0.58',))
            self.assertEqual(app.devices['192.168.0.58'].connection_mode, 'iot')
            self.assertEqual(mac_vendor('14:D8:81:00:00:03'), 'Cuco / 智能插座')
        with self.app() as app:
            self.assertEqual(app.devices['192.168.0.112'].alias, '路由器')
            self.assertEqual(app.devices['192.168.0.112'].manual_category, 'router')
            self.assertEqual(app.devices['192.168.0.58'].alias, '米家插座')
            self.assertEqual(app.devices['192.168.0.58'].manual_category, 'iot')

    def test_probe_all_devices_updates_status_and_preserves_profiles(self):
        iface = Interface('test', '192.168.0.204', '255.255.255.0', '192.168.0.1')
        with patch('lan_finder.get_interfaces', return_value=[iface]):
            with self.app() as app:
                app.add_manual_device('192.168.0.148', 'nas', '飞牛NAS')
                app.add_manual_device('192.168.0.58', 'iot', '智能插座')

                def fake_inspect(self_scanner, addr):
                    if addr == '192.168.0.148':
                        return Device(addr, mac='C0:B8:E6:00:10:02', ports=[5666], latency=2, evidence=['Ping 响应', 'TCP 响应'])
                    return Device(addr, mac='C0:B8:E6:00:10:02', latency=48, evidence=['Ping 响应'])

                with patch('lan_engine.Scanner.inspect', fake_inspect), patch('lan_finder.arp_table', return_value={}):
                    app.probe_all_devices()
                    app.worker.join(timeout=5)
                    app.poll()
                self.assertFalse(app.running)
                self.assertEqual(app.devices['192.168.0.148'].alias, '飞牛NAS')
                self.assertEqual(app.devices['192.168.0.148'].manual_category, 'nas')
                self.assertEqual(app.devices['192.168.0.148'].latency, 2)
                self.assertEqual(app.devices['192.168.0.58'].alias, '智能插座')
                self.assertEqual(app.devices['192.168.0.58'].manual_category, 'iot')
                self.assertEqual(app.devices['192.168.0.58'].latency, 48)


if __name__=='__main__':
    unittest.main()
