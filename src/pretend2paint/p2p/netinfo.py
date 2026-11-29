"""本機網路資訊（給開房者顯示自己的 IP，讓別人手動輸入）。"""

import contextlib
import socket


def local_ip_addresses() -> list[str]:
    """盡量找出本機的區網 IPv4 位址（不含 127.x），排序後回傳；找不到時回傳空 list。

    不會真的送出封包，也不會阻塞太久（只查本機設定）。
    """
    ips: set[str] = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s, contextlib.suppress(OSError):
        s.connect(("10.255.255.255", 1))  # UDP connect 不送封包，只是讓系統選網卡
        ips.add(s.getsockname()[0])
    with contextlib.suppress(OSError):
        ips.update(socket.gethostbyname_ex(socket.gethostname())[2])
    return sorted(ip for ip in ips if not ip.startswith("127."))
