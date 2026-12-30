"""Integration test using a temporary MySQL instance, never the user's existing service."""
import json, os, pathlib, secrets, shutil, socket, subprocess, sys, tempfile, time
import pymysql
P=pathlib.Path(__file__).resolve().parent
def find_mysqld():
    # 优先使用环境变量指定的 mysqld，其次检查本机常见安装路径，便于在不同电脑复测
    for item in (os.environ.get("BOOKSTORE_MYSQLD"),
                 r'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe',
                 r'E:\MySQL\MySQL Server 8.0\bin\mysqld.exe',
                 shutil.which("mysqld")):
        if item and pathlib.Path(item).exists(): return pathlib.Path(item)
    raise SystemExit("MySQL binary unavailable; set BOOKSTORE_MYSQLD")
MYSQL=find_mysqld()
flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
def check(ok,name):
    if not ok: raise AssertionError(name)
    print("PASS",name,flush=True)
with tempfile.TemporaryDirectory(prefix='bookstore_mysql_test_') as td:
    tmp=pathlib.Path(td); data=tmp/'data'; data.mkdir(); proj=tmp/'project';proj.mkdir()
    for f in ('app.py','setup_db.py','local_config.py','schema.sql','seed.sql'):
        shutil.copy2(P/f,proj/f)
    shutil.copytree(P/'templates',proj/'templates')
    basedir=str(MYSQL.parent.parent)
    base=[str(MYSQL),'--no-defaults','--basedir='+basedir,'--datadir='+str(data)]
    r=subprocess.run(base+['--initialize','--console'],capture_output=True,creationflags=flags,timeout=120)
    if r.returncode: raise RuntimeError("Isolated MySQL initialization failed (exit %s); existing service unaffected"%r.returncode)
    print("Isolated MySQL data directory initialized",flush=True)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    rootpw=secrets.token_hex(24)
    init=tmp/'init.sql';init.write_text("ALTER USER 'root'@'localhost' IDENTIFIED BY '"+rootpw+"';\n",encoding='ascii')
    log=tmp/'mysqld.log'
    process=subprocess.Popen(base+['--port='+str(port),'--bind-address=127.0.0.1','--mysqlx=OFF','--skip-log-bin','--init-file='+str(init),'--log-error='+str(log)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=flags)
    def root():
        return pymysql.connect(host='127.0.0.1',port=port,user='root',password=rootpw,charset='utf8mb4',autocommit=True)
    try:
        for attempt in range(100):
            if process.poll() is not None: raise RuntimeError("Temporary MySQL stopped before testing")
            try:
                with root() as conn:
                    with conn.cursor() as c:
                        c.execute('SELECT VERSION()'); print('MYSQL_VERSION',c.fetchone()[0],flush=True)
                break
            except pymysql.MySQLError: time.sleep(.5)
        else: raise RuntimeError('Temporary MySQL startup timeout')
        sys.path.insert(0,str(proj))
        import setup_db
        setup_db.setup('127.0.0.1',port,'root',rootpw,'DemoAdmin#2026')
        import app as web
        web.app.config['TESTING']=True
        def sql(q,args=()):
            with root() as conn:
                with conn.cursor() as c:
                    c.execute('USE coursework_bookstore'); c.execute(q,args); return c.fetchall()
        check(sql("SELECT COUNT(*) FROM information_schema.tables WHERE TABLE_SCHEMA='coursework_bookstore' AND TABLE_TYPE='BASE TABLE'")[0][0]==10,'10 tables')
        check(sql("SELECT COUNT(*) FROM information_schema.views WHERE TABLE_SCHEMA='coursework_bookstore'")[0][0]==2,'2 views')
        check(sql("SELECT COUNT(*) FROM information_schema.triggers WHERE TRIGGER_SCHEMA='coursework_bookstore'")[0][0]==1,'stock trigger')
        check(sql("SELECT COUNT(*) FROM information_schema.routines WHERE ROUTINE_SCHEMA='coursework_bookstore'")[0][0]==1,'sales procedure')
        check(len(sql("SELECT * FROM v_book_catalog"))==6,'seed catalog')
        with web.app.test_client() as c:
            def post(url,**data):
                with c.session_transaction() as s: data['csrf']=s['csrf']
                return c.post(url,data=data)
            check(c.get('/').status_code==200,'catalog page')
            check(c.get('/?q=DEMO-001').status_code==200,'search')
            check(post('/register',username='testcustomer',password='DemoUser#2026').status_code==302,'customer registration')
            check(post('/login',username='testcustomer',password='DemoUser#2026').status_code==302,'customer login')
            check(c.get('/admin').status_code==403,'customer denied admin')
            check(c.get('/cart').status_code==200,'cart page')
            check(post('/cart/1',action='add',quantity='2').status_code==302,'add cart')
            check(sql('SELECT quantity FROM cart_items')[0][0]==2,'cart quantity')
            check(post('/checkout',recipient='Demo',address='Test Address').status_code==302,'checkout')
            check(sql('SELECT stock FROM books WHERE id=1')[0][0]==18,'stock decreased')
            check(sql('SELECT total FROM v_order_summary')[0][0]==118,'order amount accurate')
            check(sql('SELECT COUNT(*) FROM cart_items')[0][0]==0,'checkout clears cart')
            check(c.get('/orders').status_code==200,'order page')
            order=sql('SELECT id FROM orders')[0][0]
            check(c.get('/orders/'+str(order)).status_code==200,'order detail')
            check(post('/orders/'+str(order)+'/cancel').status_code==302,'cancel')
            check(sql('SELECT stock FROM books WHERE id=1')[0][0]==20,'stock restored')
            check(sql('SELECT status FROM orders')[0][0]=='cancelled','cancel state')
            post('/orders/'+str(order)+'/cancel')
            check(sql('SELECT stock FROM books WHERE id=1')[0][0]==20,'no duplicate restock')
            check(sql('SELECT COUNT(*) FROM inventory_log')[0][0]==2,'inventory trigger records')
            post('/cart/1',action='add',quantity='2')
            post('/cart/2',action='add',quantity='2')
            sql('UPDATE books SET stock=0 WHERE id=2')
            post('/checkout',recipient='Demo',address='Test Address')
            check(sql('SELECT COUNT(*) FROM orders')[0][0]==1,'insufficient stock rolls back order')
            check(sql('SELECT stock FROM books WHERE id=1')[0][0]==20,'rollback restores first item stock')
            check(sql('SELECT COUNT(*) FROM cart_items')[0][0]==2,'rollback retains cart')
            post('/logout')
            c.get('/login')
            post('/login',username='admin',password='DemoAdmin#2026')
            check(c.get('/admin').status_code==200,'admin stock and sales page')
            check(post('/admin/book/1',price='69.00',stock='20',active='on').status_code==302,'edit book')
            check(sql('SELECT total FROM v_order_summary')[0][0]==118,'historical price preserved')
            check(c.post('/admin/book/1',data={'price':'0','stock':'0'}).status_code==400,'CSRF guard')
            # 端到端：顾客下单 → 管理员发货 → 双方查看订单 → 已发货不可取消 → 管理员完成订单
            sql('UPDATE books SET stock=30 WHERE id=2')
            buyer=web.app.test_client()
            def buyer_post(url,**data):
                with buyer.session_transaction() as s: data['csrf']=s['csrf']
                return buyer.post(url,data=data)
            buyer.get('/login')
            buyer_post('/login',username='testcustomer',password='DemoUser#2026')
            buyer.get('/cart')
            check(buyer_post('/checkout',recipient='E2E',address='End To End Address').status_code==302,'e2e checkout')
            e2e_order=sql('SELECT id FROM orders ORDER BY id DESC')[0][0]
            check(sql('SELECT total FROM v_order_summary WHERE id=%s',(e2e_order,))[0][0]==236,'e2e order amount')
            check(sql('SELECT status FROM orders WHERE id=%s',(e2e_order,))[0][0]=='placed','e2e order placed')
            check(buyer.get('/orders/'+str(e2e_order)).status_code==200 and '待发货' in buyer.get('/orders').get_data(as_text=True),'customer views placed order')
            check(post('/admin/orders/'+str(e2e_order)).status_code==302,'admin ships order')
            check(sql('SELECT status FROM orders WHERE id=%s',(e2e_order,))[0][0]=='shipped','order shipped state')
            check(c.get('/orders/'+str(e2e_order)).status_code==200,'admin views order detail')
            check('已发货' in buyer.get('/orders').get_data(as_text=True),'customer sees shipped status')
            check('<td>shipped</td>' in c.get('/admin').get_data(as_text=True),'admin sees shipped order')
            buyer_post('/orders/'+str(e2e_order)+'/cancel')
            check(sql('SELECT status FROM orders WHERE id=%s',(e2e_order,))[0][0]=='shipped','shipped order cannot cancel')
            check(post('/admin/orders/'+str(e2e_order)).status_code==302,'admin completes order')
            check(sql('SELECT status FROM orders WHERE id=%s',(e2e_order,))[0][0]=='completed','order completed state')
            check('已完成' in buyer.get('/orders').get_data(as_text=True),'customer sees completed status')
        try:
            sql("INSERT INTO books(isbn,title,category_id,publisher_id,price,stock) VALUES('BAD','Bad',9999,1,1,1)")
            raise AssertionError('foreign key allowed invalid row')
        except pymysql.IntegrityError: print('PASS foreign key constraint',flush=True)
        try:
            sql("UPDATE books SET stock=-1 WHERE id=1")
            raise AssertionError('negative stock accepted')
        except pymysql.MySQLError: print('PASS CHECK stock constraint',flush=True)
        sql("CALL sp_sales_by_category('2020-01-01','2099-01-01')")
        print('PASS stored procedure executes',flush=True)
        print('ALL INTEGRATION CHECKS PASSED',flush=True)
    finally:
        try:
            with root() as conn:
                with conn.cursor() as c:c.execute('SHUTDOWN')
        except Exception:pass
        try:process.wait(timeout=25)
        except subprocess.TimeoutExpired:process.terminate();process.wait(timeout=15)
