import getpass
import re
import sys
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import make_engine, make_session_factory
from app.models import AdminUser, Brand, Category, Product, ProductBrand
from app.security import hash_password
from app.slugs import slugify


def _get_or_create_category(
    db: Session, name: str, order: int
) -> Category:
    category_name = name.strip().upper()
    slug = slugify(category_name)
    category = db.scalar(
        select(Category).where(Category.categoria_slug == slug)
    )
    if category is None:
        category = Category(
            categoria_categoria=category_name,
            categoria_slug=slug,
            categoria_orden=order,
        )
        db.add(category)
        db.flush()
    else:
        category.categoria_categoria = category_name
    return category


def seed_test_products() -> None:
    settings = get_settings()
    if settings.app_env == "production":
        raise SystemExit("No se pueden agregar productos de prueba en producción.")
    engine = make_engine(settings.database_url)
    sessions = make_session_factory(engine)
    part_families = (
        ("Filtro de aire", "Mantenimiento de motocicletas"),
        ("Filtro de aceite", "Mantenimiento de motocicletas"),
        ("Bujía estándar", "Mantenimiento de motocicletas"),
        ("Kit de transmisión", "Mantenimiento de motocicletas"),
        ("Pastillas de freno delanteras", "Seguridad para motocicletas"),
        ("Zapatas de freno traseras", "Seguridad para motocicletas"),
        ("Cable de acelerador", "Accesorios para motocicletas"),
        ("Manigueta de embrague", "Accesorios para motocicletas"),
        ("Espejo retrovisor", "Accesorios para motocicletas"),
        ("Cámara para neumático", "Accesorios para motocicletas"),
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
        "Bera BR 150",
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

        category_names = dict.fromkeys(category for _, category in part_families)
        categories = {
            name: _get_or_create_category(db, name, index)
            for index, name in enumerate(category_names)
        }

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
                            "Producto sintético de prueba para el catálogo de "
                            f"motocicletas: {part_name.lower()}; referencia de "
                            f"vehículo: {vehicle_name}. Permite validar búsqueda, "
                            "filtros, marcas, precios e inventario."
                        ),
                        producto_activo=True,
                        categories=[categories[category_name]],
                        brand_options=options,
                    )
                )
                inserted += 1
        db.commit()
    engine.dispose()
    print(f"Catálogo de prueba listo: se agregaron {inserted} productos.")


def create_admin() -> None:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    sessions = make_session_factory(engine)
    username = input("Nombre de usuario administrador: ").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,80}", username):
        raise SystemExit(
            "El usuario debe tener entre 3 y 80 caracteres: letras, números, puntos, guiones o guiones bajos."
        )
    password = getpass.getpass("Nueva contraseña (14 caracteres como mínimo): ")
    confirmation = getpass.getpass("Confirma la contraseña: ")
    if password != confirmation:
        raise SystemExit("Las contraseñas no coinciden.")
    try:
        password_hash = hash_password(password)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    with sessions() as db:
        if db.scalar(select(AdminUser.id).where(AdminUser.username == username)):
            raise SystemExit("Ese nombre de usuario administrador ya existe.")
        db.add(AdminUser(username=username, password_hash=password_hash))
        db.commit()
    engine.dispose()
    print(f"Se creó la cuenta administradora {username!r}.")


def seed_demo() -> None:
    settings = get_settings()
    if settings.app_env == "production":
        raise SystemExit("No se pueden agregar datos de demostración en producción.")
    engine = make_engine(settings.database_url)
    sessions = make_session_factory(engine)
    examples = [
        {
            "name": "Filtro de aceite de demostración",
            "description": "Repuesto de ejemplo para probar el catálogo y los pedidos.",
            "retail_price": "8.50",
            "wholesale_price": "7.25",
            "stock": 40,
            "category": "Mantenimiento",
        },
        {
            "name": "Juego de herramientas compacto",
            "description": "Accesorio de muestra para venta al mayor.",
            "retail_price": "18.00",
            "wholesale_price": "18.00",
            "stock": 15,
            "category": "Accesorios",
        },
        {
            "name": "Pastillas de freno de demostración",
            "description": "Artículo genérico de muestra para pruebas locales.",
            "retail_price": "12.00",
            "wholesale_price": "10.00",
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
            categories[category_name] = _get_or_create_category(
                db, category_name, index
            )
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
                            proma_existencia=int(item["stock"]),
                        )
                    ],
                )
                db.add(product)
        db.commit()
    engine.dispose()
    print(f"Catálogo de demostración listo en {settings.store_currency}.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(
            "Uso: python -m app.cli {create-admin|seed-demo|seed-test-products}"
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
            "Uso: python -m app.cli {create-admin|seed-demo|seed-test-products}"
        )
