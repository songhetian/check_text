"""
历史记录管理模块
"""

import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional, Tuple
from shared.models import MatchEvent, MatchRecord, RecordFilter
from shared.utils import generate_id, sanitize_filename

try:
    import pymysql

    pymysql.install_as_MySQLdb()
    import MySQLdb

    MYSQL_AVAILABLE = True
except ImportError:
    MYSQL_AVAILABLE = False
    import sqlite3


class HistoryManager:
    """历史记录管理器"""

    def __init__(self, db_config: dict = None):
        """
        初始化历史记录管理器

        Args:
            db_config: 数据库配置字典，包含以下键：
                - type: 数据库类型 ('mysql' 或 'sqlite')
                - host: MySQL主机地址
                - port: MySQL端口
                - user: MySQL用户名
                - password: MySQL密码
                - database: MySQL数据库名
                - sqlite_path: SQLite数据库文件路径（当type为sqlite时使用）
        """
        self.logger = logging.getLogger(__name__)

        # 默认配置
        if db_config is None:
            db_config = {
                "type": "mysql",
                "host": "192.168.2.3",
                "port": 3306,
                "user": "tian",
                "password": "root",
                "database": "screen_monitor",
            }

        self.db_config = db_config
        self.db_type = db_config.get("type", "mysql")

        if self.db_type == "mysql" and not MYSQL_AVAILABLE:
            self.logger.warning("MySQL库不可用，回退到SQLite")
            self.db_type = "sqlite"
            self.db_config["type"] = "sqlite"
            if "sqlite_path" not in self.db_config:
                self.db_config["sqlite_path"] = "data/history.db"

        # 设置数据库路径（用于SQLite和截图存储）
        if self.db_type == "sqlite":
            self.db_path = Path(self.db_config.get("sqlite_path", "data/history.db"))
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        else:
            # MySQL模式下，截图存储在data目录
            self.db_path = Path("data")
            self.db_path.mkdir(parents=True, exist_ok=True)

        self._init_database()

    def _get_connection(self):
        """获取数据库连接"""
        if self.db_type == "mysql":
            return MySQLdb.connect(
                host=self.db_config["host"],
                port=self.db_config["port"],
                user=self.db_config["user"],
                passwd=self.db_config["password"],
                db=self.db_config["database"],
                charset="utf8mb4",
            )
        else:
            return sqlite3.connect(self.db_path)

    def _init_database(self):
        """初始化数据库"""
        try:
            if self.db_type == "mysql":
                self._init_mysql_database()
            else:
                self._init_sqlite_database()

            self.logger.info(f"历史记录数据库初始化完成 (类型: {self.db_type})")

        except Exception as e:
            self.logger.error(f"数据库初始化失败: {e}")
            raise

    def _init_mysql_database(self):
        """初始化MySQL数据库"""
        # 首先尝试创建数据库
        try:
            conn = MySQLdb.connect(
                host=self.db_config["host"],
                port=self.db_config["port"],
                user=self.db_config["user"],
                passwd=self.db_config["password"],
                charset="utf8mb4",
            )

            cursor = conn.cursor()
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS {self.db_config['database']} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            conn.commit()
            conn.close()

        except Exception as e:
            self.logger.warning(f"创建数据库失败，可能数据库已存在: {e}")

        # 连接到指定数据库并创建表
        with self._get_connection() as conn:
            cursor = conn.cursor()

            # 创建历史记录表
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS match_records (
                    record_id VARCHAR(50) PRIMARY KEY,
                    user_name VARCHAR(100) NOT NULL,
                    matched_text TEXT NOT NULL,
                    original_text TEXT NOT NULL,
                    match_type VARCHAR(20) NOT NULL,
                    timestamp DATETIME NOT NULL,
                    screenshot_path TEXT,
                    screenshot_thumbnail LONGBLOB,
                    client_id VARCHAR(50) NOT NULL,
                    ip_address VARCHAR(45) NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_user_name (user_name),
                    INDEX idx_match_type (match_type),
                    INDEX idx_timestamp (timestamp)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
            )

            conn.commit()

    def _init_sqlite_database(self):
        """初始化SQLite数据库"""
        with self._get_connection() as conn:
            cursor = conn.cursor()

            # 创建历史记录表
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS match_records (
                    record_id TEXT PRIMARY KEY,
                    user_name TEXT NOT NULL,
                    matched_text TEXT NOT NULL,
                    original_text TEXT NOT NULL,
                    match_type TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    screenshot_path TEXT,
                    screenshot_thumbnail BLOB,
                    client_id TEXT NOT NULL,
                    ip_address TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """
            )

            # 创建索引以提高查询性能
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_user_name ON match_records(user_name)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_match_type ON match_records(match_type)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_timestamp ON match_records(timestamp)"
            )

            conn.commit()

    def save_match_record(self, match_event: MatchEvent) -> str:
        """保存匹配记录"""
        record_id = generate_id()

        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                # 保存截图文件（如果有）
                screenshot_path = None
                if match_event.screenshot_data:
                    screenshot_path = self._save_screenshot_file(
                        match_event.screenshot_data,
                        match_event.user_name,
                        match_event.matched_text,
                        match_event.timestamp,
                    )

                # 生成缩略图
                screenshot_thumbnail = None
                if match_event.screenshot_data:
                    screenshot_thumbnail = self._create_thumbnail(
                        match_event.screenshot_data
                    )

                if self.db_type == "mysql":
                    cursor.execute(
                        """
                        INSERT INTO match_records (
                            record_id, user_name, matched_text, original_text,
                            match_type, timestamp, screenshot_path, screenshot_thumbnail,
                            client_id, ip_address
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                        (
                            record_id,
                            match_event.user_name,
                            match_event.matched_text,
                            match_event.original_text,
                            match_event.match_type,
                            match_event.timestamp,
                            screenshot_path,
                            screenshot_thumbnail,
                            match_event.client_id,
                            "unknown",  # IP地址需要从其他地方获取
                        ),
                    )
                else:
                    cursor.execute(
                        """
                        INSERT INTO match_records (
                            record_id, user_name, matched_text, original_text,
                            match_type, timestamp, screenshot_path, screenshot_thumbnail,
                            client_id, ip_address
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                        (
                            record_id,
                            match_event.user_name,
                            match_event.matched_text,
                            match_event.original_text,
                            match_event.match_type,
                            match_event.timestamp.isoformat(),
                            screenshot_path,
                            screenshot_thumbnail,
                            match_event.client_id,
                            "unknown",  # IP地址需要从其他地方获取
                        ),
                    )

                conn.commit()
                self.logger.info(f"保存匹配记录成功: {record_id}")

                # 验证记录是否真的保存了
                if self.db_type == "mysql":
                    cursor.execute(
                        "SELECT COUNT(*) FROM match_records WHERE record_id = %s",
                        (record_id,),
                    )
                else:
                    cursor.execute(
                        "SELECT COUNT(*) FROM match_records WHERE record_id = ?",
                        (record_id,),
                    )

                count = cursor.fetchone()[0]
                if count == 0:
                    raise Exception(f"记录保存验证失败: {record_id}")

                return record_id

        except Exception as e:
            self.logger.error(f"保存匹配记录失败: {e}")
            raise

    def get_records_by_user(
        self, user_name: str, limit: int = 50, offset: int = 0
    ) -> List[MatchRecord]:
        """按用户名获取记录"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                if self.db_type == "mysql":
                    cursor.execute(
                        """
                        SELECT * FROM match_records
                        WHERE user_name = %s
                        ORDER BY timestamp DESC
                        LIMIT %s OFFSET %s
                    """,
                        (user_name, limit, offset),
                    )
                else:
                    cursor.execute(
                        """
                        SELECT * FROM match_records
                        WHERE user_name = ?
                        ORDER BY timestamp DESC
                        LIMIT ? OFFSET ?
                    """,
                        (user_name, limit, offset),
                    )

                rows = cursor.fetchall()
                return [self._row_to_record(row) for row in rows]

        except Exception as e:
            self.logger.error(f"按用户查询记录失败: {e}")
            return []

    def get_records_by_type(
        self, match_type: str, limit: int = 50, offset: int = 0
    ) -> List[MatchRecord]:
        """按匹配类型获取记录"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                if self.db_type == "mysql":
                    cursor.execute(
                        """
                        SELECT * FROM match_records
                        WHERE match_type = %s
                        ORDER BY timestamp DESC
                        LIMIT %s OFFSET %s
                    """,
                        (match_type, limit, offset),
                    )
                else:
                    cursor.execute(
                        """
                        SELECT * FROM match_records
                        WHERE match_type = ?
                        ORDER BY timestamp DESC
                        LIMIT ? OFFSET ?
                    """,
                        (match_type, limit, offset),
                    )

                rows = cursor.fetchall()
                return [self._row_to_record(row) for row in rows]

        except Exception as e:
            self.logger.error(f"按类型查询记录失败: {e}")
            return []

    def get_all_records(self, limit: int = 50, offset: int = 0) -> List[MatchRecord]:
        """获取所有记录"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                if self.db_type == "mysql":
                    cursor.execute(
                        """
                        SELECT * FROM match_records
                        ORDER BY timestamp DESC
                        LIMIT %s OFFSET %s
                    """,
                        (limit, offset),
                    )
                else:
                    cursor.execute(
                        """
                        SELECT * FROM match_records
                        ORDER BY timestamp DESC
                        LIMIT ? OFFSET ?
                    """,
                        (limit, offset),
                    )

                rows = cursor.fetchall()
                return [self._row_to_record(row) for row in rows]

        except Exception as e:
            self.logger.error(f"查询所有记录失败: {e}")
            return []

    def get_record_count(self) -> int:
        """获取记录总数"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM match_records")
                return cursor.fetchone()[0]

        except Exception as e:
            self.logger.error(f"获取记录总数失败: {e}")
            return 0

    def delete_old_records(self, days: int = 30):
        """删除旧记录"""
        cutoff_date = datetime.now() - timedelta(days=days)

        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                # 获取要删除的记录的截图路径
                if self.db_type == "mysql":
                    cursor.execute(
                        """
                        SELECT screenshot_path FROM match_records
                        WHERE timestamp < %s AND screenshot_path IS NOT NULL
                    """,
                        (cutoff_date,),
                    )
                else:
                    cursor.execute(
                        """
                        SELECT screenshot_path FROM match_records
                        WHERE timestamp < ? AND screenshot_path IS NOT NULL
                    """,
                        (cutoff_date.isoformat(),),
                    )

                screenshot_paths = [row[0] for row in cursor.fetchall()]

                # 删除数据库记录
                if self.db_type == "mysql":
                    cursor.execute(
                        "DELETE FROM match_records WHERE timestamp < %s", (cutoff_date,)
                    )
                else:
                    cursor.execute(
                        "DELETE FROM match_records WHERE timestamp < ?",
                        (cutoff_date.isoformat(),),
                    )

                deleted_count = cursor.rowcount
                conn.commit()

                # 删除截图文件
                for path in screenshot_paths:
                    try:
                        if os.path.exists(path):
                            os.remove(path)
                    except OSError as e:
                        self.logger.warning(f"删除截图文件失败: {path}, 错误: {e}")

                self.logger.info(f"删除了 {deleted_count} 条旧记录")

        except Exception as e:
            self.logger.error(f"删除旧记录失败: {e}")

    def search_records(
        self,
        user_name: Optional[str] = None,
        match_type: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[MatchRecord]:
        """搜索记录"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                # 构建查询条件
                conditions = []
                params = []

                if user_name:
                    if self.db_type == "mysql":
                        conditions.append("user_name = %s")
                    else:
                        conditions.append("user_name = ?")
                    params.append(user_name)

                if match_type:
                    if self.db_type == "mysql":
                        conditions.append("match_type = %s")
                    else:
                        conditions.append("match_type = ?")
                    params.append(match_type)

                if start_date:
                    if self.db_type == "mysql":
                        conditions.append("timestamp >= %s")
                        params.append(start_date)
                    else:
                        conditions.append("timestamp >= ?")
                        params.append(start_date.isoformat())

                if end_date:
                    if self.db_type == "mysql":
                        conditions.append("timestamp <= %s")
                        params.append(end_date)
                    else:
                        conditions.append("timestamp <= ?")
                        params.append(end_date.isoformat())

                where_clause = ""
                if conditions:
                    where_clause = "WHERE " + " AND ".join(conditions)

                query = f"""
                    SELECT * FROM match_records
                    {where_clause}
                    ORDER BY timestamp DESC
                    LIMIT {"%" if self.db_type == 'mysql' else "?"} OFFSET {"%" if self.db_type == 'mysql' else "?"}
                """

                params.extend([limit, offset])
                cursor.execute(query, params)

                rows = cursor.fetchall()
                return [self._row_to_record(row) for row in rows]

        except Exception as e:
            self.logger.error(f"搜索记录失败: {e}")
            return []

    def _save_screenshot_file(
        self,
        screenshot_data: bytes,
        user_name: str,
        matched_text: str,
        timestamp: datetime,
    ) -> str:
        """保存截图文件"""
        if self.db_type == "mysql":
            screenshots_dir = self.db_path / "screenshots"
        else:
            screenshots_dir = self.db_path.parent / "screenshots"

        screenshots_dir.mkdir(parents=True, exist_ok=True)

        # 生成文件名
        timestamp_str = timestamp.strftime("%Y%m%d%H%M%S")
        safe_user_name = sanitize_filename(user_name)
        safe_matched_text = sanitize_filename(matched_text)
        filename = f"{safe_user_name}_{safe_matched_text}_{timestamp_str}.png"

        file_path = screenshots_dir / filename

        try:
            with open(file_path, "wb") as f:
                f.write(screenshot_data)
            return str(file_path)
        except IOError as e:
            self.logger.error(f"保存截图文件失败: {e}")
            return None

    def _create_thumbnail(
        self, screenshot_data: bytes, size: Tuple[int, int] = (150, 150)
    ) -> Optional[bytes]:
        """创建缩略图"""
        try:
            from PIL import Image
            import io

            # 打开图像
            image = Image.open(io.BytesIO(screenshot_data))

            # 创建缩略图
            image.thumbnail(size, Image.Resampling.LANCZOS)

            # 转换为bytes
            thumbnail_io = io.BytesIO()
            image.save(thumbnail_io, format="PNG")
            return thumbnail_io.getvalue()

        except Exception as e:
            self.logger.warning(f"创建缩略图失败: {e}")
            return None

    def _row_to_record(self, row) -> MatchRecord:
        """将数据库行转换为MatchRecord对象"""
        # 处理时间戳格式差异
        if self.db_type == "mysql":
            timestamp = (
                row[5]
                if isinstance(row[5], datetime)
                else datetime.fromisoformat(str(row[5]))
            )
        else:
            timestamp = datetime.fromisoformat(row[5])

        return MatchRecord(
            record_id=row[0],
            user_name=row[1],
            matched_text=row[2],
            original_text=row[3],
            match_type=row[4],
            timestamp=timestamp,
            screenshot_path=row[6],
            screenshot_thumbnail=row[7],
            client_id=row[8],
            ip_address=row[9],
        )
