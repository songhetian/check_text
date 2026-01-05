"""
通用工具模块
"""

import uuid
import socket
import base64
from datetime import datetime
from typing import Optional, List, Tuple
import re
import os
import sys
from pathlib import Path


def generate_id() -> str:
    """生成唯一ID"""
    return str(uuid.uuid4())


def get_base_dir() -> Path:
    """获取程序主目录"""
    if hasattr(sys, "_MEIPASS"):
        # PyInstaller 打包后的临时目录
        return Path(sys._MEIPASS)
    # 开发环境下的项目根目录
    return Path(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


def get_app_dir() -> Path:
    """获取应用程序运行时的根目录 (如果是打包后的 EXE，则为 EXE 所在目录)"""
    if hasattr(sys, "frozen") and hasattr(sys, "_MEIPASS"):
        # 打包环境：返回 EXE 所在文件夹
        return Path(os.path.dirname(sys.executable))
    # 开发环境：返回项目根目录
    return get_base_dir()


def get_resource_path(relative_path: str) -> str:
    """获取资源文件绝对路径 (适配打包环境)"""
    # 1. 优先在应用可执行文件所在目录查找 (外部资源如配置文件)
    app_dir = get_app_dir()
    external_path = app_dir / relative_path
    if external_path.exists():
        return str(external_path)

    # 2. 检查 PyInstaller 6.x+ 的 _internal 目录
    internal_path = app_dir / "_internal" / relative_path
    if internal_path.exists():
        return str(internal_path)

    # 3. 在 PyInstaller 临时目录查找 (针对 Onefile 模式)
    if hasattr(sys, "_MEIPASS"):
        meipass_root = Path(sys._MEIPASS)
        # 直接在内部根目录找
        meipass_path = meipass_root / relative_path
        if meipass_path.exists():
            return str(meipass_path)
        # 在内部 _internal 找
        meipass_internal = meipass_root / "_internal" / relative_path
        if meipass_internal.exists():
            return str(meipass_internal)

    # 4. 开发环境下回退到项目根目录
    return os.path.join(get_base_dir(), relative_path)


def get_local_ip() -> str:
    """获取本机IP地址"""
    try:
        # 连接到一个远程地址来获取本机IP
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def validate_ip_address(ip: str) -> bool:
    """验证IP地址格式"""
    try:
        parts = ip.split(".")
        if len(parts) != 4:
            return False
        for part in parts:
            if not part.isdigit() or not (0 <= int(part) <= 255):
                return False
        return True
    except (ValueError, AttributeError):
        return False


def validate_port(port: int) -> bool:
    """验证端口号"""
    return 1 <= port <= 65535


def sanitize_filename(filename: str) -> str:
    """清理文件名，移除非法字符"""
    # 移除或替换非法字符，包括控制字符
    illegal_chars = r'[<>:"/\\|?*\x00-\x1f\x7f-\x9f]'
    sanitized = re.sub(illegal_chars, "_", filename)

    # 移除非ASCII字符（保留基本拉丁字符）
    sanitized = re.sub(r"[^\x20-\x7E]", "_", sanitized)

    # 移除前后空格和点
    sanitized = sanitized.strip(" .")

    # 确保文件名不为空
    if not sanitized:
        sanitized = "unnamed"

    # 限制长度
    if len(sanitized) > 200:
        sanitized = sanitized[:200]

    return sanitized


def format_timestamp(timestamp: datetime, format_str: str = "%Y%m%d%H%M%S") -> str:
    """格式化时间戳"""
    return timestamp.strftime(format_str)


def encode_image_base64(image_data: bytes) -> str:
    """将图像数据编码为base64字符串"""
    return base64.b64encode(image_data).decode("utf-8")


def decode_image_base64(encoded_data: str) -> bytes:
    """将base64字符串解码为图像数据"""
    return base64.b64decode(encoded_data.encode("utf-8"))


def validate_regex_pattern(pattern: str) -> bool:
    """验证正则表达式模式"""
    try:
        re.compile(pattern)
        return True
    except re.error:
        return False


def scan_network_ports(
    host: str, port_range: Tuple[int, int], timeout: float = 1.0
) -> List[int]:
    """扫描网络端口"""
    open_ports = []
    start_port, end_port = port_range

    for port in range(start_port, end_port + 1):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(timeout)
                result = sock.connect_ex((host, port))
                if result == 0:
                    open_ports.append(port)
        except Exception:
            continue

    return open_ports


def calculate_file_size_mb(file_path: str) -> float:
    """计算文件大小（MB）"""
    try:
        import os

        size_bytes = os.path.getsize(file_path)
        return size_bytes / (1024 * 1024)
    except OSError:
        return 0.0


class RetryHelper:
    """重试助手类"""

    @staticmethod
    def exponential_backoff(
        attempt: int, base_delay: float = 1.0, max_delay: float = 60.0
    ) -> float:
        """计算指数退避延迟"""
        delay = base_delay * (2**attempt)
        return min(delay, max_delay)

    @staticmethod
    def should_retry(attempt: int, max_attempts: int = 3) -> bool:
        """判断是否应该重试"""
        return attempt < max_attempts


class TextMatcher:
    """文字匹配工具"""

    @staticmethod
    def match_contains(text: str, pattern: str) -> bool:
        """包含匹配"""
        return pattern.lower() in text.lower()

    @staticmethod
    def match_exact(text: str, pattern: str) -> bool:
        """精确匹配"""
        return text.strip() == pattern.strip()

    @staticmethod
    def match_regex(text: str, pattern: str) -> bool:
        """正则表达式匹配"""
        try:
            return bool(re.search(pattern, text, re.IGNORECASE))
        except re.error:
            return False

    @staticmethod
    def find_matches(
        text: str, patterns: List[Tuple[str, str]]
    ) -> List[Tuple[str, str]]:
        """
        查找所有匹配的模式

        Args:
            text: 要匹配的文本
            patterns: 模式列表，每个元素为 (pattern, match_type)

        Returns:
            匹配的模式列表
        """
        matches = []

        for pattern, match_type in patterns:
            if match_type == "contains" and TextMatcher.match_contains(text, pattern):
                matches.append((pattern, match_type))
            elif match_type == "exact" and TextMatcher.match_exact(text, pattern):
                matches.append((pattern, match_type))
            elif match_type == "regex" and TextMatcher.match_regex(text, pattern):
                matches.append((pattern, match_type))

        return matches
