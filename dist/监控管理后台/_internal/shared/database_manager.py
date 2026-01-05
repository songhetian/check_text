"""
数据库管理模块 - 统一管理所有数据库操作 (MySQL 专用)
"""

import logging
import json
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any, Tuple
from shared.models import MatchEvent, MatchRecord, RecordFilter
from shared.utils import generate_id, sanitize_filename
from shared.auth_utils import verify_password

try:
    # 尝试安装 pymysql 作为 MySQLdb 的替代
    import pymysql
    pymysql.install_as_MySQLdb()
    import MySQLdb
    MYSQL_AVAILABLE = True
except ImportError:
    MYSQL_AVAILABLE = False


class DatabaseManager:
    """统一数据库管理器 (MySQL)"""

    def __init__(self, db_config: dict = None):
        """
        初始化数据库管理器
        """
        self.logger = logging.getLogger(__name__)

        if not MYSQL_AVAILABLE:
            self.logger.error("MySQL 驱动 (pymysql/mysqlclient) 未安装，无法启动数据库管理模块。")
            raise ImportError("MySQL driver is required. Please install pymysql or mysqlclient.")

        # 默认配置
        if db_config is None:
            db_config = {
                "host": "localhost",
                "port": 3306,
                "user": "root",
                "password": "",
                "database": "screen_monitor",
            }

        self.db_config = db_config
        self._init_database()

    def _get_connection(self):
        """获取数据库连接"""
        return MySQLdb.connect(
            host=self.db_config["host"],
            port=self.db_config["port"],
            user=self.db_config["user"],
            passwd=self.db_config["password"],
            db=self.db_config["database"],
            charset="utf8mb4",
        )

    def _init_database(self):
        """初始化数据库环境"""
        try:
            # 1. 尝试连接 MySQL (不指定数据库) 以检查/创建数据库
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

            # 2. 执行建表脚本或确保基础表存在
            # 建议用户手动导入 init_db.sql，代码中仅做连通性测试。
            self.logger.info(f"数据库 {self.db_config['database']} 初始化完成")

        except Exception as e:
            self.logger.error(f"数据库初始化失败: {e}")
            raise

    # ==================== 用户认证与管理 ====================

    def verify_user(self, user_name: str, password: str) -> Optional[dict]:
        """验证用户登录"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT user_id, user_name, password_hash, role, is_active FROM users WHERE user_name = %s",
                    (user_name,)
                )
                result = cursor.fetchone()

                if result:
                    u_id, u_name, p_hash, role, active = result
                    if not active:
                        self.logger.warning(f"用户 {user_name} 已停用")
                        return None

                    if verify_password(password, p_hash):
                        return {
                            "user_id": u_id,
                            "user_name": u_name,
                            "role": role
                        }
                return None
        except Exception as e:
            self.logger.error(f"登录验证失败: {e}")
            return None

    def add_user(self, user_name: str, password_hash: str, role: str = 'user', display_name: str = None) -> bool:
        """添加新用户"""
        try:
            user_id = generate_id()
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """INSERT INTO users (user_id, user_name, password_hash, role, display_name)
                       VALUES (%s, %s, %s, %s, %s)""",
                    (user_id, user_name, password_hash, role, display_name)
                )
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"添加用户失败: {e}")
            return False

    def delete_users_batch(self, user_ids: List[str]) -> int:
        """批量删除用户"""
        if not user_ids: return 0
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                format_strings = ','.join(['%s'] * len(user_ids))
                cursor.execute(f"DELETE FROM users WHERE user_id IN ({format_strings})", tuple(user_ids))
                conn.commit()
                return cursor.rowcount
        except Exception as e:
            self.logger.error(f"批量删除用户失败: {e}")
            return 0

    def get_users_list(self) -> List[dict]:
        """获取所有用户列表"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT user_id, user_name, role, display_name, is_active, created_at FROM users")
                users = []
                for row in cursor.fetchall():
                    users.append({
                        "user_id": row[0],
                        "user_name": row[1],
                        "role": row[2],
                        "display_name": row[3],
                        "is_active": bool(row[4]),
                        "created_at": row[5]
                    })
                return users
        except Exception as e:
            self.logger.error(f"获取用户列表失败: {e}")
            return []

    # ==================== 配置管理 ====================

    def save_config(self, config_key: str, config_value: dict, config_type: str = "system", description: str = None) -> bool:
        """保存配置到数据库 (JSON 格式)"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """INSERT INTO system_config (config_key, config_value, config_type, description)
                       VALUES (%s, %s, %s, %s)
                       ON DUPLICATE KEY UPDATE
                       config_value = VALUES(config_value),
                       config_type = VALUES(config_type),
                       description = VALUES(description)""",
                    (config_key, json.dumps(config_value), config_type, description)
                )
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"保存配置失败: {e}")
            return False

    def load_config(self, config_key: str) -> Optional[dict]:
        """加载配置"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT config_value FROM system_config WHERE config_key = %s", (config_key,))
                result = cursor.fetchone()
                return json.loads(result[0]) if result else None
        except Exception as e:
            self.logger.error(f"加载配置失败: {e}")
            return None

    # ==================== 客户端状态 ====================

    def update_client_status(self, client_id: str, user_id: str, user_name: str, ip_address: str, status: str, client_info: dict = None) -> bool:
        """更新客户端在线状态"""
        try:
            now = datetime.now()
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """INSERT INTO client_status (client_id, user_id, user_name, ip_address, status, last_activity, connection_time, client_info)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                       ON DUPLICATE KEY UPDATE
                       user_id = VALUES(user_id),
                       user_name = VALUES(user_name),
                       ip_address = VALUES(ip_address),
                       status = VALUES(status),
                       last_activity = VALUES(last_activity),
                       connection_time = CASE WHEN VALUES(status) = 'connected' THEN VALUES(connection_time) ELSE connection_time END,
                       disconnect_time = CASE WHEN VALUES(status) = 'disconnected' THEN VALUES(last_activity) ELSE disconnect_time END,
                       client_info = VALUES(client_info)""",
                    (client_id, user_id, user_name, ip_address, status, now,
                     now if status == "connected" else None,
                     json.dumps(client_info) if client_info else None)
                )
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"更新客户端状态失败: {e}")
            return False

    def get_online_clients(self) -> List[dict]:
        """获取在线客户端"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM client_status WHERE status != 'disconnected'")
                clients = []
                for r in cursor.fetchall():
                    clients.append({
                        "client_id": r[0],
                        "user_id": r[1],
                        "user_name": r[2],
                        "ip_address": r[3],
                        "status": r[4],
                        "last_activity": r[5].isoformat() if r[5] else None,
                        "connection_time": r[6].isoformat() if r[6] else None
                    })
                return clients
        except Exception as e:
            self.logger.error(f"获取在线客户端失败: {e}")
            return []

    # ==================== 监控文字管理 ====================

    def add_monitor_text(self, text_content: str, match_type: str = "contains", created_by: str = None, priority: int = 0, description: str = None, alert_sound: str = None) -> Optional[str]:
        """添加监控规则"""
        try:
            text_id = generate_id()
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """INSERT INTO monitor_texts (text_id, text_content, match_type, created_by, priority, description, alert_sound)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                    (text_id, text_content, match_type, created_by, priority, description, alert_sound)
                )
                conn.commit()
                return text_id
        except Exception as e:
            self.logger.error(f"添加监控文字失败: {e}")
            return None

    def get_monitor_texts(self, enabled_only: bool = True) -> List[dict]:
        """获取监控文字列表"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                query = "SELECT * FROM monitor_texts"
                if enabled_only:
                    query += " WHERE is_enabled = TRUE"
                query += " ORDER BY priority DESC"
                cursor.execute(query)
                texts = []
                for r in cursor.fetchall():
                    texts.append({
                        "text_id": r[0],
                        "text_content": r[1],
                        "match_type": r[2],
                        "is_enabled": bool(r[3]),
                        "alert_sound": r[4],
                        "created_by": r[5],
                        "priority": r[6],
                        "description": r[7]
                    })
                return texts
        except Exception as e:
            self.logger.error(f"获取监控文字失败: {e}")
            return []

    def remove_monitor_text(self, text_id: str) -> bool:
        """删除监控规则"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM monitor_texts WHERE text_id = %s", (text_id,))
                conn.commit()
                return cursor.rowcount > 0
        except Exception as e:
            self.logger.error(f"删除模式失败: {e}")
            return False

    def update_monitor_text(self, text_id: str, text_content: str = None, match_type: str = None,
                            is_enabled: bool = None, priority: int = None, description: str = None,
                            alert_sound: str = None) -> bool:
        """更新监控规则"""
        try:
            updates = []
            params = []
            if text_content is not None:
                updates.append("text_content = %s")
                params.append(text_content)
            if match_type is not None:
                updates.append("match_type = %s")
                params.append(match_type)
            if is_enabled is not None:
                updates.append("is_enabled = %s")
                params.append(is_enabled)
            if priority is not None:
                updates.append("priority = %s")
                params.append(priority)
            if description is not None:
                updates.append("description = %s")
                params.append(description)
            if alert_sound is not None:
                updates.append("alert_sound = %s")
                params.append(alert_sound)

            if not updates:
                return True

            params.append(text_id)
            query = f"UPDATE monitor_texts SET {', '.join(updates)} WHERE text_id = %s"

            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(query, tuple(params))
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"更新监控文字失败: {e}")
            return False

    # ==================== 记录保存 ====================

    def save_match_record(self, event: MatchEvent) -> Optional[str]:
        """保存匹配记录"""
        try:
            record_id = generate_id()
            user_id = getattr(event, 'user_id', None)

            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """INSERT INTO match_records (record_id, user_id, user_name, matched_text, original_text, match_type, timestamp, screenshot_thumbnail, client_id, ip_address)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (record_id, user_id, event.user_name, event.matched_text, event.original_text,
                     event.match_type, event.timestamp, event.screenshot_data, event.client_id, "unknown")
                )
                conn.commit()
                return record_id
        except Exception as e:
            self.logger.error(f"保存历史记录失败: {e}")
            return None

    def search_records(self, user_name: str = None, match_type: str = None, limit: int = 100) -> List[dict]:
        """搜索历史记录"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                query = "SELECT * FROM match_records WHERE 1=1"
                params = []
                if user_name:
                    query += " AND user_name = %s"
                    params.append(user_name)
                if match_type:
                    query += " AND match_type = %s"
                    params.append(match_type)
                query += " ORDER BY timestamp DESC LIMIT %s"
                params.append(limit)

                cursor.execute(query, tuple(params))
                records = []
                for r in cursor.fetchall():
                    records.append({
                        "record_id": r[0],
                        "user_id": r[1],
                        "user_name": r[2],
                        "matched_text": r[3],
                        "match_type": r[5],
                        "timestamp": r[6],
                        "client_id": r[9]
                    })
                return records
        except Exception as e:
            self.logger.error(f"搜索记录失败: {e}")
            return []
