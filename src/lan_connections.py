"""Connection launchers. Passwords remain entirely with Windows Remote Desktop."""
import ipaddress
import os
from pathlib import Path
import subprocess
import winreg


def saved_rdp_targets():
    """Read target names only, never passwords, credential blobs or usernames."""
    targets = set()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r'Software\Microsoft\Terminal Server Client\Servers') as key:
            for i in range(min(winreg.QueryInfoKey(key)[0], 512)):
                targets.add(winreg.EnumKey(key, i).lower())
    except OSError:
        pass
    return targets


def rdp_command(address):
    # A validated numeric address cannot become an option or shell command.
    address = str(ipaddress.IPv4Address(address))
    executable = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'mstsc.exe'
    return [str(executable), '/v:' + address]


def launch_rdp(address):
    # No /prompt or /public: the regular client keeps its usual saved credentials.
    # This is an interactive window requested by clicking Connect.
    return subprocess.Popen(rdp_command(address), close_fds=True)
