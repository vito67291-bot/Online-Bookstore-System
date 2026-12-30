import getpass, json, secrets, os, sys
from pathlib import Path
import pymysql
from werkzeug.security import generate_password_hash
from local_config import save
ROOT=Path(__file__).resolve().parent
CONFIG=ROOT/'bookstore.local.json'
DB='coursework_bookstore'
APP_USER='bookstore_app_20261229'
def statements(path):
    delimiter=';'; buffer=[]
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if line.strip().upper().startswith('DELIMITER '):
            if ''.join(buffer).strip(): raise RuntimeError('SQL delimiter error')
            delimiter=line.strip().split(None,1)[1];continue
        if not line.strip() or line.lstrip().startswith('--'): continue
        buffer.append(line)
        if line.rstrip().endswith(delimiter):
            text='\n'.join(buffer).rstrip()[:-len(delimiter)].strip()
            if text: yield text
            buffer=[]
    if ''.join(buffer).strip(): raise RuntimeError('unfinished SQL')
def setup(host,port,root_user,root_password,admin_password):
    if CONFIG.exists(): raise RuntimeError('本地配置已存在；不会重复初始化。')
    conn=pymysql.connect(host=host,port=port,user=root_user,password=root_password,charset='utf8mb4',autocommit=True)
    try:
        with conn.cursor() as c:
            c.execute("SELECT SCHEMA_NAME FROM INFORMATION_SCHEMA.SCHEMATA WHERE SCHEMA_NAME=%s",(DB,))
            if c.fetchone(): raise RuntimeError('数据库 coursework_bookstore 已存在，为防止覆盖，初始化已停止。')
            c.execute("SELECT User FROM mysql.user WHERE User=%s AND Host='localhost'",(APP_USER,))
            if c.fetchone(): raise RuntimeError('专用数据库用户已存在，为防止覆盖，初始化已停止。')
            for f in ['schema.sql','seed.sql']:
                for stmt in statements(ROOT/f): c.execute(stmt)
            c.execute("INSERT INTO coursework_bookstore.users(username,password_hash,role) VALUES(%s,%s,'admin')",('admin',generate_password_hash(admin_password)))
            pw=secrets.token_urlsafe(32)
            c.execute("CREATE USER 'bookstore_app_20261229'@'localhost' IDENTIFIED BY %s",(pw,))
            c.execute("GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON coursework_bookstore.* TO 'bookstore_app_20261229'@'localhost'")
        config={'host':host,'port':port,'user':APP_USER,'password':pw,'secret_key':secrets.token_hex(32)}
        save(CONFIG,config)
    finally: conn.close()
if __name__=='__main__':
    print('首次初始化：创建独立数据库 coursework_bookstore，不覆盖现有库。')
    try:
        root_user=input('MySQL 管理员账号（默认 root）：').strip() or 'root'
        root_password=getpass.getpass('请输入你的 MySQL 密码（输入不显示，不保存）：')
        admin_password=getpass.getpass('请设置书店后台 admin 密码（至少8位）：')
        if len(admin_password)<8: raise ValueError('管理员密码至少8位。')
        setup('127.0.0.1',3306,root_user,root_password,admin_password)
        print('数据库初始化成功。管理员用户名 admin。可使用启动脚本进入系统。')
    except Exception as e:
        print('初始化失败：',str(e));sys.exit(1)
