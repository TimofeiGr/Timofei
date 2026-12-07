from __future__ import annotations

import sqlite3
from pathlib import Path

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for


BASE_DIR = Path(__file__).resolve().parent
DATABASE_PATH = BASE_DIR / "database" / "shop.db"
SCHEMA_PATH = BASE_DIR / "database" / "schema.sql"


app = Flask(__name__)
app.config["SECRET_KEY"] = __import__("secrets").token_hex(32)


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception: BaseException | None = None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DATABASE_PATH)
    with SCHEMA_PATH.open("r", encoding="utf-8") as schema_file:
        db.executescript(schema_file.read())

    products = [
        (
            "Пикачу",
            "Электрический покемон, верный спутник для приключений и ярких сновидений.",
            "Покемоны",
            1990,
            18,
            "#f8d84a",
        ),
        (
            "Бульбазавр",
            "Травяной покемон для прогулок по лесу и знакомства с миром природы.",
            "Покемоны",
            2490,
            9,
            "#6cc58a",
        ),
        (
            "Чармандер",
            "Огненный покемон с храбрым характером и пламенем на кончике хвоста.",
            "Покемоны",
            3290,
            7,
            "#f07b42",
        ),
        (
            "Сон «Океан приключений»",
            "Сновидение о путешествии среди тропических островов, коралловых рифов и таинственных подводных городов.",
            "Сны",
            1490,
            23,
            "#62b6e8",
        ),
        (
            "Сон «Волшебный лес»",
            "Сновидение о прогулке по волшебному лесу с тайными тропами, бирюзовым ручьём и светящимися грибами.",
            "Сны",
            4590,
            12,
            "#c79a72",
        ),
        (
            "Сон «Отдых на цветочной поляне»",
            "Спокойное сновидение об отдыхе на солнечной цветочной поляне среди деревьев с видом на озеро и горы.",
            "Сны",
            2890,
            11,
            "#7da0bd",
        ),
        (
            "Сон «Алые грёзы»",
            "Тёплое сновидение о встрече с загадочной девушкой в цветущем саду.",
            "Сны",
            1990,
            1,
            "#ed7099",
        ),
    ]

    legacy_names = (
        "Pikachu Plush", "Bulbasaur Planter", "Charmander Lamp",
        "Squirtle Bottle", "Eevee Hoodie", "Snorlax Pillow",
    )
    # Keep product IDs so existing carts and order references remain valid.
    for legacy_name, product in zip(legacy_names, products):
        name, description, category, price, stock, accent_color = product
        db.execute(
            """
            UPDATE products
            SET name = ?, description = ?, category = ?, price = ?, accent_color = ?
            WHERE name = ?
            """,
            (name, description, category, price, accent_color, legacy_name),
        )

    db.executemany(
        """
        INSERT OR IGNORE INTO products
            (name, description, category, price, stock, accent_color)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        products,
    )
    db.commit()
    db.close()


@app.cli.command("init-db")
def init_db_command() -> None:
    init_db()
    print("База данных интернет-магазина создана.")


def ensure_db_exists() -> None:
    if not DATABASE_PATH.exists():
        init_db()


def get_cart() -> dict[str, int]:
    cart = session.get("cart", {})
    return {str(product_id): int(quantity) for product_id, quantity in cart.items()}


def save_cart(cart: dict[str, int]) -> None:
    session["cart"] = {product_id: quantity for product_id, quantity in cart.items() if quantity > 0}
    session.modified = True


def get_cart_items() -> tuple[list[dict[str, object]], int]:
    cart = get_cart()
    if not cart:
        return [], 0

    product_ids = [int(product_id) for product_id in cart.keys()]
    placeholders = ",".join("?" for _ in product_ids)
    rows = get_db().execute(
        f"SELECT * FROM products WHERE id IN ({placeholders}) ORDER BY name",
        product_ids,
    ).fetchall()

    items: list[dict[str, object]] = []
    total = 0
    for row in rows:
        if row["name"] == "Сон «Алые грёзы»":
            cart.pop(str(row["id"]), None)
            save_cart(cart)
            continue
        quantity = cart.get(str(row["id"]), 0)
        subtotal = quantity * row["price"]
        total += subtotal
        items.append({"product": row, "quantity": quantity, "subtotal": subtotal})
    return items, total


@app.before_request
def prepare_database() -> None:
    ensure_db_exists()


@app.context_processor
def inject_cart_count() -> dict[str, int]:
    return {"cart_count": sum(get_cart().values())}


@app.route("/")
def index():
    search = request.args.get("search", "").strip()
    category = request.args.get("category", "").strip()

    query = "SELECT * FROM products WHERE 1 = 1"
    params: list[str] = []
    if search:
        query += " AND (name LIKE ? OR description LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])
    if category:
        query += " AND category = ?"
        params.append(category)
    query += " ORDER BY category, name"

    products = get_db().execute(query, params).fetchall()
    categories = get_db().execute(
        "SELECT DISTINCT category FROM products ORDER BY category"
    ).fetchall()
    return render_template(
        "index.html",
        products=products,
        categories=categories,
        search=search,
        selected_category=category,
    )


@app.get("/products/<int:product_id>")
def product_detail(product_id: int):
    product = get_db().execute(
        "SELECT * FROM products WHERE id = ?", (product_id,)
    ).fetchone()
    if product is None:
        abort(404)
    related = get_db().execute(
        "SELECT * FROM products WHERE category = ? AND id != ? ORDER BY name LIMIT 3",
        (product["category"], product_id),
    ).fetchall()
    return render_template(
        "pokemon_product.html" if product["category"] == "Покемоны" else "product.html",
        product=product, related=related,
        in_cart=get_cart().get(str(product_id), 0),
    )


@app.post("/guardian/heart")
def gift_heart():
    flash("Твоё сердечко согрело этот сон.", "success")
    return redirect(url_for("index"))


@app.post("/cart/add/<int:product_id>")
def add_to_cart(product_id: int):
    product = get_db().execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if product is None:
        flash("Товар не найден.", "error")
        return redirect(url_for("index"))

    if product["name"] == "Сон «Алые грёзы»":
        flash("Этот сон бесценный и не продаётся.", "success")
        return redirect(url_for("index"))

    cart = get_cart()
    current_quantity = cart.get(str(product_id), 0)
    if current_quantity >= product["stock"]:
        flash("На складе больше нет доступных единиц этого товара.", "error")
    else:
        cart[str(product_id)] = current_quantity + 1
        save_cart(cart)
        flash(f"Товар «{product['name']}» добавлен в корзину.", "success")
    return redirect(request.referrer or url_for("index"))


@app.route("/cart", methods=["GET", "POST"])
def cart():
    if request.method == "POST":
        cart_data: dict[str, int] = {}
        for key, value in request.form.items():
            if not key.startswith("quantity_"):
                continue
            product_id = key.replace("quantity_", "")
            try:
                quantity = max(0, int(value))
            except ValueError:
                quantity = 0
            cart_data[product_id] = quantity
        save_cart(cart_data)
        flash("Корзина обновлена.", "success")
        return redirect(url_for("cart"))

    items, total = get_cart_items()
    return render_template("cart.html", items=items, total=total)


@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    items, total = get_cart_items()
    if not items:
        flash("Добавьте товары в корзину перед оформлением заказа.", "error")
        return redirect(url_for("index"))

    if request.method == "POST":
        customer_name = request.form.get("customer_name", "").strip()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()

        if not customer_name or not phone or not address:
            flash("Заполните все поля для оформления заказа.", "error")
            return render_template("checkout.html", items=items, total=total)

        db = get_db()
        cursor = db.execute(
            """
            INSERT INTO orders (customer_name, phone, address, total)
            VALUES (?, ?, ?, ?)
            """,
            (customer_name, phone, address, total),
        )
        order_id = cursor.lastrowid

        for item in items:
            product = item["product"]
            quantity = int(item["quantity"])
            db.execute(
                """
                INSERT INTO order_items (order_id, product_id, quantity, price)
                VALUES (?, ?, ?, ?)
                """,
                (order_id, product["id"], quantity, product["price"]),
            )
            db.execute(
                "UPDATE products SET stock = stock - ? WHERE id = ?",
                (quantity, product["id"]),
            )
        db.commit()
        save_cart({})
        flash(f"Заказ №{order_id} успешно оформлен.", "success")
        return redirect(url_for("orders"))

    return render_template("checkout.html", items=items, total=total)


@app.route("/orders")
def orders():
    orders_list = get_db().execute(
        """
        SELECT id, customer_name, phone, address, total, status, created_at
        FROM orders
        ORDER BY created_at DESC
        """
    ).fetchall()
    return render_template("orders.html", orders=orders_list)


if __name__ == "__main__":
    app.run(debug=True)
