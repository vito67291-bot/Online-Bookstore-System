"""Integration test using a temporary MySQL instance, never the user's existing service."""
import json, os, pathlib, secrets, shutil, socket, subprocess, sys, tempfile, time
import site
site.addsitedir(str(Path_for_deps := pathlib.Path(__file__).resolve().parent/".venv/Lib/site-packages"))
import pymysql
P=pathlib.Path(__file__).resolve().parent
MYSQL=pathlib.Path(r'E:\MySQL\MySQL Server 8.0\bin\mysqld.exe')
if not MYSQL.exists(): raise SystemExit("MySQL binary unavailable")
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
        # Capture genuine UI screenshots from the isolated instance before automated tests.
        import threading, html
        from werkzeug.serving import make_server
        from playwright.sync_api import sync_playwright
        evidence=P/'报告截图';evidence.mkdir(exist_ok=True)
        server=make_server('127.0.0.1',0,web.app,threaded=True)
        th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
        base_url='http://127.0.0.1:'+str(server.server_port)
        def shot(page,name):
            page.screenshot(path=str(evidence/name),animations='disabled')
            print('SCREENSHOT',name,flush=True)
        def esc(value):return html.escape(str(value))
        def query_evidence(page,filename,title,queries):
            sections=[]
            with root() as conn:
                with conn.cursor() as c:
                    c.execute('USE coursework_bookstore')
                    for q in queries:
                        c.execute(q); rows=c.fetchall(); names=[d[0] for d in c.description]
                        section='<section><p><code>'+esc(q)+'</code></p><table><thead><tr>'+''.join('<th>'+esc(n)+'</th>' for n in names)+'</tr></thead><tbody>'
                        section+=''.join('<tr>'+''.join('<td>'+esc(v)+'</td>' for v in row)+'</tr>' for row in rows)
                        section+='</tbody></table><small>'+str(len(rows))+' row(s) returned</small></section>'
                        sections.append(section)
            page.set_content('<html lang="zh-CN"><meta charset="utf-8"><style>body{font-family:Microsoft YaHei,Arial,sans-serif;background:#f8fafc;color:#182c3a;padding:22px}h2{font-size:24px;margin:0 0 6px}p{margin:8px 0}small{color:#586b7c}section{background:white;border:1px solid #cbd5df;border-radius:9px;padding:12px;margin:12px 0}code{white-space:normal;color:#205c76;font-size:15px}table{border-collapse:collapse;width:100%;font-size:15px}th,td{border:1px solid #d8e1e8;padding:7px 9px;text-align:left}th{background:#e9f0f5;font-weight:600}</style><h2>'+esc(title)+'</h2><small>本机 MySQL 8.0.46 · 独立临时测试库 · 实际 SQL 返回记录（非数据库客户端界面）</small>'+''.join(sections)+'</html>')
            page.screenshot(path=str(evidence/filename),full_page=True,animations='disabled')
            print('SCREENSHOT',filename,flush=True)
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe',headless=True,args=['--disable-extensions'])
                page=browser.new_page(viewport={'width':1280,'height':850},device_scale_factor=1)
                page.goto(base_url);page.get_by_text('数据库系统基础',exact=True).wait_for()
                shot(page,'01-书籍商城.png')
                page.goto(base_url+'/register');page.locator('input[name=username]').fill('report_demo');page.locator('input[name=password]').fill('ReportDemo#2026');page.get_by_role('button',name='注册',exact=True).click()
                page.locator('input[name=username]').fill('report_demo');page.locator('input[name=password]').fill('ReportDemo#2026');page.get_by_role('button',name='登录',exact=True).click()
                page.locator('article').filter(has_text='数据库系统基础').locator('input[name=quantity]').fill('2')
                page.locator('article').filter(has_text='数据库系统基础').get_by_role('button',name='加入购物车').click()
                page.locator('input[name=recipient]').fill('演示顾客');page.locator('input[name=address]').fill('课程测试地址（虚构）')
                shot(page,'02-购物车.png')
                page.get_by_role('button',name='提交模拟订单').click();page.get_by_text('模拟下单成功。').wait_for()
                shot(page,'03-订单列表.png')
                page.get_by_role('link',name='详情').click();shot(page,'04-订单详情.png')
                dbpage=browser.new_page(viewport={'width':1150,'height':800},device_scale_factor=1)
                query_evidence(dbpage,'05-数据库结构.png','数据库对象验证',["SELECT VERSION() AS mysql_version","SELECT TABLE_NAME,TABLE_TYPE FROM information_schema.TABLES WHERE TABLE_SCHEMA='coursework_bookstore' ORDER BY TABLE_TYPE,TABLE_NAME","SELECT ROUTINE_NAME,ROUTINE_TYPE FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA='coursework_bookstore'","SELECT TRIGGER_NAME,EVENT_MANIPULATION,EVENT_OBJECT_TABLE FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA='coursework_bookstore'"])
                query_evidence(dbpage,'06-下单数据库结果.png','订单事务：下单后实际数据',["SELECT id,status,total,total_quantity FROM v_order_summary","SELECT order_id,book_id,quantity,unit_price FROM order_items","SELECT id,title,stock FROM books WHERE id=1","SELECT book_id,old_stock,new_stock FROM inventory_log"])
                page.goto(base_url+'/orders');page.get_by_role('button',name='取消订单').click();page.get_by_text('已取消订单，并恢复库存。').wait_for()
                shot(page,'07-取消订单.png')
                query_evidence(dbpage,'08-取消数据库结果.png','取消事务：库存恢复及订单状态',["SELECT id,status,total,total_quantity FROM v_order_summary","SELECT id,title,stock FROM books WHERE id=1","SELECT book_id,old_stock,new_stock FROM inventory_log ORDER BY id"])
                page.get_by_role('button',name='退出').click()
                page.goto(base_url+'/login');page.locator('input[name=username]').fill('admin');page.locator('input[name=password]').fill('DemoAdmin#2026');page.get_by_role('button',name='登录',exact=True).click();page.goto(base_url+'/admin')
                page.get_by_text('书店管理后台').wait_for()
                shot(page,'09-管理员后台.png')
                page.get_by_role('heading',name='分类销售统计').scroll_into_view_if_needed()
                shot(page,'10-后台订单与库存流水.png')
                browser.close()
        finally:
            server.shutdown();server.server_close();th.join(timeout=10)
        # User-facing screenshots are recorded; reset only this isolated test database data,
        # so the independently maintained integration tests below still start with clean sample data.
        with root() as reset:
            with reset.cursor() as c:
                c.execute("USE coursework_bookstore")
                c.execute("DELETE FROM order_items")
                c.execute("DELETE FROM orders")
                c.execute("DELETE FROM cart_items")
                c.execute("DELETE FROM inventory_log")
                c.execute("DELETE FROM users WHERE username='report_demo'")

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
