from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app import cli
from app.db import make_engine
from app.models import Base, Category, Product


def test_seed_test_products_creates_motorcycle_catalog_idempotently(
    tmp_path, monkeypatch
):
    database_url = f"sqlite+pysqlite:///{tmp_path / 'seed.db'}"
    engine = make_engine(database_url)
    Base.metadata.create_all(engine)
    engine.dispose()
    monkeypatch.setattr(
        cli,
        "get_settings",
        lambda: SimpleNamespace(app_env="test", database_url=database_url),
    )

    cli.seed_test_products()
    cli.seed_test_products()

    engine = make_engine(database_url)
    with cli.make_session_factory(engine)() as db:
        products = db.scalars(
            select(Product).options(
                selectinload(Product.categories),
                selectinload(Product.brand_options),
            )
        ).all()
        categories = db.scalars(select(Category)).all()

        assert len(products) == 100
        assert all("UNIVERSAL" not in product.producto_producto for product in products)
        assert sum("BERA BR 150" in product.producto_producto for product in products) == 10
        assert {
            "MANTENIMIENTO DE MOTOCICLETAS",
            "SEGURIDAD PARA MOTOCICLETAS",
            "ACCESORIOS PARA MOTOCICLETAS",
        } == {category.categoria_categoria for category in categories}
        assert all(category.categoria_categoria.isupper() for category in categories)
        for product in products:
            assert product.producto_activo
            assert product.brand_options
            for option in product.brand_options:
                assert option.proma_precio_mayor is not None
                assert option.proma_precio_costo <= option.proma_precio_mayor
                assert option.proma_precio_mayor <= option.proma_precio_unitario
                assert option.proma_existencia > 0
    engine.dispose()
