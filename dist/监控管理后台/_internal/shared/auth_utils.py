import hashlib
import os

def hash_password(password: str, salt: str = None) -> str:
    """对密码进行加盐哈希"""
    if salt is None:
        salt = os.urandom(16).hex()

    # 简单的加盐哈希：sha256(password + salt)
    hash_obj = hashlib.sha256((password + salt).encode('utf-8'))
    return f"{salt}:{hash_obj.hexdigest()}"

def verify_password(password: str, hashed_password: str) -> bool:
    """验证密码是否匹配"""
    try:
        if ':' not in hashed_password:
            return False

        salt, original_hash = hashed_password.split(':')
        new_hash = hashlib.sha256((password + salt).encode('utf-8')).hexdigest()
        return new_hash == original_hash
    except Exception:
        return False

if __name__ == "__main__":
    # 生成 admin 123456 的哈希值用于初始化脚本
    print(f"admin 123456 hash: {hash_password('123456', salt='static_salt_for_init')}")
