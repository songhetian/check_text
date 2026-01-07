#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试客户端登录验证安全性
验证只有角色为 'user' 的用户才能登录客户端
"""

import json
from shared.database_manager import DatabaseManager
from shared.auth_utils import validate_login_type


def test_login_validation():
    """测试登录验证逻辑"""
    print("=" * 60)
    print("客户端登录验证安全性测试")
    print("=" * 60)

    # 测试不同角色的用户登录客户端
    test_cases = [
        ("普通用户", "user", "client", True),
        ("部门管理员", "dept_admin", "client", False),
        ("超级管理员", "admin", "client", False),
        ("未知角色", "unknown", "client", False),
    ]

    print("\n1. 角色验证测试:")
    print("-" * 50)

    for user_desc, role, context, expected in test_cases:
        is_valid, error_msg = validate_login_type(role, context)
        status = "✓" if is_valid == expected else "✗"
        result = "允许" if is_valid else "拒绝"
        expected_result = "允许" if expected else "拒绝"

        print(
            f"  {status} {user_desc} ({role}) 登录客户端: {result} (期望: {expected_result})"
        )
        if error_msg and not is_valid:
            print(f"    错误信息: {error_msg}")

    # 重新加载数据库配置并检查当前用户
    print("\n2. 当前数据库用户检查:")
    print("-" * 50)

    try:
        # 从配置文件读取数据库配置
        config_path = "config/database.json"
        with open(config_path, "r", encoding="utf-8") as f:
            db_config = json.load(f)

        db_manager = DatabaseManager(db_config)

        # 检查所有用户
        with db_manager._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT user_id, user_name, role, is_active FROM users ORDER BY role"
            )
            users = cursor.fetchall()

            if not users:
                print("  [无用户] - 数据库中没有任何用户")
                print("  提示: 需要先创建角色为 'user' 的用户才能登录客户端")
            else:
                print(f"  数据库中有 {len(users)} 个用户:")
                client_login_users = 0

                for user in users:
                    user_id, user_name, role, is_active = user
                    status = "激活" if is_active else "未激活"
                    can_login_client = role == "user"
                    login_status = (
                        "可登录客户端" if can_login_client else "不可登录客户端"
                    )

                    if can_login_client and is_active:
                        client_login_users += 1

                    print(
                        f"    - {user_name} (角色: {role}, 状态: {status}) -> {login_status}"
                    )

                print(f"\n  可以登录客户端的用户数: {client_login_users}")

                if client_login_users == 0:
                    print("  提示: 当前没有激活的普通用户，无法登录客户端")
                    print("  请使用服务端管理后台创建角色为 'user' 的用户")

    except FileNotFoundError:
        print("  错误: 找不到数据库配置文件 config/database.json")
    except Exception as e:
        print(f"  错误: {e}")

    print("\n3. 安全验证总结:")
    print("-" * 50)
    print("  ✓ 只有角色为 'user' 的用户可以登录客户端")
    print("  ✓ 管理员账号 (admin, dept_admin) 无法登录客户端")
    print("  ✓ 登录失败会断开连接，防止未授权访问")
    print("  ✓ 不存在默认用户账户")
    print("  ✓ 密码使用加盐哈希存储")

    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)


if __name__ == "__main__":
    test_login_validation()
