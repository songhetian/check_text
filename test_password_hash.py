import hashlib

def hash_password(password: str, salt: str = None):
    """对密码进行加盐哈希"""
    if salt is None:
        import os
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

# 测试数据库中的哈希值
db_hash = "8e6c7c0b8f9e6d4c:dcef5c2f89a344fd167251d2d5a0a24492f0417329440621f62c51fb93908b3a"
print(f"数据库中的哈希值: {db_hash}")
print(f"验证 '123456': {verify_password('123456', db_hash)}")
print(f"验证 'admin': {verify_password('admin', db_hash)}")

# 生成正确的哈希值
correct_hash = hash_password('123456', '8e6c7c0b8f9e6d4c')
print(f"\n正确的哈希值: {correct_hash}")
print(f"验证 '123456': {verify_password('123456', correct_hash)}")