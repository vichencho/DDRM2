import getpass
import re
import sys
from decimal import Decimal

from sqlalchemy import select

from app.config import get_settings
from app.db import make_engine, make_session_factory
from app.models import AdminUser, Brand, Category, Product, ProductBrand
from app.security import hash_password
from app.slugs import slugify


def seed_test_products() -> None:
    settings = get_settings()
    if settings.app_env == "production":
        raise SystemExit("Test products cannot be added in production")
    engine = make_engine(settings.database_url)
    sessions = make_session_factory(engine)
    part_families = (
        ("Filtro de aire", "Mantenimiento"),
        ("Filtro de aceite", "Mantenimiento"),
        ("Bujía estándar", "Mantenimiento"),
        ("Kit de transmisión", "Mantenimiento"),
        ("Pastillas de freno delanteras", "Seguridad"),
        ("Zapatas de freno traseras", "Seguridad"),
        ("Cable de acelerador", "Accesorios"),
        ("Manigueta de embrague", "Accesorios"),
        ("Espejo retrovisor", "Accesorios"),
        ("Cámara para neumático", "Accesorios"),
    )
    vehicle_families = (
        "Honda CG 125",
        "Honda XR 150",
        "Yamaha YBR 125",
        "Yamaha FZ 150",
        "Suzuki GN 125",
        "Suzuki AX 100",
        "Bajaj Boxer 150",
        "TVS Apache 160",
        "Keeway Horse 150",
        "Universal",
    )
    inserted = 0
    with sessions() as db:
        brands = db.scalars(
            select(Brand).order_by(Brand.marca_orden, Brand.marca_id)
        ).all()
        if not brands:
            brand = Brand(
                marca_marca="GENERAL",
                marca_slug="general",
                marca_orden=0,
            )
            db.add(brand)
            db.flush()
            brands = [brand]

        categories: dict[str, Category] = {}
        for category_name in dict.fromkeys(category for _, category in part_families):
            category = db.scalar(
                select(Category).where(Category.categoria_categoria == category_name)
            )
            if category is None:
                category = Category(
                    categoria_categoria=category_name,
                    categoria_slug=slugify(category_name),
                    categoria_orden=len(categories),
                )
                db.add(category)
                db.flush()
            categories[category_name] = category

        for part_index, (part_name, category_name) in enumerate(part_families):
            for vehicle_index, vehicle_name in enumerate(vehicle_families):
                name = f"{part_name} para {vehicle_name}".upper()
                slug = slugify(name)
                if db.scalar(
                    select(Product.producto_id).where(Product.producto_slug == slug)
                ):
                    continue

                retail = Decimal("8.00") + Decimal(
                    (part_index * 7 + vehicle_index * 3) % 90
                )
                brand_indexes = {vehicle_index % len(brands)}
                if (part_index + vehicle_index) % 3 == 0 and len(brands) > 1:
                    brand_indexes.add((vehicle_index + 1) % len(brands))
                options = []
                for brand_index in sorted(brand_indexes):
                    brand = brands[brand_index]
                    options.append(
                        ProductBrand(
                            brand=brand,
                            proma_precio_unitario=retail + Decimal(brand_index * 2),
                            proma_precio_costo=retail * Decimal("0.70"),
                            proma_precio_mayor=retail * Decimal("0.85"),
                            proma_cantidad_min_mayor=5,
                            proma_existencia=(
                                5 + (part_index * 11 + vehicle_index * 7) % 76
                            ),
                        )
                    )
                db.add(
                    Product(
                        producto_producto=name,
                        producto_slug=slug,
                        producto_descripcion=(
                            f"Producto sintético de prueba: {part_name.lower()} "
                            f"para {vehicle_name}. La aplicación permite validar "
                            "búsqueda, filtros, marcas, precios e inventario."
                        ),
                        producto_activo=True,
                        categories=[categories[category_name]],
                        brand_options=options,
                    )
                )
                inserted += 1
        db.commit()
    engine.dispose()
    print(f"Test catalog ready: {inserted} products added.")


def create_admin() -> None:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    sessions = make_session_factory(engine)
    username = input("Admin username: ").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,80}", username):
        raise SystemExit("Username must be 3-80 letters, digits, dots, underscores, or hyphens")
    password = getpass.getpass("New admin password (14+ characters): ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match")
    try:
        password_hash = hash_password(password)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    with sessions() as db:
        if db.scalar(select(AdminUser.id).where(AdminUser.username == username)):
            raise SystemExit("That admin username already exists")
        db.add(AdminUser(username=username, password_hash=password_hash))
        db.commit()
    engine.dispose()
    print(f"Admin account {username!r} created.")


def seed_demo() -> None:
    settings = get_settings()
    if settings.app_env == "production":
        raise SystemExit("Demo data cannot be added in production")
    engine = make_engine(settings.database_url)
    sessions = make_session_factory(engine)
    examples = [
        {
            "name": "Filtro de aceite de demostración",
            "description": "Repuesto de ejemplo para probar el catálogo y los pedidos.",
            "retail_price": "8.50",
            "wholesale_price": "7.25",
            "wholesale_min_quantity": 6,
            "stock": 40,
            "category": "Mantenimiento",
        },
        {
            "name": "Juego de herramientas compacto",
            "description": "Accesorio de muestra con precio único al detal.",
            "retail_price": "18.00",
            "wholesale_price": None,
            "wholesale_min_quantity": None,
            "stock": 15,
            "category": "Accesorios",
        },
        {
            "name": "Pastillas de freno de demostración",
            "description": "Artículo genérico de muestra para pruebas locales.",
            "retail_price": "12.00",
            "wholesale_price": "10.00",
            "wholesale_min_quantity": 4,
            "stock": 28,
            "category": "Seguridad",
        },
    ]
    with sessions() as db:
        general_brand = db.scalar(
            select(Brand).where(Brand.marca_slug == "general")
        )
        if general_brand is None:
            general_brand = Brand(
                marca_marca="General",
                marca_slug="general",
                marca_orden=0,
            )
            db.add(general_brand)
            db.flush()
        categories: dict[str, Category] = {}
        for index, item in enumerate(examples):
            category_name = str(item["category"])
            category = db.scalar(
                select(Category).where(Category.categoria_categoria == category_name)
            )
            if category is None:
                category = Category(
                    categoria_categoria=category_name,
                    categoria_slug=slugify(category_name),
                    categoria_orden=index,
                )
                db.add(category)
                db.flush()
            categories[category_name] = category
            slug = slugify(str(item["name"]))
            product = db.scalar(select(Product).where(Product.producto_slug == slug))
            if product is None:
                product = Product(
                    producto_producto=str(item["name"]),
                    producto_slug=slug,
                    producto_descripcion=str(item["description"]),
                    producto_activo=True,
                    categories=[category],
                    brand_options=[
                        ProductBrand(
                            marca_id=general_brand.marca_id,
                            proma_precio_unitario=item["retail_price"],
                            proma_precio_costo=(
                                Decimal(str(item["retail_price"])) * Decimal("0.70")
                            ).quantize(Decimal("0.01")),
                            proma_precio_mayor=item["wholesale_price"],
                            proma_cantidad_min_mayor=item["wholesale_min_quantity"],
                            proma_existencia=int(item["stock"]),
                        )
                    ],
                )
                db.add(product)
        db.commit()
    engine.dispose()
    print(f"Demo catalog ready in {settings.store_currency}.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(
            "Usage: python -m app.cli {create-admin|seed-demo|seed-test-products}"
        )
    command = sys.argv[1]
    if command == "create-admin":
        create_admin()
    elif command == "seed-demo":
        seed_demo()
    elif command == "seed-test-products":
        seed_test_products()
    else:
        raise SystemExit(
            "Usage: python -m app.cli {create-admin|seed-demo|seed-test-products}"
        )
