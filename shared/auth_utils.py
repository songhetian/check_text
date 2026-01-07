import hashlib
import os


def hash_password(password: str, salt: str = None) -> str:
    """对密码进行加盐哈希"""
    if salt is None:
        salt = os.urandom(16).hex()

    # 简单的加盐哈希：sha256(password + salt)
    hash_obj = hashlib.sha256((password + salt).encode("utf-8"))
    return f"{salt}:{hash_obj.hexdigest()}"


def verify_password(password: str, hashed_password: str) -> bool:
    """验证密码是否匹配"""
    try:
        if ":" not in hashed_password:
            return False

        salt, original_hash = hashed_password.split(":")
        new_hash = hashlib.sha256((password + salt).encode("utf-8")).hexdigest()
        return new_hash == original_hash
    except Exception:
        return False


def validate_login_type(user_role: str, login_context: str) -> tuple[bool, str]:
    """
    验证用户角色是否匹配登录上下文

    Args:
        user_role: 用户角色 ('admin', 'dept_admin', 'user')
        login_context: 登录上下文 ('server' 或 'client')

    Returns:
        tuple: (是否允许登录, 错误消息)
    """
    # 管理员角色只能登录服务端
    if user_role in ["admin", "dept_admin"] and login_context != "server":
        return False, "管理员账号只能登录服务端管理后台"

    # 普通用户只能登录客户端
    if user_role == "user" and login_context != "client":
        return False, "普通用户账号只能登录客户端"

    # 只有普通用户可以登录客户端
    if login_context == "client" and user_role != "user":
        return False, "只有普通用户账号才能登录客户端"

    return True, ""


if __name__ == "__main__":
    # 生成 admin 123456 的哈希值用于初始化脚本
    print(f"admin 123456 hash: {hash_password('123456', salt='static_salt_for_init')}")
