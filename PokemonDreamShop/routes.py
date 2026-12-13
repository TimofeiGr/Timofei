"""HTTP adapters; SQL and business decisions live in other modules."""

from functools import wraps
from urllib.parse import urlsplit

from flask import abort, current_app, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from cart_store import SessionCartStore
from errors import StorageError, ValidationError
from models import Cart
from repositories import OrderRepository, ProductRepository
from security import QuoteSigner, owner_token
from services import AdminService, CartService, CatalogService, OrderService


def components():
    if "db" not in g:
        g.db = current_app.extensions["database"].connect()
    products = ProductRepository(g.db)
    store = SessionCartStore(session)
    return (
        products,
        store,
        CartService(products, store),
        OrderService(products, OrderRepository(g.db), g.db, QuoteSigner(current_app.secret_key)),
    )


def admin_components():
    if "db" not in g:
        g.db = current_app.extensions["database"].connect()
    return AdminService(ProductRepository(g.db), OrderRepository(g.db), g.db)


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            flash("Войдите как администратор.", "error")
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)

    return wrapped


def back_to_product():
    # Accept only product/catalog paths from our origin, never an external referrer.
    referrer = urlsplit(request.referrer or "")
    if (not referrer.netloc or referrer.netloc == request.host) and (
        referrer.path == "/" or referrer.path.startswith("/products/")
    ):
        return referrer.path or "/"
    return url_for("index")


def register_routes(app):
    @app.template_filter("rubles")
    def rubles(kopecks):
        return f"{kopecks // 100},{kopecks % 100:02d}"

    @app.template_filter("order_status")
    def order_status(value):
        return {"new": "Новый", "processed": "Обработан", "cancelled": "Отменен"}.get(value, value)

    @app.context_processor
    def context():
        return {
            "cart_count": sum(SessionCartStore(session).load().quantities.values()),
            "is_admin": bool(session.get("is_admin")),
        }

    @app.get("/")
    def index():
        products, _, _, _ = components()
        search = request.args.get("search", "").strip()
        category = request.args.get("category", "").strip()
        try:
            items = CatalogService(products).list_products(search, category)
        except ValidationError as error:
            flash(str(error), "error")
            items = []
        return render_template(
            "index.html",
            products=items,
            categories=products.categories(),
            search=search,
            selected_category=category,
        )

    @app.get("/products/<int:product_id>")
    def product_detail(product_id):
        products, store, _, _ = components()
        product = products.find(product_id)
        if product is None:
            abort(404)
        related = [p for p in products.search(category=product.category) if p.id != product_id][:3]
        return render_template(
            "pokemon_product.html" if product.category == "Покемоны" else "product.html",
            product=product,
            related=related,
            in_cart=store.load().quantities.get(str(product_id), 0),
        )

    @app.post("/guardian/heart")
    def gift_heart():
        flash("Твоё сердечко согрело этот сон.", "success")
        return redirect(url_for("index"))

    @app.post("/cart/add/<int:product_id>")
    def add_to_cart(product_id):
        products, _, cart_service, _ = components()
        try:
            cart_service.add(product_id)
            flash(f"Товар «{products.find(product_id).name}» добавлен в корзину.", "success")
        except ValidationError as error:
            flash(str(error), "error")
        return redirect(back_to_product())

    @app.route("/cart", methods=["GET", "POST"])
    def cart():
        _, _, cart_service, _ = components()
        if request.method == "POST":
            try:
                values = {}
                for key in request.form:
                    if key.startswith("quantity_"):
                        if len(request.form.getlist(key)) != 1:
                            raise ValidationError("Повторяющееся поле количества.")
                        values[key.removeprefix("quantity_")] = request.form[key]
                cart_service.update(values)
                flash("Корзина обновлена.", "success")
            except ValidationError as error:
                flash(str(error), "error")
            return redirect(url_for("cart"))
        summary = cart_service.summary()
        for message in summary.messages:
            flash(message, "error")
        return render_template("cart.html", items=summary.template_items(), total=summary.total)

    @app.route("/checkout", methods=["GET", "POST"])
    def checkout():
        _, store, cart_service, order_service = components()
        owner = owner_token(session)
        contacts = request.form.to_dict() if request.method == "POST" else {}
        if request.method == "POST":
            try:
                order_id, repeated = order_service.place(
                    store.load(), contacts, request.form.get("quote_token", ""), owner
                )
                if not repeated:
                    store.save(Cart())
                flash(f"Заказ №{order_id} успешно оформлен.", "success")
                return redirect(url_for("index"))
            except StorageError as error:
                current_app.logger.error("Order storage failed: %s", type(error.__cause__).__name__)
                flash(str(error), "error")
            except ValidationError as error:
                flash(str(error), "error")
        summary = cart_service.summary()
        for message in summary.messages:
            flash(message, "error")
        if not summary.items:
            flash("Добавьте товары в корзину перед оформлением заказа.", "error")
            return redirect(url_for("cart"))
        token = order_service.preview(summary, owner)
        return render_template(
            "checkout.html",
            items=summary.template_items(),
            total=summary.total,
            quote_token=token,
            contacts=contacts,
        )

    @app.get("/orders")
    @admin_required
    def orders():
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/login", methods=["GET", "POST"])
    def admin_login():
        if request.method == "POST":
            username = request.form.get("username", "")
            password = request.form.get("password", "")
            password_hash = current_app.config["ADMIN_PASSWORD_HASH"]
            valid = (
                username == current_app.config["ADMIN_USERNAME"]
                and password_hash
                and check_password_hash(password_hash, password)
            )
            if valid:
                session.clear()
                session["is_admin"] = True
                flash("Вход администратора выполнен.", "success")
                return redirect(url_for("admin_dashboard"))
            flash("Неверный логин или пароль.", "error")
        return render_template("admin_login.html")

    @app.post("/admin/logout")
    @admin_required
    def admin_logout():
        session.clear()
        flash("Вы вышли из панели администратора.", "success")
        return redirect(url_for("index"))

    @app.get("/admin")
    @admin_required
    def admin_dashboard():
        service = admin_components()
        return render_template(
            "admin_dashboard.html",
            products=service.products_list(),
            orders=service.orders_list(),
            order_items=service.order_items(),
        )

    @app.route("/admin/products/new", methods=["GET", "POST"])
    @admin_required
    def admin_product_new():
        if request.method == "POST":
            try:
                product_id = admin_components().create_product(request.form)
                flash("Товар создан.", "success")
                return redirect(url_for("admin_product_edit", product_id=product_id))
            except ValidationError as error:
                flash(str(error), "error")
        return render_template("admin_product_form.html", product=None)

    @app.route("/admin/products/<int:product_id>/edit", methods=["GET", "POST"])
    @admin_required
    def admin_product_edit(product_id):
        products, _, _, _ = components()
        product = products.find(product_id, include_hidden=True)
        if product is None:
            abort(404)
        if request.method == "POST":
            try:
                admin_components().update_product(product_id, request.form)
                flash("Карточка товара обновлена.", "success")
                return redirect(url_for("admin_dashboard"))
            except ValidationError as error:
                flash(str(error), "error")
        return render_template("admin_product_form.html", product=product)

    @app.post("/admin/products/<int:product_id>/hide")
    @admin_required
    def admin_product_hide(product_id):
        try:
            admin_components().hide_product(product_id)
            flash("Товар скрыт из каталога.", "success")
        except ValidationError as error:
            flash(str(error), "error")
        return redirect(url_for("admin_dashboard"))

    @app.post("/admin/products/<int:product_id>/restore")
    @admin_required
    def admin_product_restore(product_id):
        try:
            admin_components().restore_product(product_id)
            flash("Товар возвращён в каталог.", "success")
        except ValidationError as error:
            flash(str(error), "error")
        return redirect(url_for("admin_dashboard"))

    @app.post("/admin/orders/<int:order_id>/status")
    @admin_required
    def admin_order_status(order_id):
        try:
            admin_components().change_status(order_id, request.form.get("status", ""))
            flash("Статус заказа изменён.", "success")
        except ValidationError as error:
            flash(str(error), "error")
        return redirect(url_for("admin_dashboard"))
