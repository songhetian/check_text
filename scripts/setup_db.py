import json
import os
import pymysql
import sys

def setup_database():
    """自动化初始化MySQL数据库"""
    config_path = os.path.join(os.path.dirname(__file__), '..', 'config', 'database.json')
    sql_path = os.path.join(os.path.dirname(__file__), '..', 'scripts', 'init_db.sql')

    if not os.path.exists(config_path):
        print(f"错误: 找不到配置文件 {config_path}")
        return

    if not os.path.exists(sql_path):
        print(f"错误: 找不到SQL初始化文件 {sql_path}")
        return

    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            db_config = json.load(f)

        print(f"正尝试连接到 {db_config['host']}:{db_config['port']}...")

        # 连接MySQL（不指定数据库）
        conn = pymysql.connect(
            host=db_config['host'],
            port=db_config['port'],
            user=db_config['user'],
            password=db_config['password'],
            charset='utf8mb4',
            client_flag=pymysql.constants.CLIENT.MULTI_STATEMENTS
        )

        with conn.cursor() as cursor:
            print(f"读取初始化脚本 {sql_path}...")
            with open(sql_path, 'r', encoding='utf-8') as f:
                sql_script = f.read()

            print("正在执行初始化SQL...")
            # 过滤掉脚本中的 markdown 遗留或其他非SQL内容（如果有）
            sql_commands = sql_script.split(';')

            for command in sql_commands:
                # 移除行首尾空格
                cmd = command.strip()
                if not cmd:
                    continue

                # 简单的注释过滤：如果指令全是注释则跳过
                lines = [line.strip() for line in cmd.split('\n') if line.strip() and not line.strip().startswith('--')]
                if not lines:
                    continue

                # 重新组合指令内容
                clean_cmd = ' '.join(lines)
                try:
                    cursor.execute(clean_cmd)
                except Exception as e:
                    print(f"警告: 执行指令失败: {cmd[:50]}... \n原因: {e}")

            conn.commit()
            print("数据库安装成功！")

    except Exception as e:
        print(f"安装失败: {e}")
    finally:
        if 'conn' in locals():
            conn.close()

if __name__ == "__main__":
    setup_database()
