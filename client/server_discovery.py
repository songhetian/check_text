"""
服务器发现组件
"""

import socket
import asyncio
import logging
import threading
import time
import json
from typing import List, Optional, Tuple, Callable, Dict
from concurrent.futures import ThreadPoolExecutor, as_completed


class ServerDiscovery:
    """服务器发现器"""

    # 默认只扫描常用端口，避免大量端口扫描导致的卡顿
    def __init__(self, port_range: Tuple[int, int] = (8765, 8770)): # 原来是 8000-9000
        """
            初始化服务器发现器
        Args:
                port_range: 端口扫描范围 (start, end)
        """
        self.port_range = port_range
        self.logger = logging.getLogger(__name__)
        self._discovery_active = False
        self._discovery_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

        # 回调函数
        self.on_server_found: Optional[Callable[[str, int, str], None]] = None
        self.on_discovery_complete: Optional[
            Callable[ [List[Tuple[str, int, str]]], None]
        ] = None

    def stop_scan(self) -> None:
        """停止当前的扫描"""
        self._stop_event.set()
        self.logger.info("已发送停止扫描信号")

    def scan_network(self, timeout: float = 2.0) -> List[Tuple[str, int, str]]:
        """
        扫描网络寻找可用的监控服务器

        Args:
            timeout: 连接超时时间（秒）

        Returns:
            发现的服务器列表 [(host, port, admin_name), ...]
        """
        self._stop_event.clear()
        self.logger.info(
            f"开始扫描网络，端口范围: {self.port_range[0]}-{self.port_range[1]}"
        )

        local_ips = self._get_local_network_ips()
        servers_found = []

        # 减少并发数，避免启动大量线程导致 GIL 锁竞争或 CPU 占用过高导致主线程卡顿
        with ThreadPoolExecutor(max_workers=20) as executor:
            future_to_addr = {}
            for ip in local_ips:
                if self._stop_event.is_set():
                    break
                for port in range(self.port_range[0], self.port_range[1] + 1):
                    if self._stop_event.is_set():
                        break
                    future = executor.submit(
                        self._test_server_connection, ip, port, timeout
                    )
                    future_to_addr[future] = (ip, port)

            for future in as_completed(future_to_addr):
                if self._stop_event.is_set():
                    self.logger.info("扫描已被用户中断")
                    for f in future_to_addr:
                        f.cancel()
                    break

                ip, port = future_to_addr[future]
                try:
                    success, admin_name = future.result()
                    if success:
                        server_addr = (ip, port, admin_name or "未知管理员")
                        servers_found.append(server_addr)
                        self.logger.info(f"发现服务器: {ip}:{port} (管理员: {admin_name})")

                        if self.on_server_found:
                            try:
                                self.on_server_found(ip, port, admin_name)
                            except Exception as e:
                                self.logger.error(f"服务器发现回调失败: {e}")
                except Exception:
                    pass

        self.logger.info(f"网络扫描完成，发现 {len(servers_found)} 个服务器")
        return servers_found

    def _get_local_network_ips(self) -> List[str]:
        """获取本地网络中所有接口的IP地址范围"""
        all_ips = set()
        all_ips.add("127.0.0.1")

        try:
            # 获取本机所有接口的IP
            hostname = socket.gethostname()
            # gethostbyname_ex 可以返回所有关联的IP，但有时不全面
            _, _, ip_list = socket.gethostbyname_ex(hostname)

            # 另外通过尝试连接获取外网IP（不实际连接）
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.connect(("8.8.8.8", 80))
                primary_ip = s.getsockname()[0]
                if primary_ip not in ip_list:
                    ip_list.append(primary_ip)
                s.close()
            except:
                pass

            for local_ip in ip_list:
                if local_ip.startswith("127."):
                    continue

                ip_parts = local_ip.split(".")
                if len(ip_parts) == 4:
                    network_base = ".".join(ip_parts[:3])
                    # 生成同网段的所有IP
                    for i in range(1, 255):
                        all_ips.add(f"{network_base}.{i}")

        except Exception as e:
            self.logger.error(f"获取本地网络IP失败: {e}")

        result = sorted(list(all_ips))
        self.logger.debug(f"生成的待扫描IP列表共 {len(result)} 个地址")
        return result

    def _test_server_connection(
        self, host: str, port: int, timeout: float = 2.0
    ) -> Tuple[bool, Optional[str]]:
        """
        测试服务器连接

        Args:
            host: 主机地址
            port: 端口号
            timeout: 超时时间

        Returns:
            (是否可以连接, 管理员名称)
        """
        try:
            with socket.create_connection((host, port), timeout=timeout) as sock:
                # 发送简单的HTTP请求来测试WebSocket服务器
                sock.send(
                    b"GET / HTTP/1.1\r\nHost: %s:%d\r\nConnection: close\r\n\r\n" % (host.encode(), port)
                )

                # 设置一个读取超时，稍短于连接超时
                sock.settimeout(timeout)
                response = b""
                try:
                    while True:
                        data = sock.recv(1024)
                        if not data:
                            break
                        response += data
                        if b"\r\n\r\n" in response and len(response) > 500: # 稍微多读一点确保读完Header
                            break
                        if len(response) > 4096: # 限制读取大小
                            break
                except socket.timeout:
                    pass

                decoded_resp = response.decode("utf-8", errors="ignore")

                # 检查是否是 JSON 格式的发现响应
                if "{" in decoded_resp and "admin_name" in decoded_resp:
                    try:
                        # 尝试寻找 JSON 部分
                        start_idx = decoded_resp.find("{")
                        if start_idx != -1:
                            json_str = decoded_resp[start_idx:]
                            # 寻找最后一个 }
                            end_idx = json_str.rfind("}")
                            if end_idx != -1:
                                json_str = json_str[:end_idx+1]
                                server_info = json.loads(json_str)
                                if server_info.get("status") == "running" or server_info.get("type") == "monitoring_server":
                                    return True, server_info.get("admin_name", "未知管理员")
                    except Exception:
                        pass

                # 兼容旧版本或普通的 WebSocket 升级响应
                if "websocket" in decoded_resp.lower() or "upgrade" in decoded_resp.lower():
                    return True, "未知管理员"

        except (socket.timeout, socket.error, ConnectionRefusedError):
            pass
        except Exception as e:
            self.logger.debug(f"测试连接 {host}:{port} 时发生异常: {e}")

        return False, None

    def start_continuous_discovery(self, interval: int = 30) -> None:
        """
        启动持续的服务器发现

        Args:
            interval: 发现间隔（秒）
        """
        if self._discovery_active:
            self.logger.warning("服务器发现已在运行")
            return

        self._discovery_active = True
        self._stop_event.clear()

        self._discovery_thread = threading.Thread(
            target=self._discovery_loop,
            args=(interval,),
            name="ServerDiscoveryThread",
            daemon=True,
        )
        self._discovery_thread.start()

        self.logger.info(f"启动持续服务器发现，间隔: {interval}秒")

    def stop_continuous_discovery(self) -> None:
        """停止持续的服务器发现"""
        if not self._discovery_active:
            return

        self._discovery_active = False
        self._stop_event.set()

        # 等待事件循环线程结束 (由于是 daemon 线程，不需要阻塞 GUI 等待)
        if self._discovery_thread and self._discovery_thread.is_alive():
            # self._discovery_thread.join(timeout=5.0)
            pass

        self.logger.info("服务器发现已停止")

    def _discovery_loop(self, interval: int) -> None:
        """服务器发现循环"""
        while self._discovery_active and not self._stop_event.is_set():
            try:
                servers = self.scan_network()

                # 调用发现完成回调
                if self.on_discovery_complete:
                    try:
                        self.on_discovery_complete(servers)
                    except Exception as e:
                        self.logger.error(f"发现完成回调失败: {e}")

                # 等待下一次扫描
                if self._stop_event.wait(timeout=interval):
                    break  # 收到停止信号

            except Exception as e:
                self.logger.error(f"服务器发现循环出错: {e}")
                # 短暂等待后继续
                if self._stop_event.wait(timeout=5.0):
                    break

    def get_local_ip(self) -> str:
        """获取本机IP地址"""
        try:
            # 连接到一个远程地址来获取本机IP
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                return s.getsockname()[0]
        except Exception:
            try:
                return socket.gethostbyname(socket.gethostname())
            except Exception:
                return "127.0.0.1"

    def is_discovery_active(self) -> bool:
        """检查服务器发现是否活跃"""
        return self._discovery_active
