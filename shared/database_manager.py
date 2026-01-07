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
import shutil
import os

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
            self.logger.error(
                "MySQL 驱动 (pymysql/mysqlclient) 未安装，无法启动数据库管理模块。"
            )
            raise ImportError(
                "MySQL driver is required. Please install pymysql or mysqlclient."
            )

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

            # 这里我们顺便检查并创建 sound_files 表，确保功能立即可用
            with self._get_connection() as conn:
                cursor = conn.cursor()
                # 1. 部门表
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS departments (
                        dept_id VARCHAR(50) PRIMARY KEY,
                        dept_name VARCHAR(100) NOT NULL UNIQUE,
                        parent_id VARCHAR(50),
                        manager_id VARCHAR(50),
                        description TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        FOREIGN KEY (parent_id) REFERENCES departments(dept_id) ON DELETE SET NULL
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
                """
                )
                # 2. 检查 users 表并添加缺失列
                cursor.execute("SHOW COLUMNS FROM users LIKE 'dept_id'")
                if not cursor.fetchone():
                    cursor.execute(
                        "ALTER TABLE users ADD COLUMN dept_id VARCHAR(50) AFTER display_name"
                    )
                    # 不需要手动添加外键约束，因为 init_db.sql 会由用户手动导入或者我们在代码中尽可能保持简洁
                    # 但为了保险，我们可以执行一下
                    try:
                        cursor.execute(
                            "ALTER TABLE users ADD CONSTRAINT fk_user_dept FOREIGN KEY (dept_id) REFERENCES departments(dept_id) ON DELETE SET NULL"
                        )
                    except:
                        pass

                cursor.execute("SHOW COLUMNS FROM users LIKE 'allowed_depts'")
                if not cursor.fetchone():
                    cursor.execute(
                        "ALTER TABLE users ADD COLUMN allowed_depts JSON AFTER dept_id"
                    )

                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS sound_files (
                        sound_id VARCHAR(50) PRIMARY KEY,
                        sound_name VARCHAR(100) NOT NULL,
                        file_path TEXT NOT NULL,
                        is_default BOOLEAN DEFAULT FALSE,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
                """
                )

                # 初始化默认部门
                cursor.execute("SELECT COUNT(*) FROM departments")
                if cursor.fetchone()[0] == 0:
                    cursor.execute(
                        "INSERT INTO departments (dept_id, dept_name, description) VALUES ('dept_001', '默认部门', '系统初始部门')"
                    )

                conn.commit()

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
                    (user_name,),
                )
                result = cursor.fetchone()

                if result:
                    u_id, u_name, p_hash, role, active = result
                    if not active:
                        self.logger.warning(f"用户 {user_name} 已停用")
                        return {"error": "account_deactivated"}

                    if verify_password(password, p_hash):
                        # 获取用户允许访问的部门
                        cursor.execute(
                            "SELECT dept_id, allowed_depts FROM users WHERE user_id = %s",
                            (u_id,),
                        )
                        dept_res = cursor.fetchone()

                        return {
                            "user_id": u_id,
                            "user_name": u_name,
                            "role": role,
                            "dept_id": dept_res[0] if dept_res else None,
                            "allowed_depts": (
                                json.loads(dept_res[1])
                                if dept_res and dept_res[1]
                                else None
                            ),
                        }
                return None
        except Exception as e:
            self.logger.error(f"登录验证失败: {e}")
            return None

    def add_user(
        self,
        user_name: str,
        password_hash: str,
        role: str = "user",
        display_name: str = None,
        dept_id: str = None,
        allowed_depts: list = None,
    ) -> bool:
        """添加新用户"""
        try:
            # 验证部门要求
            if role == "user" and not dept_id:
                self.logger.error("普通用户必须指定所属部门")
                return False

            if (
                role in ["dept_admin", "admin"]
                and role != "admin"
                and not allowed_depts
            ):
                self.logger.error("部门管理员必须指定可查看部门")
                return False

            # 验证部门ID有效性
            if dept_id:
                with self._get_connection() as conn:
                    cursor = conn.cursor()
                    cursor.execute(
                        "SELECT dept_id FROM departments WHERE dept_id = %s", (dept_id,)
                    )
                    if not cursor.fetchone():
                        self.logger.error(f"无效的部门ID: {dept_id}")
                        return False

            # 验证 allowed_depts 中的部门ID有效性
            if allowed_depts:
                with self._get_connection() as conn:
                    cursor = conn.cursor()
                    format_strings = ",".join(["%s"] * len(allowed_depts))
                    cursor.execute(
                        f"SELECT dept_id FROM departments WHERE dept_id IN ({format_strings})",
                        tuple(allowed_depts),
                    )
                    valid_depts = [row[0] for row in cursor.fetchall()]
                    if len(valid_depts) != len(allowed_depts):
                        invalid_depts = set(allowed_depts) - set(valid_depts)
                        self.logger.error(f"无效的部门ID: {invalid_depts}")
                        return False

            user_id = generate_id()
            a_depts = json.dumps(allowed_depts) if allowed_depts else None
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """INSERT INTO users (user_id, user_name, password_hash, role, display_name, dept_id, allowed_depts)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                    (
                        user_id,
                        user_name,
                        password_hash,
                        role,
                        display_name,
                        dept_id,
                        a_depts,
                    ),
                )
                conn.commit()
                self.logger.info(f"成功添加用户: {user_name} (角色: {role})")
                return True
        except Exception as e:
            self.logger.error(f"添加用户失败: {e}")
            return False

    def get_user_by_name(self, user_name: str) -> Optional[dict]:
        """根据用户名获取用户信息"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT user_id, user_name, role, display_name, dept_id, allowed_depts, last_login, preferences FROM users WHERE user_name = %s",
                    (user_name,),
                )
                result = cursor.fetchone()

                if result:
                    (
                        user_id,
                        user_name,
                        role,
                        display_name,
                        dept_id,
                        allowed_depts_json,
                        last_login,
                        preferences_json,
                    ) = result
                    allowed_depts = (
                        json.loads(allowed_depts_json) if allowed_depts_json else None
                    )
                    preferences = (
                        json.loads(preferences_json) if preferences_json else {}
                    )

                    return {
                        "user_id": user_id,
                        "user_name": user_name,
                        "role": role,
                        "display_name": display_name,
                        "dept_id": dept_id,
                        "allowed_depts": allowed_depts,
                        "last_login": last_login,
                        "preferences": preferences,
                    }
            return None
        except Exception as e:
            self.logger.error(f"获取用户信息失败: {e}")
            return None

    def update_user_login(self, user_name: str) -> bool:
        """更新用户登录时间"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "UPDATE users SET last_login = %s WHERE user_name = %s",
                    (datetime.now(), user_name),
                )
                conn.commit()
                return cursor.rowcount > 0
        except Exception as e:
            self.logger.error(f"更新用户登录时间失败: {e}")
            return False

    def get_user_dept_id(self, user_name: str) -> Optional[str]:
        """获取用户的部门ID"""
        conn = self._get_connection()
        cwd = conn.cursor()
        try:
            cwd.execute("SELECT dept_id FROM users WHERE user_name = %s", (user_name,))
            result = cwd.fetchone()
            return result[0] if result else None
        except Exception as e:
            self.logger.error(f"获取用户部门ID失败: {e}")
            return None
        finally:
            cwd.close()
            conn.close()

    def update_user(self, user_id: str, **kwargs) -> bool:
        """更新用户信息"""
        try:
            fields = []
            params = []
            for k, v in kwargs.items():
                if k == "allowed_depts" and v is not None:
                    fields.append(f"{k} = %s")
                    params.append(json.dumps(v))
                else:
                    fields.append(f"{k} = %s")
                    params.append(v)

            if not fields:
                return True

            params.append(user_id)
            query = f"UPDATE users SET {', '.join(fields)} WHERE user_id = %s"

            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(query, tuple(params))
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"更新用户失败: {e}")
            return False

    def delete_users_batch(self, user_ids: List[str]) -> int:
        """批量删除用户"""
        if not user_ids:
            return 0
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                format_strings = ",".join(["%s"] * len(user_ids))
                cursor.execute(
                    f"DELETE FROM users WHERE user_id IN ({format_strings})",
                    tuple(user_ids),
                )
                conn.commit()
                return cursor.rowcount
        except Exception as e:
            self.logger.error(f"批量删除用户失败: {e}")
            return 0

    def get_users_list(
        self,
        admin_role: str = "admin",
        allowed_depts: list = None,
        search_name: str = None,
        dept_id: str = None,
        role: str = None,
        status: bool = None,
        page: int = 1,
        page_size: int = 20,
    ) -> List[dict]:
        """获取用户列表 (支持过滤、分页和排序)"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                query = """
                    SELECT u.user_id, u.user_name, u.role, u.display_name, u.is_active, u.created_at, u.dept_id, d.dept_name, u.allowed_depts
                    FROM users u
                    LEFT JOIN departments d ON u.dept_id = d.dept_id
                """
                where_clauses = []
                params = []

                # 权限过滤
                if admin_role != "admin" and allowed_depts:
                    format_strings = ",".join(["%s"] * len(allowed_depts))
                    where_clauses.append(f"u.dept_id IN ({format_strings})")
                    params.extend(allowed_depts)
                elif admin_role != "admin":
                    where_clauses.append("u.role != 'admin'")

                # 搜索过滤
                if search_name:
                    where_clauses.append(
                        "(u.user_name LIKE %s OR u.display_name LIKE %s)"
                    )
                    params.extend([f"%{search_name}%", f"%{search_name}%"])
                if dept_id:
                    where_clauses.append("u.dept_id = %s")
                    params.append(dept_id)
                if role:
                    where_clauses.append("u.role = %s")
                    params.append(role)
                if status is not None:
                    where_clauses.append("u.is_active = %s")
                    params.append(status)

                if where_clauses:
                    query += " WHERE " + " AND ".join(where_clauses)

                query += " ORDER BY u.created_at ASC"

                # 分页
                offset = (page - 1) * page_size
                query += " LIMIT %s OFFSET %s"
                params.extend([page_size, offset])

                cursor.execute(query, tuple(params))
                users = []
                for row in cursor.fetchall():
                    users.append(
                        {
                            "user_id": row[0],
                            "user_name": row[1],
                            "role": row[2],
                            "display_name": row[3],
                            "is_active": bool(row[4]),
                            "created_at": row[5],
                            "dept_id": row[6],
                            "dept_name": row[7] or "未分配",
                            "allowed_depts": json.loads(row[8]) if row[8] else [],
                        }
                    )
                return users
        except Exception as e:
            self.logger.error(f"获取用户列表失败: {e}")
            return []

    def get_users_count(
        self,
        admin_role: str = "admin",
        allowed_depts: list = None,
        search_name: str = None,
        dept_id: str = None,
        role: str = None,
        status: bool = None,
    ) -> int:
        """获取符合条件的用户总数"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                query = "SELECT COUNT(*) FROM users u"
                where_clauses = []
                params = []

                if admin_role != "admin" and allowed_depts:
                    format_strings = ",".join(["%s"] * len(allowed_depts))
                    where_clauses.append(f"u.dept_id IN ({format_strings})")
                    params.extend(allowed_depts)
                elif admin_role != "admin":
                    where_clauses.append("u.role != 'admin'")

                if search_name:
                    where_clauses.append(
                        "(u.user_name LIKE %s OR u.display_name LIKE %s)"
                    )
                    params.extend([f"%{search_name}%", f"%{search_name}%"])
                if dept_id:
                    where_clauses.append("u.dept_id = %s")
                    params.append(dept_id)
                if role:
                    where_clauses.append("u.role = %s")
                    params.append(role)
                if status is not None:
                    where_clauses.append("u.is_active = %s")
                    params.append(status)

                if where_clauses:
                    query += " WHERE " + " AND ".join(where_clauses)

                cursor.execute(query, tuple(params))
                return cursor.fetchone()[0]
        except Exception as e:
            self.logger.error(f"获取用户总数失败: {e}")
            return 0

    def can_admin_manage_user(
        self, admin_role: str, admin_allowed_depts: list, target_user_dept_id: str
    ) -> bool:
        """
        检查管理员是否有权限管理特定用户

        Args:
            admin_role: 管理员角色
            admin_allowed_depts: 管理员可查看的部门列表
            target_user_dept_id: 目标用户的部门ID

        Returns:
            bool: 是否有权限
        """
        # 超级管理员可以管理所有人
        if admin_role == "admin":
            return True

        # 部门管理员只能管理其 allowed_depts 中的用户
        if admin_role == "dept_admin" and admin_allowed_depts:
            return target_user_dept_id in admin_allowed_depts

        return False

    def validate_admin_operation(
        self, current_admin_role: str, target_role: str
    ) -> tuple[bool, str]:
        """
        验证管理员操作的合法性

        Args:
            current_admin_role: 当前管理员的角色
            target_role: 要创建/修改的目标用户角色

        Returns:
            tuple: (是否合法, 错误消息)
        """
        # 只有超级管理员可以创建或修改管理员账号
        if target_role in ["admin", "dept_admin"] and current_admin_role != "admin":
            return False, "只有超级管理员可以创建或修改管理员账号"

        return True, ""

    # ==================== 部门管理 ====================

    def get_departments(self) -> List[dict]:
        """获取所有部门"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM departments ORDER BY created_at ASC")
                depts = []
                for r in cursor.fetchall():
                    depts.append(
                        {
                            "dept_id": r[0],
                            "dept_name": r[1],
                            "parent_id": r[2],
                            "manager_id": r[3],
                            "description": r[4],
                            "created_at": r[5],
                        }
                    )
                return depts
        except Exception as e:
            self.logger.error(f"获取部门列表失败: {e}")
            return []

    def add_department(
        self, name: str, parent_id: str = None, description: str = None
    ) -> Optional[str]:
        """添加部门"""
        try:
            dept_id = generate_id()
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "INSERT INTO departments (dept_id, dept_name, parent_id, description) VALUES (%s, %s, %s, %s)",
                    (dept_id, name, parent_id, description),
                )
                conn.commit()
                return dept_id
        except Exception as e:
            self.logger.error(f"添加部门失败: {e}")
            return None

    def update_department(self, dept_id: str, **kwargs) -> bool:
        """更新部门信息"""
        try:
            fields = [f"{k} = %s" for k in kwargs.keys()]
            if not fields:
                return True
            params = list(kwargs.values()) + [dept_id]
            query = f"UPDATE departments SET {', '.join(fields)} WHERE dept_id = %s"
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(query, tuple(params))
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"更新部门失败: {e}")
            return False

    def delete_department(self, dept_id: str) -> bool:
        """删除部门"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                # 检查是否有子部门
                cursor.execute(
                    "SELECT COUNT(*) FROM departments WHERE parent_id = %s", (dept_id,)
                )
                if cursor.fetchone()[0] > 0:
                    raise ValueError("无法删除包含子部门的部门")

                cursor.execute("DELETE FROM departments WHERE dept_id = %s", (dept_id,))
                conn.commit()
                return cursor.rowcount > 0
        except Exception as e:
            self.logger.error(f"删除部门失败: {e}")
            return False

    # ==================== 配置管理 ====================

    def save_config(
        self,
        config_key: str,
        config_value: dict,
        config_type: str = "system",
        description: str = None,
    ) -> bool:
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
                    (config_key, json.dumps(config_value), config_type, description),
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
                cursor.execute(
                    "SELECT config_value FROM system_config WHERE config_key = %s",
                    (config_key,),
                )
                result = cursor.fetchone()
                return json.loads(result[0]) if result else None
        except Exception as e:
            self.logger.error(f"加载配置失败: {e}")
            return None

    # ==================== 客户端状态 ====================

    def update_client_status(
        self,
        client_id: str,
        user_id: str,
        user_name: str,
        ip_address: str,
        status: str,
        client_info: dict = None,
    ) -> bool:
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
                    (
                        client_id,
                        user_id,
                        user_name,
                        ip_address,
                        status,
                        now,
                        now if status == "connected" else None,
                        json.dumps(client_info) if client_info else None,
                    ),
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
                cursor.execute(
                    "SELECT * FROM client_status WHERE status != 'disconnected'"
                )
                clients = []
                for r in cursor.fetchall():
                    clients.append(
                        {
                            "client_id": r[0],
                            "user_id": r[1],
                            "user_name": r[2],
                            "ip_address": r[3],
                            "status": r[4],
                            "last_activity": r[5].isoformat() if r[5] else None,
                            "connection_time": r[6].isoformat() if r[6] else None,
                        }
                    )
                return clients
        except Exception as e:
            self.logger.error(f"获取在线客户端失败: {e}")
            return []

    # ==================== 监控文字管理 ====================

    def add_monitor_text(
        self,
        text_content: str,
        match_type: str = "contains",
        created_by: str = None,
        priority: int = 0,
        description: str = None,
        alert_sound: str = None,
    ) -> Optional[str]:
        """添加监控规则"""
        try:
            text_id = generate_id()
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """INSERT INTO monitor_texts (text_id, text_content, match_type, created_by, priority, description, alert_sound)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                    (
                        text_id,
                        text_content,
                        match_type,
                        created_by,
                        priority,
                        description,
                        alert_sound,
                    ),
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
                    texts.append(
                        {
                            "text_id": r[0],
                            "text_content": r[1],
                            "match_type": r[2],
                            "is_enabled": bool(r[3]),
                            "alert_sound": r[4],
                            "created_by": r[5],
                            "priority": r[6],
                            "description": r[7],
                        }
                    )
                return texts
        except Exception as e:
            self.logger.error(f"获取监控文字失败: {e}")
            return []

    def remove_monitor_text(self, text_id: str) -> bool:
        """删除监控规则"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM monitor_texts WHERE text_id = %s", (text_id,)
                )
                conn.commit()
                return cursor.rowcount > 0
        except Exception as e:
            self.logger.error(f"删除模式失败: {e}")
            return False

    def update_monitor_text(
        self,
        text_id: str,
        text_content: str = None,
        match_type: str = None,
        is_enabled: bool = None,
        priority: int = None,
        description: str = None,
        alert_sound: str = None,
    ) -> bool:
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

    # ==================== 提示音管理 ====================

    def get_sound_files(self, full_path: bool = True) -> List[dict]:
        """获取并返回所有提示音，默认补充服务器完整路径"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT sound_id, sound_name, file_path, is_default FROM sound_files ORDER BY created_at DESC"
                )
                sounds = []
                # 核心资源库目录 (位于服务器目录下)
                asset_dir = "server/assets/sounds"

                for r in cursor.fetchall():
                    path = r[2]
                    # 如果需要完整路径且是相对路径（且不是系统预设），则补充前缀
                    if (
                        full_path
                        and path
                        and not os.path.isabs(path)
                        and not path.startswith("sounds/")
                    ):
                        path = os.path.join(asset_dir, path)

                    sounds.append(
                        {
                            "sound_id": r[0],
                            "sound_name": r[1],
                            "file_path": path,
                            "raw_filename": r[2],
                            "is_default": bool(r[3]),
                        }
                    )
                return sounds
        except Exception as e:
            self.logger.error(f"获取提示音列表失败: {e}")
            return []

    def add_sound_file(
        self, sound_name: str, file_path: str, is_default: bool = False
    ) -> Optional[str]:
        """添加提示音文件，并将其复制到服务器资源目录以供下发"""
        try:
            # 1. 验证源文件
            if not os.path.exists(file_path):
                self.logger.error(f"源文件不存在: {file_path}")
                return None

            # 2. 准备资源存放目录
            asset_dir = Path("server/assets/sounds")
            asset_dir.mkdir(parents=True, exist_ok=True)

            # 3. 生成脱敏的唯一文件名
            import uuid

            ext = os.path.splitext(file_path)[1]
            # 使用 UUID 避免文件名冲突
            target_filename = f"sound_{uuid.uuid4().hex}{ext or '.wav'}"
            target_path = asset_dir / target_filename

            # 4. 物理复制文件
            shutil.copy2(file_path, target_path)

            # 5. 记录到数据库
            sound_id = generate_id()
            with self._get_connection() as conn:
                cursor = conn.cursor()
                # 如果设置为默认，先取消其他默认
                if is_default:
                    cursor.execute("UPDATE sound_files SET is_default = FALSE")

                cursor.execute(
                    "INSERT INTO sound_files (sound_id, sound_name, file_path, is_default) VALUES (%s, %s, %s, %s)",
                    (sound_id, sound_name, target_filename, is_default),
                )
                conn.commit()
                return sound_id
        except Exception as e:
            self.logger.error(f"添加提示音失败: {e}")
            return None

    def delete_sound_file(self, sound_id: str) -> bool:
        """删除提示音文件"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM sound_files WHERE sound_id = %s", (sound_id,)
                )
                conn.commit()
                return cursor.rowcount > 0
        except Exception as e:
            self.logger.error(f"删除提示音失败: {e}")
            return False

    def set_default_sound(self, sound_id: str) -> bool:
        """设置默认提示音"""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("UPDATE sound_files SET is_default = FALSE")
                cursor.execute(
                    "UPDATE sound_files SET is_default = TRUE WHERE sound_id = %s",
                    (sound_id,),
                )
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"设置默认提示音失败: {e}")
            return False

    # ==================== 记录保存 ====================

    def save_match_record(self, event: MatchEvent) -> Optional[str]:
        """保存匹配记录"""
        try:
            record_id = generate_id()
            user_id = getattr(event, "user_id", None)

            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """INSERT INTO match_records (record_id, user_id, user_name, matched_text, original_text, match_type, timestamp, screenshot_thumbnail, client_id, ip_address)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        record_id,
                        user_id,
                        event.user_name,
                        event.matched_text,
                        event.original_text,
                        event.match_type,
                        event.timestamp,
                        event.screenshot_data,
                        event.client_id,
                        "unknown",
                    ),
                )
                conn.commit()
                return record_id
        except Exception as e:
            self.logger.error(f"保存历史记录失败: {e}")
            return None

    def search_records(
        self, user_name: str = None, match_type: str = None, limit: int = 100
    ) -> List[dict]:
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
                    records.append(
                        {
                            "record_id": r[0],
                            "user_id": r[1],
                            "user_name": r[2],
                            "matched_text": r[3],
                            "match_type": r[5],
                            "timestamp": r[6],
                            "client_id": r[9],
                        }
                    )
                return records
        except Exception as e:
            self.logger.error(f"搜索记录失败: {e}")
            return []
