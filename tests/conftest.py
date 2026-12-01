import os
import re
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("SESSION_SECRET", "test-session-secret-" + "x" * 32)
os.environ.setdefault("APP_ENV", "test")


@pytest.fixture
def store(tmp_path):
    from app.config import Settings
    from app.main import create_app
    from app.models import (
        AdminUser,
        Base,
        Brand,
        Category,
        ExchangeRate,
        Product,
        ProductBrand,
    )
    from app.security import hash_password

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    with sessions() as db:
        category = Category(
            categoria_categoria="Mantenimiento",
            categoria_slug="mantenimiento",
        )
        brand = Brand(
            marca_marca="General",
            marca_slug="general",
            marca_orden=0,
        )
        product = Product(
            producto_producto="Filtro de muestra",
            producto_slug="filtro-de-muestra",
            producto_descripcion="Artículo genérico de prueba",
            producto_activo=True,
            categories=[category],
            brand_options=[
                ProductBrand(
                    brand=brand,
                    proma_precio_unitario=Decimal("8.50"),
                    proma_precio_costo=Decimal("5.25"),
                    proma_precio_mayor=Decimal("7.25"),
                    proma_cantidad_min_mayor=6,
                    proma_existencia=40,
                )
            ],
        )
        admin = AdminUser(
            username="store-admin",
            password_hash=hash_password("test-password-with-14-chars"),
        )
        exchange_rate = ExchangeRate(
            tasa_id=1,
            tasa_usd_ves=Decimal("884.000000"),
            tasa_usd_ves_paralela=Decimal("1000.000000"),
        )
        db.add_all([category, brand, product, admin, exchange_rate])
        db.commit()
    settings = Settings(
        database_url="sqlite+pysqlite:///:memory:",
        session_secret="test-session-secret-" + "x" * 32,
        app_env="test",
        store_currency="USD",
        whatsapp_phone="584120000000",
        media_root=str(tmp_path / "product-images"),
    )
    app = create_app(settings=settings, engine=engine)
    with TestClient(app) as client:
        yield client, sessions
    engine.dispose()


def csrf_from(html: str) -> str:
    match = re.search(r'name="csrf" value="([^"]+)"', html)
    assert match is not None
    return match.group(1)
