"""Protocol, scan-state and desktop integration checks; no real LAN scan."""
import ctypes
import ipaddress
import struct
import threading
import unittest
from unittest.mock import patch

import lan_engine as e


class EngineTests(unittest.TestCase):
    def test_ranges_and_boundaries(self):
        result = e.networks_from_text('192.168.0.12/24，192.168.1.4;10.0.0.0/30')
        self.assertEqual(str(result[0]), '192.168.0.0/24')
        self.assertEqual(str(result[1]), '192.168.1.4/32')
        for bad in ('8.8.8.8', '127.0.0.1', '169.254.1.1', '192.168.0.0/16', '::1', ''):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                e.networks_from_text(bad)

    def test_device_clues_are_not_claimed_as_identity(self):
        self.assertEqual(e.Device('192.168.0.2', ports=[5666]).kind, '疑似飞牛 NAS')
        self.assertIn('页面', e.Device('192.168.0.2', title='fnOS').kind)
        self.assertEqual(e.Device('192.168.0.2', ports=[5667]).url, 'https://192.168.0.2:5667')
        self.assertIn('未确认', e.Device('192.168.0.2', cached=True).kind)

    def test_dns_compression_and_malformed_packets(self):
        name = b'\x04fnos\x05local\0'
        data = struct.pack('!6H', 0, 0x8400, 0, 2, 0, 0)
        data += name + struct.pack('!HHIH', 1, 1, 120, 4) + b'\xc0\xa8\x00\x58'
        data += b'\xc0\x0c' + struct.pack('!HHIH', 1, 1, 120, 4) + b'\xc0\xa8\x00\x59'
        records = e.mdns_records(data)
        self.assertEqual(records, [('A', 'fnos.local', '192.168.0.88'), ('A', 'fnos.local', '192.168.0.89')])
        for bad in (b'', b'\0' * 12 + b'\xc0', data[:-2], b'\0' * 6 + b'\x00\x01' + b'\0' * 4 + b'\xc0\x0c'):
            e.mdns_records(bad)
        with self.assertRaises(ValueError):
            e.dns_name(b'\xc0\x00', 0)

    def scanner(self, emit=None):
        with patch.object(e, 'saved_rdp_targets', return_value=set()):
            return e.Scanner(e.Interface('test', '192.168.0.1', '255.255.255.0', '192.168.0.254'),
                             e.networks_from_text('192.168.0.0/30'), emit or (lambda *_: None))

    def test_ping_blocked_nas_still_found(self):
        scanner = self.scanner()
        with patch.object(e, 'ping', return_value=(None, 11010)), \
             patch.object(e, 'tcp_probe', side_effect=lambda a, p, *args: 0 if p == 5666 else 10060), \
             patch.object(e, 'web_title', return_value='fnOS'):
            d = scanner.inspect('192.168.0.2')
        self.assertEqual(d.ports, [5666])
        self.assertIn('飞牛', d.kind)

    def test_permission_denial_is_not_online(self):
        scanner = self.scanner()
        with patch.object(e, 'ping', return_value=(None, 5)), patch.object(e, 'tcp_probe', return_value=10013), \
             patch.object(e, 'resolve_mac') as arp:
            self.assertIsNone(scanner.inspect('192.168.0.2'))
            arp.assert_not_called()
        self.assertEqual(scanner.denied, len(e.PORTS) + 1)

    def test_silent_local_host_arp_is_a_clue_not_proof_of_a_computer(self):
        scanner=self.scanner()
        with patch.object(e,'ping',return_value=(None,11010)), \
             patch.object(e,'tcp_probe',return_value=10060), \
             patch.object(e,'resolve_mac',return_value=('18:60:24:00:00:01',0)):
            d=scanner.inspect('192.168.0.2')
        self.assertIsNotNone(d)
        self.assertEqual(d.mac,'18:60:24:00:00:01')
        self.assertTrue(d.cached)
        self.assertFalse(d.computer_hint)
        self.assertIn('服务未确认',d.availability)

    def test_arp_fallback_does_not_resolve_routed_subnets(self):
        scanner=self.scanner()
        with patch.object(e,'ping',return_value=(None,11010)), \
             patch.object(e,'tcp_probe',return_value=10060), \
             patch.object(e,'resolve_mac') as arp:
            self.assertIsNone(scanner.inspect('192.168.2.83'))
            arp.assert_not_called()

    def test_arp_mac_survives_scan_without_being_marked_online(self):
        events=[]
        scanner=self.scanner(lambda k,v: events.append((k,v)))
        clue=e.Device('192.168.0.2',mac='18:60:24:00:00:01',cached=True,
                      evidence=['ARP 地址解析（可能缓存或中继代理，未确认主机在线）'])
        with patch.object(e,'arp_table',return_value={}),patch.object(e,'multicast_discover'), \
             patch.object(scanner,'inspect',side_effect=lambda a:clue if a==clue.address else None):
            scanner.run()
        devices=[v for k,v in events if k=='device']
        self.assertEqual(len(devices),1)
        self.assertEqual(devices[0].mac,clue.mac)
        self.assertTrue(devices[0].cached)

    def test_tcp_rejection_proves_host_response(self):
        scanner = self.scanner()
        with patch.object(e, 'ping', return_value=(None, 11010)), patch.object(e, 'tcp_probe', return_value=10061):
            d = scanner.inspect('192.168.0.2')
        self.assertEqual(d.ports, [])
        self.assertIn('TCP 响应', d.evidence)

    def test_scan_cancel_and_final_state(self):
        events = []
        scanner = self.scanner(lambda k, v: events.append((k, v)))
        scanner.stop.set()
        with patch.object(e, 'arp_table', return_value={}), patch.object(e, 'multicast_discover'):
            scanner.run()
        self.assertEqual(events[-1][0], 'done')
        self.assertTrue(events[-1][1]['stopped'])

    def test_cache_kept_distinct_from_online(self):
        events = []
        scanner = self.scanner(lambda k, v: events.append((k, v)))
        with patch.object(e, 'arp_table', return_value={'192.168.0.2': 'AA:BB:CC:DD:EE:FF'}), \
             patch.object(e, 'multicast_discover'), \
             patch.object(scanner, 'inspect', return_value=None):
            scanner.run()
        devices = [d for k, d in events if k == 'device']
        self.assertEqual(len(devices), 1)
        self.assertTrue(devices[0].cached)

    def test_winapi_adapter_structure(self):
        # IP_ADDR_STRING is 48 bytes on Win64; IpAddress immediately follows pointer.
        self.assertEqual(e.IPList.IpAddress.offset, ctypes.sizeof(ctypes.c_void_p))
        interfaces = e.get_interfaces()
        for interface in interfaces:
            self.assertTrue(e.private(interface.address))
            self.assertIn(ipaddress.ip_address(interface.address), interface.network)

    def test_gui_merge_and_worker_events(self):
        from lan_finder import App
        app = App(persist=False)
        app.withdraw()
        try:
            app.merge(e.Device('192.168.0.88', evidence=['邻居缓存'], cached=True))
            app.enqueue('device', e.Device('192.168.0.88', ports=[5666], evidence=['TCP 响应']))
            app.enqueue('done', {'stopped': False, 'seconds': 1, 'scanned': 2, 'total': 2, 'denied': 0})
            app.poll()
            self.assertFalse(app.devices['192.168.0.88'].cached)
            self.assertEqual(len(app.tree.get_children()), 1)
            app.nas_only.set(True)
            app.render()
            self.assertEqual(len(app.tree.get_children()), 1)
            app.clear()
            self.assertEqual(len(app.tree.get_children()), 0)
            app.update()
        finally:
            app.destroy()

    def test_controls_visible_at_minimum_size(self):
        from lan_finder import App
        app = App(persist=False)
        try:
            app.geometry('1000x800')
            app.update()
            app.running=True
            app.set_busy(True)
            app.update()
            self.assertTrue(app.progress.winfo_ismapped() and app.stop_btn.winfo_ismapped())
            self.assertGreater(app.tree.winfo_height(), 50)
        finally:
            app.destroy()


if __name__ == '__main__':
    unittest.main()
