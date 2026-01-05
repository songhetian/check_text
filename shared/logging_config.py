"""
日志配置模块
"""

import logging
import logging.handlers
import os
from pathlib import Path
from datetime import datetime
from typing import Optional
from shared.utils import get_app_dir


class LogManager:
    """日志管理器"""

    def __init__(
        self,
        log_dir: str = "logs",
        max_file_size: int = 52428800,
        max_backup_count: int = 5,
    ):
        self.log_dir = get_app_dir() / log_dir
        self.log_dir.mkdir(exist_ok=True)
        self.max_file_size = max_file_size  # 50MB
        self.max_backup_count = max_backup_count
        self.logger = None

    def setup_logging(
        self, name: str = "screen_monitor", level: str = "INFO"
    ) -> logging.Logger:
        """设置日志配置，带错误恢复机制"""
        # 清理文件名
        from shared.utils import sanitize_filename

        safe_name = sanitize_filename(name)

        # 创建logger
        logger = logging.getLogger(safe_name)
        logger.setLevel(getattr(logging, level.upper()))

        # 清除现有的处理器
        logger.handlers.clear()

        # 创建格式器
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        # 控制台处理器（总是尝试添加）
        try:
            console_handler = logging.StreamHandler()
            console_handler.setLevel(logging.INFO)
            console_handler.setFormatter(formatter)
            logger.addHandler(console_handler)
        except Exception as e:
            # 如果控制台处理器失败，至少记录到标准错误
            import sys

            print(f"警告：无法设置控制台日志处理器: {e}", file=sys.stderr)

        # 文件处理器（带轮转和错误恢复）
        log_file = self.log_dir / f"{safe_name}.log"
        file_handler = None

        # 尝试多种文件处理器策略
        for attempt in range(3):
            try:
                file_handler = logging.handlers.RotatingFileHandler(
                    log_file,
                    maxBytes=self.max_file_size,
                    backupCount=self.max_backup_count,
                    encoding="utf-8",
                )
                file_handler.setLevel(getattr(logging, level.upper()))
                file_handler.setFormatter(formatter)
                logger.addHandler(file_handler)
                break

            except PermissionError as e:
                # 权限错误，尝试使用临时目录
                if attempt == 0:
                    import tempfile

                    temp_log_dir = Path(tempfile.gettempdir()) / "screen_monitor_logs"
                    temp_log_dir.mkdir(exist_ok=True)
                    log_file = temp_log_dir / f"{safe_name}.log"
                    logger.warning(f"日志目录权限不足，使用临时目录: {temp_log_dir}")
                    continue
                elif attempt == 1:
                    # 尝试用户主目录
                    home_log_dir = Path.home() / ".screen_monitor" / "logs"
                    home_log_dir.mkdir(parents=True, exist_ok=True)
                    log_file = home_log_dir / f"{safe_name}.log"
                    logger.warning(f"使用用户主目录作为日志目录: {home_log_dir}")
                    continue
                else:
                    logger.error(f"无法创建文件日志处理器: {e}")
                    break

            except OSError as e:
                logger.error(
                    f"文件系统错误，无法创建日志文件 (尝试 {attempt + 1}/3): {e}"
                )
                if attempt == 2:
                    break

            except Exception as e:
                logger.error(f"创建文件日志处理器失败 (尝试 {attempt + 1}/3): {e}")
                if attempt == 2:
                    break

        self.logger = logger

        if file_handler:
            logger.info(f"日志系统初始化完成，日志文件: {log_file}")
        else:
            logger.warning("日志系统初始化完成，但文件日志不可用，仅使用控制台日志")

        return logger

    def log_match_event(
        self, client_id: str, user_name: str, matched_text: str, timestamp: datetime
    ):
        """记录匹配事件，带错误处理"""
        try:
            if self.logger:
                # 清理敏感信息
                safe_client_id = (
                    str(client_id)[:8] + "..."
                    if len(str(client_id)) > 8
                    else str(client_id)
                )
                safe_matched_text = (
                    matched_text[:100] + "..."
                    if len(matched_text) > 100
                    else matched_text
                )

                self.logger.info(
                    f"匹配事件 - 客户端: {safe_client_id}, 用户: {user_name}, "
                    f"匹配文字: {safe_matched_text}, 时间: {timestamp}"
                )
        except Exception as e:
            # 如果日志记录失败，至少输出到标准错误
            import sys

            print(f"日志记录失败: {e}", file=sys.stderr)

    def rotate_log_file(self):
        """手动轮转日志文件，带错误处理"""
        if not self.logger:
            return

        try:
            for handler in self.logger.handlers:
                if isinstance(handler, logging.handlers.RotatingFileHandler):
                    handler.doRollover()
                    self.logger.info("日志文件已轮转")
                    break
        except Exception as e:
            self.logger.error(f"日志文件轮转失败: {e}")

    def cleanup_old_logs(self, days: int = 30):
        """清理旧日志文件，带错误处理"""
        cutoff_time = datetime.now().timestamp() - (days * 24 * 3600)
        cleaned_count = 0
        failed_count = 0

        try:
            for log_file in self.log_dir.glob("*.log*"):
                try:
                    if log_file.stat().st_mtime < cutoff_time:
                        log_file.unlink()
                        cleaned_count += 1
                except OSError as e:
                    failed_count += 1
                    if self.logger:
                        self.logger.warning(
                            f"删除旧日志文件失败: {log_file}, 错误: {e}"
                        )
                except Exception as e:
                    failed_count += 1
                    if self.logger:
                        self.logger.error(
                            f"处理日志文件时发生未知错误: {log_file}, 错误: {e}"
                        )

            if self.logger:
                if cleaned_count > 0:
                    self.logger.info(f"清理了 {cleaned_count} 个旧日志文件")
                if failed_count > 0:
                    self.logger.warning(f"有 {failed_count} 个日志文件清理失败")

        except Exception as e:
            if self.logger:
                self.logger.error(f"日志清理过程失败: {e}")

    def enforce_backup_count(self, log_name: str = "screen_monitor"):
        """强制执行备份数量限制，带错误处理"""
        try:
            from shared.utils import sanitize_filename

            safe_name = sanitize_filename(log_name)

            # 获取所有相关的日志文件
            log_files = list(self.log_dir.glob(f"{safe_name}.log*"))

            # 按修改时间排序（最新的在前）
            log_files.sort(key=lambda f: f.stat().st_mtime, reverse=True)

            # 保留主文件和指定数量的备份文件
            max_files = self.max_backup_count + 1  # +1 for the main log file

            if len(log_files) > max_files:
                files_to_delete = log_files[max_files:]
                deleted_count = 0
                failed_count = 0

                for file_to_delete in files_to_delete:
                    try:
                        file_to_delete.unlink()
                        deleted_count += 1
                        if self.logger:
                            self.logger.debug(f"删除多余的日志文件: {file_to_delete}")
                    except OSError as e:
                        failed_count += 1
                        if self.logger:
                            self.logger.warning(
                                f"删除日志文件失败: {file_to_delete}, 错误: {e}"
                            )
                    except Exception as e:
                        failed_count += 1
                        if self.logger:
                            self.logger.error(
                                f"删除日志文件时发生未知错误: {file_to_delete}, 错误: {e}"
                            )

                if self.logger and (deleted_count > 0 or failed_count > 0):
                    self.logger.info(
                        f"日志文件清理完成: 删除 {deleted_count} 个，失败 {failed_count} 个"
                    )

        except Exception as e:
            if self.logger:
                self.logger.error(f"强制备份数量限制失败: {e}")

    def get_log_size(self, log_name: str = "screen_monitor") -> int:
        """获取日志文件大小，带错误处理"""
        try:
            log_file = self.log_dir / f"{log_name}.log"
            if log_file.exists():
                return log_file.stat().st_size
        except Exception as e:
            if self.logger:
                self.logger.warning(f"获取日志文件大小失败: {e}")
        return 0

    def get_log_files(self) -> list:
        """获取所有日志文件列表，带错误处理"""
        try:
            return list(self.log_dir.glob("*.log*"))
        except Exception as e:
            if self.logger:
                self.logger.error(f"获取日志文件列表失败: {e}")
            return []


def setup_basic_logging(log_level: str = "INFO") -> logging.Logger:
    """快速设置基础日志"""
    log_manager = LogManager()
    return log_manager.setup_logging(level=log_level)
