"""Device snapshots and user categories stored beside the EXE; never passwords."""
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
import ipaddress
import json
import os
from pathlib import Path
import re
import sys
import tempfile

CATEGORIES={'auto':'自动识别','nas':'NAS / 存储','computer':'电脑 / 远程桌面',
            'router':'路由器 / 网关','iot':'智能家居 / IoT','mobile':'手机 / 平板','other':'其他设备'}
FIELDS=('address','mac','name','title','ports','evidence','latency','local','gateway',
        'saved_rdp','cached','remembered','last_seen','web_port','web_scheme')


class InventoryError(Exception):
    pass


def default_path():
    root=Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent
    return root/'data'/'devices.json'


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def display_time(value):
    try:
        return datetime.fromisoformat(value).astimezone().strftime('%Y-%m-%d %H:%M:%S')
    except (ValueError,TypeError):
        return value or '暂无'


def mac_key(value):
    compact=re.sub('[:-]','',str(value or '')).upper()
    if not re.fullmatch('[0-9A-F]{12}',compact) or compact in ('0'*12,'F'*12) or int(compact[:2],16)&1:
        return ''
    return ':'.join(compact[i:i+2] for i in range(0,12,2))


_OUI_VENDORS={
    '00:11:32':'Synology','00:1B:21':'Intel','00:50:56':'VMware','00:0C:29':'VMware',
    '08:00:27':'VirtualBox','00:15:5D':'Hyper-V','B8:27:EB':'Raspberry Pi','DC:A6:32':'Raspberry Pi',
    'E4:5F:01':'Raspberry Pi','28:CD:C1':'Raspberry Pi','00:08:9B':'QNAP','24:5E:BE':'QNAP',
    '18:60:24':'HP','3C:D9:2B':'HP','74:56:3C':'Gigabyte','D8:5E:D3':'Gigabyte',
    '18:C0:4D':'Gigabyte','04:D4:C4':'ASUS','AC:9E:17':'ASUS','38:D5:47':'ASUS',
    '00:E0:4C':'Realtek','52:54:00':'QEMU/KVM','F4:B5:20':'TP-Link','50:C7:BF':'TP-Link',
    '14:CC:20':'TP-Link','D8:0D:17':'TP-Link','B0:95:75':'TP-Link','5C:7D:AE':'ZTE',
    'C0:B8:E6':'TP-Link / Router','00:1E:10':'Huawei','28:31:52':'Huawei','48:46:FB':'Huawei',
    '64:09:80':'Xiaomi','28:6C:07':'Xiaomi','78:11:DC':'Xiaomi','F0:B4:29':'Xiaomi',
    'D4:61:9D':'Apple','F0:18:98':'Apple','3C:22:FB':'Apple','A4:83:E7':'Apple',
    '00:1A:79':'Dell','F8:BC:12':'Dell','54:E1:AD':'Lenovo','98:FA:9B':'Lenovo',
    '14:D8:81':'Cuco / 智能插座','60:01:94':'Espressif / IoT','5C:CF:7F':'Espressif / IoT',
    '24:0A:C4':'Espressif / IoT','30:AE:A4':'Espressif / IoT','7C:9E:BD':'Espressif / IoT',
    'A4:C1:38':'Tuya / 智能家居','D8:F1:5B':'Tuya / 智能家居','50:8A:06':'Tuya / 智能家居',
    '44:D9:E7':'Ubiquiti','74:83:C2':'Ubiquiti','D4:CA:6D':'MikroTik',
    '4C:5E:0C':'MikroTik','C4:AD:34':'MikroTik','28:C6:8E':'Netgear','A0:40:A0':'Netgear',
    'BC:AD:28':'Hikvision','44:19:B6':'Hikvision','A0:BD:1D':'Dahua',
}


def mac_vendor(value):
    key=mac_key(value)
    if not key:
        return ''
    return _OUI_VENDORS.get(key[:8],'')


def address(value):
    a=ipaddress.IPv4Address(value)
    if not any(a in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
        raise ValueError('仅保存内网 IPv4 设备。')
    return str(a)


def clean_text(value,limit=160):
    return ''.join(c for c in str(value or '') if c.isprintable()).strip()[:limit]


def obsolete_local_record(raw,local_addresses,hostname):
    """Recognize former self addresses, including snapshots from version 1.4.0."""
    if not local_addresses or raw.address in local_addresses:
        return False
    if raw.local:
        return True
    # Legacy scans erased the local flag. Only migrate otherwise empty self
    # snapshots; a matching hostname alone must never remove another device.
    if (raw.manual_category!='auto' or raw.alias or raw.saved_rdp or raw.mac or
        raw.ports or raw.title or raw.gateway):
        return False
    evidence=raw.evidence
    return (bool(hostname) and raw.name.casefold()==hostname.casefold() and
            bool(evidence) and all(v=='本机网卡' or v.startswith('上次结果（') for v in evidence))


class InventoryStore:
    def __init__(self,path=None):
        self.path=Path(path) if path is not None else default_path()
        self.profiles={}
        self.records={}
        self.error=''
        self.shared_macs=set()

    def observe_macs(self,devices):
        owners={}
        for raw in devices:
            item=asdict(raw) if is_dataclass(raw) else raw
            mac=mac_key(item.get('mac'))
            if mac:
                owners.setdefault(mac,set()).add(item['address'])
        self.shared_macs.update(mac for mac,addresses in owners.items() if len(addresses)>1)

    def profile(self,ip,mac=''):
        mac=mac_key(mac)
        result=self.profiles.get('ip:'+ip)
        if not result and mac:
            candidate=self.profiles.get('mac:'+mac)
            if candidate and (mac not in self.shared_macs or candidate['address']==ip):
                result=candidate
        if not result and (not mac or mac in self.shared_macs):
            # Behind a proxy-ARP repeater, keep the last profile saved for this IP's real MAC.
            matches=[p for p in self.profiles.values() if p.get('address')==ip]
            if len(matches)==1:
                result=matches[0]
            elif matches:
                labeled=[p for p in matches if p.get('alias') or p.get('category')!='auto']
                if len(labeled)==1:
                    result=labeled[0]
        return dict(result or {'category':'auto','alias':''})

    def set_profile(self,ip,mac,category,alias=''):
        if category not in CATEGORIES:
            raise ValueError('请选择有效分类。')
        ip=address(ip)
        mac=mac_key(mac)
        if mac in self.shared_macs:
            mac=''
        key='mac:'+mac if mac else 'ip:'+ip
        self.profiles[key]={'category':category,'alias':clean_text(alias,80),'address':ip,'mac':mac}
        if mac:
            self.profiles.pop('ip:'+ip,None)

    @staticmethod
    def normalize(raw):
        raw=asdict(raw) if is_dataclass(raw) else dict(raw)
        item={k:raw[k] for k in FIELDS if k in raw}
        item['address']=address(item.get('address'))
        item['mac']=mac_key(item.get('mac'))
        for k in ('name','title','last_seen'):
            item[k]=clean_text(item.get(k))
        port=item.get('web_port')
        item['web_port']=port if type(port) is int and 1<=port<=65535 else None
        item['web_scheme']='https' if item.get('web_scheme')=='https' else 'http'
        ports=item.get('ports',[])
        item['ports']=sorted({p for p in ports if isinstance(p,int) and not isinstance(p,bool) and 1<=p<=65535})[:128] if isinstance(ports,list) else []
        evidence=item.get('evidence',[])
        item['evidence']=[clean_text(v) for v in evidence[:16]] if isinstance(evidence,list) else []
        for k in ('local','gateway','saved_rdp','cached','remembered'):
            item[k]=bool(item.get(k,False))
        latency=item.get('latency')
        item['latency']=latency if isinstance(latency,(int,float)) and 0<=latency<=1e6 else None
        return item

    def load(self):
        self.records,self.profiles,self.error={},{},''
        self.shared_macs=set()
        if not self.path.exists():
            return []
        try:
            if self.path.stat().st_size>8*1024*1024:
                raise ValueError('历史文件超过大小上限。')
            data=json.loads(self.path.read_text(encoding='utf-8-sig'))
            if not isinstance(data,dict) or data.get('schema')!=1 or not isinstance(data.get('devices'),list) or len(data['devices'])>8192:
                raise ValueError('历史文件格式不受支持。')
            profiles=data.get('profiles',{})
            if not isinstance(profiles,dict):
                raise ValueError('分类记录格式无效。')
            for key,value in profiles.items():
                if not isinstance(value,dict) or value.get('category') not in CATEGORIES:
                    continue
                ip=address(value.get('address'))
                mac=mac_key(value.get('mac'))
                if key!=('mac:'+mac if mac else 'ip:'+ip):
                    continue
                self.profiles[key]={'category':value['category'],'alias':clean_text(value.get('alias'),80),'address':ip,'mac':mac}
            normalized=[self.normalize(raw) for raw in data['devices']]
            self.observe_macs(normalized)
            restored=[]
            for item in normalized:
                self.records[item['address']]=dict(item)
                item.update(remembered=True,cached=True,local=False,latency=None,evidence=['上次结果（尚未验证在线）'])
                profile=self.profile(item['address'],item['mac'])
                item.update(manual_category=profile['category'],alias=profile['alias'])
                restored.append(item)
            return restored
        except (OSError,ValueError,TypeError) as exc:
            self.error=f'上次记录读取失败：{exc}；原文件已保留。'
            self.records,self.profiles={},{}
            return []

    def save(self,devices):
        if self.error:
            raise InventoryError(self.error+' 未覆盖原文件。')
        values=devices.values() if isinstance(devices,dict) else devices
        records={}
        for raw in values:
            item=self.normalize(raw)
            if not item['last_seen']:
                item['last_seen']=self.records.get(item['address'],{}).get('last_seen','')
            records[item['address']]=item
            if len(records)>8192:
                raise InventoryError('保存设备数量超过上限。')
        payload={'schema':1,'saved_at':now(),'devices':[records[a] for a in sorted(records,key=ipaddress.ip_address)],'profiles':self.profiles}
        encoded=json.dumps(payload,ensure_ascii=False,indent=2).encode('utf-8')
        if len(encoded)>8*1024*1024:
            raise InventoryError('保存记录超过大小上限。')
        temporary=None
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.path.parent,prefix='.devices-',suffix='.tmp',delete=False) as file:
                temporary=Path(file.name)
                file.write(encoded)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary,self.path)
            temporary=None
            self.records=records
        except OSError as exc:
            raise InventoryError(f'设备记录保存失败：{exc}') from exc
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
