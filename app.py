import os, secrets, getpass, sys, json
from pathlib import Path
from functools import wraps
from decimal import Decimal, InvalidOperation
from flask import Flask, request, session, redirect, url_for, flash, render_template, abort, g
from werkzeug.security import generate_password_hash, check_password_hash
import pymysql
from pymysql.cursors import DictCursor

CONFIG_PATH=Path(__file__).with_name("bookstore.local.json")
from local_config import load
LOCAL=load(CONFIG_PATH)
app = Flask(__name__)
app.secret_key = os.environ.get("BOOKSTORE_SECRET") or LOCAL.get("secret_key") or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

def db():
    if "conn" not in g:
        g.conn = pymysql.connect(host=os.environ.get("MYSQL_HOST",LOCAL.get("host","127.0.0.1")),
             port=int(os.environ.get("MYSQL_PORT",str(LOCAL.get("port",3306)))), user=os.environ.get("MYSQL_USER",LOCAL.get("user","root")),
             password=os.environ.get("MYSQL_PASSWORD",LOCAL.get("password","")), database="coursework_bookstore",
             charset="utf8mb4", cursorclass=DictCursor, autocommit=False)
    return g.conn

@app.teardown_appcontext
def close_db(_):
    c=g.pop("conn",None)
    if c: c.close()

def query(sql, args=()):
    with db().cursor() as cur:
        cur.execute(sql,args)
        return cur.fetchall()

def execute(sql,args=()):
    with db().cursor() as cur:
        cur.execute(sql,args)
        return cur.lastrowid

@app.before_request
def csrf():
    if "csrf" not in session: session["csrf"]=secrets.token_hex(24)
    if request.method=="POST" and not secrets.compare_digest(request.form.get("csrf",""),session["csrf"]):
        abort(400)
    g.user=None
    if session.get("uid"):
        r=query("SELECT id,username,role FROM users WHERE id=%s",(session["uid"],))
        if r: g.user=r[0]

def login_required(fn):
    @wraps(fn)
    def inner(*args,**kwargs):
        if not g.user: return redirect(url_for("login"))
        return fn(*args,**kwargs)
    return inner

def admin_required(fn):
    @wraps(fn)
    @login_required
    def inner(*args,**kwargs):
        if g.user["role"]!="admin": abort(403)
        return fn(*args,**kwargs)
    return inner

def page(view, **kwargs): return render_template("main.html",view=view,**kwargs)

def positive(value):
    try:
        i=int(value)
        if 0<i<=10000: return i
    except (TypeError,ValueError): pass
    raise ValueError("数量须为 1 至 10000 的整数")

@app.route("/")
def catalog():
    kw=request.args.get("q","").strip()
    category=request.args.get("category",type=int)
    sql="SELECT * FROM v_book_catalog WHERE active=1"
    args=[]
    if kw:
        sql+=" AND (title LIKE %s OR isbn LIKE %s OR authors LIKE %s)"
        args.extend(["%"+kw+"%"]*3)
    if category:
        sql+=" AND id IN (SELECT id FROM books WHERE category_id=%s)"
        args.append(category)
    return page("catalog",books=query(sql+" ORDER BY id",args),
                categories=query("SELECT * FROM categories ORDER BY name"),q=kw,category=category)

@app.route("/register",methods=["GET","POST"])
def register():
    if request.method=="POST":
        username=request.form.get("username","").strip()
        password=request.form.get("password","")
        if not 3<=len(username)<=50 or not 8<=len(password)<=128:
            flash("用户名 3-50 字符，密码 8-128 字符。")
        else:
            try:
                execute("INSERT INTO users(username,password_hash) VALUES(%s,%s)",(username,generate_password_hash(password)))
                db().commit()
                flash("注册成功，请登录。")
                return redirect(url_for("login"))
            except pymysql.IntegrityError:
                db().rollback(); flash("用户名已存在。")
    return page("register")

@app.route("/login",methods=["GET","POST"])
def login():
    if request.method=="POST":
        users=query("SELECT * FROM users WHERE username=%s",(request.form.get("username","").strip(),))
        if users and check_password_hash(users[0]["password_hash"],request.form.get("password","")):
            session.clear(); session["uid"]=users[0]["id"]
            return redirect(url_for("catalog"))
        flash("账号或密码错误。")
    return page("login")

@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("catalog"))

@app.route("/cart")
@login_required
def cart():
    rows=query("SELECT c.book_id,c.quantity,b.title,b.price,b.stock,b.active,c.quantity*b.price AS subtotal FROM cart_items c JOIN books b ON b.id=c.book_id WHERE c.user_id=%s",(g.user["id"],))
    return page("cart",rows=rows,total=sum((x["subtotal"] for x in rows),Decimal(0)))

@app.post("/cart/<int:book_id>")
@login_required
def cart_change(book_id):
    uid=g.user["id"]
    try:
        action=request.form.get("action")
        if action=="remove":
            execute("DELETE FROM cart_items WHERE user_id=%s AND book_id=%s",(uid,book_id))
        else:
            qty=positive(request.form.get("quantity"))
            b=query("SELECT stock,active FROM books WHERE id=%s",(book_id,))
            if not b or not b[0]["active"]: raise ValueError("图书已下架")
            current=query("SELECT quantity FROM cart_items WHERE user_id=%s AND book_id=%s FOR UPDATE",(uid,book_id))
            if action=="add" and current: qty+=current[0]["quantity"]
            if qty>b[0]["stock"]: raise ValueError("库存不足")
            if current: execute("UPDATE cart_items SET quantity=%s WHERE user_id=%s AND book_id=%s",(qty,uid,book_id))
            else: execute("INSERT INTO cart_items VALUES(%s,%s,%s)",(uid,book_id,qty))
        db().commit(); flash("购物车已更新。")
    except ValueError as e: db().rollback();flash(str(e))
    return redirect(url_for("cart"))

@app.post("/checkout")
@login_required
def checkout():
    uid=g.user["id"]
    try:
        recipient=request.form.get("recipient","").strip(); address=request.form.get("address","").strip()
        if not 1<=len(recipient)<=100 or not 1<=len(address)<=255: raise ValueError("请填写有效收货人和地址")
        items=query("SELECT * FROM cart_items WHERE user_id=%s ORDER BY book_id FOR UPDATE",(uid,))
        if not items: raise ValueError("购物车为空")
        order_id=execute("INSERT INTO orders(user_id,recipient,shipping_address) VALUES(%s,%s,%s)",(uid,recipient,address))
        for i in items:
            b=query("SELECT * FROM books WHERE id=%s FOR UPDATE",(i["book_id"],))[0]
            if not b["active"] or b["stock"]<i["quantity"]: raise ValueError(b["title"]+" 库存不足或已下架")
            execute("INSERT INTO order_items VALUES(%s,%s,%s,%s)",(order_id,b["id"],i["quantity"],b["price"]))
            execute("UPDATE books SET stock=stock-%s WHERE id=%s",(i["quantity"],b["id"]))
        execute("DELETE FROM cart_items WHERE user_id=%s",(uid,))
        db().commit();flash("模拟下单成功。");return redirect(url_for("orders"))
    except ValueError as e:
        db().rollback();flash(str(e));return redirect(url_for("cart"))
    except pymysql.MySQLError:
        db().rollback();flash("下单失败，订单和库存均未提交。");return redirect(url_for("cart"))

@app.route("/orders")
@login_required
def orders():
    rows=query("SELECT * FROM v_order_summary WHERE user_id=%s ORDER BY id DESC",(g.user["id"],))
    return page("orders",rows=rows)

@app.route("/orders/<int:order_id>")
@login_required
def detail(order_id):
    r=query("SELECT * FROM v_order_summary WHERE id=%s",(order_id,))
    if not r or (r[0]["user_id"]!=g.user["id"] and g.user["role"]!="admin"): abort(404)
    items=query("SELECT i.*,b.title FROM order_items i JOIN books b ON b.id=i.book_id WHERE order_id=%s",(order_id,))
    return page("detail",order=r[0],items=items)

@app.post("/orders/<int:order_id>/cancel")
@login_required
def cancel(order_id):
    try:
        r=query("SELECT * FROM orders WHERE id=%s AND user_id=%s FOR UPDATE",(order_id,g.user["id"]))
        if not r or r[0]["status"]!="placed": raise ValueError("仅可取消本人未发货订单")
        items=query("SELECT * FROM order_items WHERE order_id=%s ORDER BY book_id",(order_id,))
        for i in items: execute("UPDATE books SET stock=stock+%s WHERE id=%s",(i["quantity"],i["book_id"]))
        execute("UPDATE orders SET status='cancelled' WHERE id=%s",(order_id,))
        db().commit();flash("已取消订单，并恢复库存。")
    except (ValueError,pymysql.MySQLError) as e:
        db().rollback();flash(str(e) if isinstance(e,ValueError) else "取消失败，已回滚。")
    return redirect(url_for("orders"))

@app.route("/admin")
@admin_required
def admin():
    return page("admin",books=query("SELECT b.*,c.name AS category FROM books b JOIN categories c ON c.id=b.category_id ORDER BY b.id"),
      categories=query("SELECT * FROM categories"),publishers=query("SELECT * FROM publishers"), authors=query("SELECT * FROM authors ORDER BY name"),
      orders=query("SELECT o.*,u.username FROM v_order_summary o JOIN users u ON o.user_id=u.id ORDER BY o.id DESC"),
      sales=query("SELECT c.name, SUM(i.quantity) sold,SUM(i.quantity*i.unit_price) revenue FROM order_items i JOIN orders o ON i.order_id=o.id JOIN books b ON b.id=i.book_id JOIN categories c ON c.id=b.category_id WHERE o.status!='cancelled' GROUP BY c.id,c.name ORDER BY revenue DESC"),
      logs=query("SELECT l.*,b.title FROM inventory_log l JOIN books b ON b.id=l.book_id ORDER BY l.id DESC LIMIT 20"))

@app.post("/admin/reference/<kind>")
@admin_required
def add_reference(kind):
    statements={"category":"INSERT INTO categories(name) VALUES(%s)",
                "publisher":"INSERT INTO publishers(name) VALUES(%s)",
                "author":"INSERT INTO authors(name) VALUES(%s)"}
    if kind not in statements: abort(404)
    name=request.form.get("name","").strip()
    try:
        if not name or len(name)>(60 if kind=="category" else 100): raise ValueError()
        execute(statements[kind],(name,));db().commit();flash("基础资料已新增。")
    except (ValueError,pymysql.MySQLError):
        db().rollback();flash("新增失败，请检查名称或重复记录。")
    return redirect(url_for("admin"))

@app.post("/admin/book")
@admin_required
def add_book():
    try:
        isbn=request.form["isbn"].strip();title=request.form["title"].strip()
        price=Decimal(request.form["price"]);stock=int(request.form["stock"])
        if not isbn or not title or not price.is_finite() or price<0 or stock<0: raise ValueError("图书数据无效")
        book_id=execute("INSERT INTO books(isbn,title,category_id,publisher_id,price,stock,description) VALUES(%s,%s,%s,%s,%s,%s,%s)",(isbn,title,request.form["category_id"],request.form["publisher_id"],price,stock,request.form.get("description","")))
        for author_id in set(request.form.getlist("author_ids")):
            execute("INSERT INTO book_authors VALUES(%s,%s)",(book_id,int(author_id)))
        db().commit();flash("新增图书成功。")
    except (ValueError,InvalidOperation,pymysql.MySQLError):
        db().rollback();flash("新增失败，请检查 ISBN、价格、库存和分类。")
    return redirect(url_for("admin"))

@app.post("/admin/book/<int:book_id>")
@admin_required
def edit_book(book_id):
    try:
        price=Decimal(request.form["price"]);stock=int(request.form["stock"]);active=1 if request.form.get("active") else 0
        if not price.is_finite() or price<0 or stock<0: raise ValueError()
        execute("UPDATE books SET price=%s,stock=%s,active=%s WHERE id=%s",(price,stock,active,book_id))
        db().commit();flash("图书已更新。")
    except (ValueError,InvalidOperation,pymysql.MySQLError):
        db().rollback();flash("修改失败。")
    return redirect(url_for("admin"))

@app.post("/admin/orders/<int:order_id>")
@admin_required
def advance(order_id):
    execute("UPDATE orders SET status=CASE status WHEN 'placed' THEN 'shipped' WHEN 'shipped' THEN 'completed' ELSE status END WHERE id=%s AND status IN ('placed','shipped')",(order_id,))
    db().commit();return redirect(url_for("admin"))

if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="create-admin":
        with app.app_context():
            u=input("管理员用户名：").strip()
            p=getpass.getpass("密码（至少8位）：")
            if not 3<=len(u)<=50 or not 8<=len(p)<=128: raise SystemExit("格式不正确")
            execute("INSERT INTO users(username,password_hash,role) VALUES(%s,%s,'admin')",(u,generate_password_hash(p)))
            db().commit();print("管理员已创建")
    else:
        if os.environ.get("BOOKSTORE_OPEN_BROWSER")=="1":
            import threading,webbrowser
            threading.Timer(1.5, lambda:webbrowser.open("http://127.0.0.1:5000")).start()
        app.run(host="127.0.0.1",port=5000,debug=False)
