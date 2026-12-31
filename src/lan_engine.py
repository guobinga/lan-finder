"""Windows LAN discovery. Standard library only; no credentials or router changes."""
from __future__ import annotations

import concurrent.futures as cf
import ctypes as C
from ctypes import wintypes as W
from dataclasses import dataclass, field
import html
import ipaddress as ip
import re
import socket
import ssl
import struct
import threading
import time
from lan_connections import saved_rdp_targets
from lan_inventory import CATEGORIES

PRIVATE = tuple(ip.ip_network(x) for x in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))
PORTS = (5666, 5667, 3389, 135, 139, 445, 5357, 5985, 8000, 8001, 80, 443, 22, 5000, 5001, 8080, 8096, 32400)
WEB_PORTS = {5666, 5667, 8000, 8001, 80, 443, 5000, 5001, 8080, 8096, 32400}
TLS_PORTS = {443, 5667, 5001, 8001}


def private(address):
    try:
        a = ip.ip_address(address)
        return a.version == 4 and any(a in n for n in PRIVATE)
    except ValueError:
        return False


def networks_from_text(text):
    nets = []
    for part in re.split(r'[,;，；\s]+', text.strip()):
        if not part:
            continue
        net = ip.ip_network(part, strict=False)
        if net.version != 4 or not any(net.subnet_of(n) for n in PRIVATE):
            raise ValueError('请输入内网 IPv4，例如 192.168.1.0/24 或 192.168.1.20')
        if net.prefixlen < 20:
            raise ValueError('单个网段最多 /20（4094 个地址），请缩小范围。')
        if net not in nets:
            nets.append(net)
    if not nets:
        raise ValueError('请先输入一个网段。')
    if sum(n.num_addresses for n in nets) > 8192:
        raise ValueError('一次最多 8192 个地址，请分批查找。')
    return nets


def ipstr(number):
    return socket.inet_ntoa(struct.pack('<I', number))


@dataclass
class Interface:
    name: str
    address: str
    mask: str
    gateway: str
    index: int = 0

    @property
    def network(self):
        return ip.ip_network(f'{self.address}/{self.mask}', strict=False)

    @property
    def quick_network(self):
        return ip.ip_network(f'{self.address}/{max(24, self.network.prefixlen)}', strict=False)


class IPAddress(C.Structure):
    _fields_ = [('String', C.c_char * 16)]


class IPList(C.Structure):
    pass


IPList._fields_ = [('Next', C.POINTER(IPList)), ('IpAddress', IPAddress),
                  ('IpMask', IPAddress), ('Context', W.DWORD)]


class Adapter(C.Structure):
    pass


Adapter._fields_ = [
    ('Next', C.POINTER(Adapter)), ('ComboIndex', W.DWORD),
    ('AdapterName', C.c_char * 260), ('Description', C.c_char * 132),
    ('AddressLength', W.UINT), ('Address', C.c_ubyte * 8), ('Index', W.DWORD),
    ('Type', W.UINT), ('DhcpEnabled', W.UINT), ('CurrentIpAddress', C.POINTER(IPList)),
    ('IpAddressList', IPList), ('GatewayList', IPList), ('DhcpServer', IPList),
    ('HaveWins', W.BOOL), ('PrimaryWinsServer', IPList), ('SecondaryWinsServer', IPList),
    ('LeaseObtained', C.c_int64), ('LeaseExpires', C.c_int64),
]


def get_interfaces():
    dll = C.WinDLL('iphlpapi', use_last_error=True)
    size = W.ULONG()
    code = dll.GetAdaptersInfo(None, C.byref(size))
    if code not in (0, 111) or not size.value:
        raise OSError(code, '无法读取网卡信息')
    buf = C.create_string_buffer(size.value)
    code = dll.GetAdaptersInfo(buf, C.byref(size))
    if code:
        raise OSError(code, '无法读取网卡信息')
    result = []
    node = C.cast(buf, C.POINTER(Adapter))
    while node:
        a = node.contents
        desc = a.Description.decode('mbcs', errors='replace')
        gateway = a.GatewayList.IpAddress.String.decode('ascii')
        entry = C.pointer(a.IpAddressList)
        while entry:
            e = entry.contents
            address, mask = e.IpAddress.String.decode('ascii'), e.IpMask.String.decode('ascii')
            if private(address):
                result.append(Interface(desc, address, mask, gateway, a.Index))
            entry = e.Next
        node = a.Next
    result.sort(key=lambda a: (a.gateway in ('0.0.0.0', ''), 'virtual' in a.name.lower(), a.index))
    return result


class ArpRow(C.Structure):
    _fields_ = [('index', W.DWORD), ('length', W.DWORD), ('mac', C.c_ubyte * 8),
                ('address', W.DWORD), ('kind', W.DWORD)]


def arp_table():
    dll = C.WinDLL('iphlpapi')
    size = W.ULONG()
    code = dll.GetIpNetTable(None, C.byref(size), False)
    if code not in (0, 122) or not size.value:
        return {}
    buf = C.create_string_buffer(size.value)
    if dll.GetIpNetTable(buf, C.byref(size), False):
        return {}
    count = W.DWORD.from_buffer(buf).value
    result = {}
    for i in range(count):
        r = ArpRow.from_buffer(buf, 4 + C.sizeof(ArpRow) * i)
        if r.kind not in (3, 4) or r.length != 6:
            continue
        mac = ':'.join(f'{v:02X}' for v in r.mac[:6])
        if mac not in ('00:00:00:00:00:00', 'FF:FF:FF:FF:FF:FF') and not (r.mac[0] & 1):
            result[ipstr(r.address)] = mac
    return result


def ping(address, timeout=350, source=None):
    dll = C.WinDLL('iphlpapi', use_last_error=True)
    dll.IcmpCreateFile.restype = W.HANDLE
    dll.IcmpCloseHandle.argtypes = [W.HANDLE]
    dll.IcmpSendEcho2Ex.argtypes = [W.HANDLE, W.HANDLE, C.c_void_p, C.c_void_p,
                                  W.ULONG, W.ULONG, C.c_void_p, W.WORD, C.c_void_p,
                                  C.c_void_p, W.DWORD, W.DWORD]
    handle = dll.IcmpCreateFile()
    if handle == C.c_void_p(-1).value:
        return None, C.get_last_error()
    try:
        reply = C.create_string_buffer(256)
        data = C.create_string_buffer(b'LAN-Finder')
        dest = struct.unpack('<I', socket.inet_aton(address))[0]
        src = struct.unpack('<I', socket.inet_aton(source))[0] if source else 0
        n = dll.IcmpSendEcho2Ex(handle, None, None, None, src, dest,
                               data, 10, None, reply, len(reply), timeout)
        if n:
            _, status, rtt = struct.unpack_from('<III', reply.raw)
            if status == 0:
                return rtt, 0
            return None, status
        return None, C.get_last_error()
    finally:
        dll.IcmpCloseHandle(handle)


def resolve_mac(address,source):
    """Resolve a directly attached IPv4 neighbor, without raw sockets or drivers.

    SendARP can return cached or proxy replies, so this is an address clue,
    never proof of an individual computer or an open service.
    """
    dll=C.WinDLL('iphlpapi',use_last_error=True)
    dll.SendARP.argtypes=[W.ULONG,W.ULONG,C.c_void_p,C.POINTER(W.ULONG)]
    dll.SendARP.restype=W.ULONG
    buffer=(W.ULONG*2)()
    length=W.ULONG(C.sizeof(buffer))
    destination=struct.unpack('<I',socket.inet_aton(address))[0]
    origin=struct.unpack('<I',socket.inet_aton(source))[0]
    code=dll.SendARP(destination,origin,C.byref(buffer),C.byref(length))
    if code or length.value!=6:
        return '',code
    raw=C.string_at(C.byref(buffer),6)
    if raw in (b'\0'*6,b'\xff'*6) or raw[0]&1:
        return '',0
    return ':'.join(f'{v:02X}' for v in raw),0


@dataclass
class Device:
    address: str
    mac: str = ''
    name: str = ''
    title: str = ''
    ports: list = field(default_factory=list)
    evidence: list = field(default_factory=list)
    latency: int | None = None
    local: bool = False
    gateway: bool = False
    cached: bool = False
    saved_rdp: bool = False
    manual_category: str = 'auto'
    alias: str = ''
    remembered: bool = False
    last_seen: str = ''
    web_port: int | None = None
    web_scheme: str = 'http'

    @property
    def nas_hint(self):
        if self.manual_category!='auto':
            return self.manual_category=='nas'
        text = f'{self.name} {self.title}'.lower()
        return any(x in text for x in ('fnos', 'fnnas', '飞牛', 'fygo', 'synology', 'diskstation', 'qnap')) or any(
            port in self.ports for port in (5666, 5667, 5000, 5001))

    @property
    def computer_hint(self):
        if self.manual_category!='auto':
            return not self.local and self.manual_category=='computer'
        return not self.local and not self.nas_hint and not self.gateway and (3389 in self.ports or self.saved_rdp)

    @property
    def router_hint(self):
        return self.manual_category=='router' if self.manual_category!='auto' else self.gateway

    @property
    def iot_hint(self):
        if self.manual_category!='auto':
            return self.manual_category=='iot'
        text = f'{self.name} {self.title}'.lower()
        return any(x in text for x in (
            'cuco', 'plug', 'mijia', 'miio', 'tuya', 'yeelight', 'aqara',
            'sonoff', 'espressif', 'esp_', 'smartplug', '插座', '智能灯', '扫地机',
        ))

    @property
    def availability(self):
        if self.local:
            return '本机'
        if self.remembered:
            return '上次结果 · 待验证'
        if self.cached and any('ARP 地址解析' in e for e in self.evidence):
            return '地址已解析 · 服务未确认'
        return '邻居记录 · 待验证' if self.cached else '已响应'

    @property
    def connection_mode(self):
        if self.local:
            return 'local'
        if self.nas_hint or self.router_hint:
            return 'web'
        if self.computer_hint:
            return 'rdp'
        if self.url:
            return 'web'
        if self.iot_hint:
            return 'iot'
        return 'choose'

    @property
    def connection_label(self):
        return {'web': '网页管理  ↗', 'rdp': '远程桌面  ↗',
                'choose': '选择连接  ↗', 'iot': '仅状态监测', 'local': '当前电脑'}[self.connection_mode]

    @property
    def kind(self):
        text = f'{self.name} {self.title}'.lower()
        if self.local:
            return '本机'
        if self.manual_category in CATEGORIES and self.manual_category!='auto':
            return CATEGORIES[self.manual_category]+'（手动）'
        if any(x in text for x in ('fnos', 'fnnas', '飞牛', 'fygo')):
            return '飞牛 NAS（页面 / 广播识别）'
        if 5666 in self.ports or 5667 in self.ports:
            return '疑似飞牛 NAS'
        if self.gateway:
            return '当前网关 / 路由器'
        if 'synology' in text or 'diskstation' in text:
            return '群晖 NAS'
        if 'qnap' in text:
            return '威联通 NAS'
        if self.computer_hint:
            return '电脑 · 远程桌面'
        if 5000 in self.ports or 5001 in self.ports:
            return '疑似 NAS / 网页服务'
        if 445 in self.ports:
            return '文件共享设备 / 电脑 / NAS'
        if self.iot_hint:
            return '智能家居 / IoT 设备'
        if self.cached:
            return '邻居记录（未确认在线）'
        return '网络设备'

    @property
    def url(self):
        if self.web_port:
            return f'{self.web_scheme}://{self.address}:{self.web_port}' 
        for port in (5666, 5667, 8000, 8001, 5000, 5001, 80, 443, 8080, 8096, 32400):
            if port in self.ports:
                return f'{"https" if port in TLS_PORTS else "http"}://{self.address}:{port}'
        return ''


def tcp_probe(address, port, timeout=.32, source=None):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        if source:
            s.bind((source, 0))
        result = s.connect_ex((address, port))
    return result


def web_title(address, port, source=None):
    """Read at most 24 KiB; never follow a redirect, use proxies or authenticate."""
    try:
        with socket.create_connection((address, port), timeout=.8,
                                      source_address=(source, 0) if source else None) as raw:
            raw.settimeout(.8)
            sock = raw
            if port in TLS_PORTS:
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                sock = ctx.wrap_socket(raw, server_hostname=address)
            try:
                sock.sendall(f'GET / HTTP/1.0\r\nHost: {address}:{port}\r\nConnection: close\r\n\r\n'.encode())
                content = bytearray()
                deadline = time.monotonic() + 1.5
                while len(content) < 24576 and time.monotonic() < deadline:
                    data = sock.recv(min(4096, 24576 - len(content)))
                    if not data:
                        break
                    content.extend(data)
                    if b'</title>' in content.lower():
                        break
                text = content.decode('utf-8', errors='replace')
                match = re.search(r'<title[^>]*>(.*?)</title>', text, re.I | re.S)
                if match:
                    return html.unescape(re.sub(r'\s+', ' ', match.group(1))).strip()[:160]
                if re.search(r'fnos|fnnas|飞牛', text, re.I):
                    return 'fnOS / 飞牛服务'
            finally:
                if sock is not raw:
                    sock.close()
    except (OSError, ValueError):
        pass
    return ''


def dns_name(data, offset, seen=None):
    seen = set() if seen is None else seen
    labels = []
    end = None
    while True:
        if offset >= len(data) or offset in seen:
            raise ValueError('Invalid DNS name')
        seen.add(offset)
        size = data[offset]
        if size & 0xC0 == 0xC0:
            if offset + 1 >= len(data):
                raise ValueError('Invalid DNS pointer')
            target = ((size & 0x3F) << 8) | data[offset + 1]
            end = offset + 2 if end is None else end
            tail, _ = dns_name(data, target, seen)
            labels.append(tail)
            break
        if size & 0xC0 or size > 63:
            raise ValueError('Invalid DNS label')
        offset += 1
        if not size:
            end = offset if end is None else end
            break
        if offset + size > len(data):
            raise ValueError('Truncated DNS label')
        labels.append(data[offset:offset + size].decode('utf-8', errors='replace'))
        offset += size
    return '.'.join(labels), end


def mdns_records(data):
    if len(data) < 12:
        return []
    _, _, questions, answers, authority, extra = struct.unpack_from('!6H', data)
    pos = 12
    result = []
    try:
        for _ in range(questions):
            _, pos = dns_name(data, pos)
            pos += 4
        for _ in range(answers + authority + extra):
            name, pos = dns_name(data, pos)
            typ, _, _, length = struct.unpack_from('!HHIH', data, pos)
            pos += 10
            end = pos + length
            if end > len(data):
                break
            if typ == 1 and length == 4:
                result.append(('A', name, socket.inet_ntoa(data[pos:end])))
            elif typ == 12:
                target, _ = dns_name(data, pos)
                result.append(('PTR', name, target))
            elif typ == 33 and length >= 7:
                port = struct.unpack_from('!H', data, pos + 4)[0]
                target, _ = dns_name(data, pos + 6)
                result.append(('SRV', name, (target, port)))
            pos = end
    except (ValueError, struct.error, RecursionError):
        pass
    return result


def mdns_query(name, kind=12):
    encoded = b''.join(bytes([len(x.encode())]) + x.encode() for x in name.split('.')) + b'\0'
    return struct.pack('!6H', 0, 0, 1, 0, 0, 0) + encoded + struct.pack('!HH', kind, 0x8001)


def multicast_discover(interface, stop, emit):
    # Unicast-response mDNS queries and SSDP, bound to the selected real interface.
    services = ['_http._tcp.local', '_https._tcp.local', '_smb._tcp.local',
                '_workstation._tcp.local', '_device-info._tcp.local']
    found = {}
    sockets = []
    try:
        for mode in ('mdns', 'ssdp'):
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sockets.append((s, mode))
            s.bind((interface.address, 0))
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(interface.address))
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
            s.settimeout(.12)
            if mode == 'mdns':
                for service in services:
                    s.sendto(mdns_query(service), ('224.0.0.251', 5353))
            else:
                query = ('M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n'
                         'MAN: "ssdp:discover"\r\nMX: 2\r\nST: ssdp:all\r\n\r\n')
                s.sendto(query.encode(), ('239.255.255.250', 1900))
        deadline = time.monotonic() + 3.2
        asked = set()
        while not stop.is_set() and time.monotonic() < deadline:
            for s, mode in sockets:
                try:
                    data, peer = s.recvfrom(65535)
                except socket.timeout:
                    continue
                if not private(peer[0]) or ip.ip_address(peer[0]) not in interface.network:
                    continue
                dev = found.setdefault(peer[0], Device(peer[0]))
                dev.evidence = [mode.upper() + ' 响应']
                if mode == 'ssdp':
                    match = re.search(rb'(?im)^server:\s*(.+)', data)
                    if match:
                        dev.name = match.group(1).decode('utf-8', errors='replace').strip()[:160]
                else:
                    for typ, name, value in mdns_records(data):
                        if typ == 'A' and private(value) and ip.ip_address(value) in interface.network:
                            d = found.setdefault(value, Device(value))
                            d.name = name
                            d.evidence = ['mDNS 地址记录']
                            emit('device', d)
                        elif typ in ('PTR', 'SRV'):
                            query_name = value if typ == 'PTR' else value[0]
                            kind = 33 if typ == 'PTR' else 1
                            key = (query_name, kind)
                            if key not in asked and len(asked) < 64:
                                asked.add(key)
                                s.sendto(mdns_query(query_name, kind), ('224.0.0.251', 5353))
                emit('device', dev)
    except OSError as e:
        emit('note', f'广播发现不可用：{e}')
    finally:
        for s, _ in sockets:
            s.close()


class Scanner:
    def __init__(self, interface, networks, emit, stop=None, thorough=False):
        self.interface = interface
        self.networks = networks
        self.emit = emit
        self.stop = stop if stop is not None else threading.Event()
        self.thorough = thorough
        self.denied = 0
        self.lock = threading.Lock()
        self.rdp_targets = saved_rdp_targets()

    def inspect(self, address):
        if self.stop.is_set():
            return None
        d = Device(address, local=address == self.interface.address,
                   gateway=address == self.interface.gateway,
                   saved_rdp=address.lower() in self.rdp_targets)
        if d.local:
            d.name, d.evidence = socket.gethostname(), ['本机网卡']
            return d
        rtt, error = ping(address, 650 if self.thorough else 350, self.interface.address)
        denied=error in (5,10013)
        if rtt is not None:
            d.latency = rtt
            d.evidence.append('Ping 响应')
        if error in (5, 10013):
            with self.lock:
                self.denied += 1
        # Probe even silent hosts: NAS firewalls may disable ping.
        # All hosts receive the full small, fixed service list in both modes.
        for port in PORTS:
            if self.stop.is_set():
                return d if d.evidence else None
            try:
                code = tcp_probe(address, port, .65 if self.thorough else .28, self.interface.address)
            except OSError as exc:
                code = exc.winerror or exc.errno
            if code == 0:
                d.ports.append(port)
            if code in (0, 10061, 111):
                if 'TCP 响应' not in d.evidence:
                    d.evidence.append('TCP 响应')
            if code in (5, 13, 10013):
                denied=True
                with self.lock:
                    self.denied += 1
        if not d.evidence:
            if denied or self.stop.is_set() or ip.ip_address(address) not in self.interface.network:
                return None
            mac,code=resolve_mac(address,self.interface.address)
            if code in (5,10013):
                with self.lock:
                    self.denied+=1
            if not mac:
                return None
            d.mac=mac
            d.cached=True
            d.evidence=['ARP 地址解析（可能缓存或中继代理，未确认主机在线）']
            return d
        for port in (5666, 5667, 8000, 8001, 80, 443, 5000, 5001, 8080):
            if self.stop.is_set():
                break
            if port in d.ports:
                title = web_title(address, port, self.interface.address)
                if title:
                    d.title = title
                    break
        return d

    def run(self):
        started = time.monotonic()
        targets = list(dict.fromkeys(str(a) for n in self.networks for a in n.hosts()))
        scanned = 0
        discovered = set()
        initial_arp = arp_table()
        self.emit('progress', (0, len(targets)))
        broadcast = threading.Thread(target=multicast_discover,
                                     args=(self.interface, self.stop, self.emit), daemon=True)
        broadcast.start()
        pool = cf.ThreadPoolExecutor(max_workers=64)
        futures = {}
        iterator = iter(targets)
        try:
            # Bounded queue keeps Stop responsive even for large ranges.
            for _ in range(min(128, len(targets))):
                a = next(iterator)
                futures[pool.submit(self.inspect, a)] = a
            while futures and not self.stop.is_set():
                done, _ = cf.wait(futures, timeout=.1, return_when=cf.FIRST_COMPLETED)
                for future in done:
                    futures.pop(future)
                    scanned += 1
                    try:
                        d = future.result()
                        if d:
                            d.mac = d.mac or initial_arp.get(d.address, '')
                            if not d.cached:
                                discovered.add(d.address)
                            self.emit('device', d)
                    except Exception as e:
                        self.emit('note', f'探测失败：{e}')
                    if not self.stop.is_set():
                        a = next(iterator, None)
                        if a:
                            futures[pool.submit(self.inspect, a)] = a
                self.emit('progress', (scanned, len(targets)))
        finally:
            for future in futures:
                future.cancel()
            pool.shutdown(wait=True, cancel_futures=True)
            broadcast.join(timeout=4)
        # ARP is a clue, never proof that an old cache entry is currently online.
        if not self.stop.is_set():
            for address, mac in arp_table().items():
                if any(ip.ip_address(address) in n for n in self.networks):
                    self.emit('device', Device(address, mac=mac,
                              evidence=[] if address in discovered else ['邻居缓存'],
                              cached=address not in discovered))
        self.emit('done', {'stopped': self.stop.is_set(), 'seconds': round(time.monotonic() - started, 1),
                           'scanned': scanned, 'total': len(targets), 'denied': self.denied})
