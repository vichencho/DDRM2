from io import BytesIO
from decimal import Decimal
from urllib.parse import urlparse

from PIL import Image
from sqlalchemy import select

from app.main import (
    bolivars,
    customer_rate_format,
    money,
    order_status_label,
    rate_format,
)
from app.models import (
    Brand,
    Category,
    ExchangeRate,
    Order,
    OrderItem,
    Product,
    ProductBrand,
    SystemParameter,
)
from tests.conftest import csrf_from


def configure_wholesale_minimum(sessions, amount: Decimal) -> None:
    with sessions() as db:
        parameter = db.scalar(
            select(SystemParameter).where(
                SystemParameter.parametro_grupo == "MINMONMAYR",
                SystemParameter.parametro_secuencia == 1,
            )
        )
        if parameter is None:
            parameter = SystemParameter(
                parametro_grupo="MINMONMAYR",
                parametro_secuencia=1,
                parametro_parametro="MINIMUM_CART_AMOUNT",
                parametro_tipodato="NUMBER",
            )
            db.add(parameter)
        parameter.parametro_valor = str(amount)
        db.commit()


def test_catalog_search_and_category_filter(store):
    client, _ = store

    short_query = client.get("/?q=zz")
    assert short_query.status_code == 200
    assert "filtro de muestra" in short_query.text.lower()
    assert 'id="catalog-search" autofocus' in short_query.text

    response = client.get("/?q=Filtro&category=mantenimiento")

    assert response.status_code == 200
    assert "Filtro de muestra" in response.text
    assert "DISTRIBUIDORA DRM" in response.text
    assert 'class="brand-logo" src="/static/logo-distribuidora-drm.jpeg"' in response.text
    assert 'class="hero-logo" src="/static/logo-distribuidora-drm.jpeg"' in response.text
    assert "Para tu moto, negocio o taller:<br>Todo aquí" in response.text
    assert "Content-Security-Policy" in response.headers


def test_brand_without_wholesale_price_is_not_sellable(store):
    client, sessions = store
    with sessions() as db:
        option = db.scalar(select(ProductBrand))
        assert option is not None
        option.proma_precio_mayor = None
        db.commit()

    catalog = client.get("/")
    assert "no está disponible para compra" in catalog.text
    detail = client.get("/products/filtro-de-muestra")
    assert "no está disponible para compra" in detail.text
    assert 'id="brand-id"' not in detail.text

    response = client.post(
        "/cart/items/filtro-de-muestra",
        data={
            "csrf": csrf_from(client.get("/admin/login").text),
            "brand_id": 1,
            "quantity": 1,
        },
    )
    assert response.status_code == 409


def test_currency_format_uses_venezuelan_separators_and_prefixes():
    amount = Decimal("1234.56")
    assert money(amount) == "1.234,56"
    assert bolivars(amount, Decimal("884.000000")) == "1.091.351,04"
    assert rate_format(Decimal("1234.123456")) == "1.234,123456"
    assert customer_rate_format(Decimal("884.125000")) == "884,13"
    assert customer_rate_format(Decimal("884.124999")) == "884,12"


def test_customer_interfaces_show_applied_rate_with_two_decimals(store):
    client, sessions = store
    configure_wholesale_minimum(sessions, Decimal("10.00"))
    with sessions() as db:
        rate = db.get(ExchangeRate, 1)
        assert rate is not None
        rate.tasa_usd_ves = Decimal("884.125000")
        db.commit()

    product_detail = client.get("/products/filtro-de-muestra")
    added = client.post(
        "/cart/items/filtro-de-muestra",
        data={
            "csrf": csrf_from(product_detail.text),
            "brand_id": 1,
            "quantity": 2,
        },
        follow_redirects=False,
    )
    assert added.status_code == 303

    cart_page = client.get("/cart")
    assert "Tasa vigente: 884,13 Bs/USD" in cart_page.text
    checkout = client.get("/checkout")
    assert "Tasa aplicada al crear el pedido: 884,13 Bs/USD." in checkout.text

    created = client.post(
        "/orders",
        data={
            "csrf": csrf_from(checkout.text),
            "customer_name": "Cliente de prueba",
            "customer_phone": "+584120000001",
            "delivery_method": "pickup",
            "delivery_address": "",
            "customer_notes": "",
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    order_page = client.get(created.headers["location"])
    assert "Tasa aplicada: 884,13 Bs/USD" in order_page.text


def test_order_statuses_have_spanish_display_labels():
    assert {
        status: order_status_label(status)
        for status in ("pending", "confirmed", "fulfilled", "cancelled")
    } == {
        "pending": "Pendiente",
        "confirmed": "Confirmado",
        "fulfilled": "Entregado",
        "cancelled": "Cancelado",
    }


def test_backend_request_validation_messages_are_in_spanish(store):
    client, _ = store

    response = client.post("/admin/categories", data={})

    assert response.status_code == 422
    assert response.json() == {
        "detail": "Completa todos los campos obligatorios."
    }


def test_admin_can_upload_replace_and_remove_product_image(store, tmp_path):
    client, sessions = store
    denied = client.post("/admin/products", data={}, follow_redirects=False)
    assert denied.status_code == 303
    assert denied.headers["location"] == "/admin/login"

    login_page = client.get("/admin/login")
    login = client.post(
        "/admin/login",
        data={
            "csrf": csrf_from(login_page.text),
            "username": "store-admin",
            "password": "test-password-with-14-chars",
        },
        follow_redirects=False,
    )
    assert login.status_code == 303

    image_buffer = BytesIO()
    Image.new("RGB", (40, 30), (20, 60, 120)).save(image_buffer, format="PNG")
    image_content = image_buffer.getvalue()
    products_page = client.get("/admin/products")
    form_data = {
        "csrf": csrf_from(products_page.text),
        "name": "Producto con imagen",
        "description": "Prueba de imagen administrada",
        "category_id": "",
        "image_url": "",
        "marca_id": ["1"],
        "retail_price_1": "8.00",
        "stock_1": "20",
        "wholesale_price_1": "7.00",
        "wholesale_min_quantity_1": "",
    }
    invalid_upload = client.post(
        "/admin/products",
        data=form_data,
        files={"image_file": ("script.svg", b"<svg>not an image</svg>", "image/svg+xml")},
    )
    assert invalid_upload.status_code == 422
    assert "no es una imagen válida" in invalid_upload.text

    created = client.post(
        "/admin/products",
        data=form_data,
        files={"image_file": ("product.png", image_content, "image/png")},
        follow_redirects=False,
    )
    assert created.status_code == 303

    with sessions() as db:
        product = db.scalar(
            select(Product).where(
                Product.producto_slug == "producto-con-imagen"
            )
        )
        assert product is not None
        assert product.producto_imagen_url is None
        first_key = product.producto_imagen_key
        product_id = product.producto_id
    assert first_key is not None and first_key.endswith(".webp")
    first_image_path = tmp_path / "product-images" / first_key
    assert first_image_path.exists()
    with Image.open(first_image_path) as stored_image:
        assert stored_image.format == "WEBP"
        assert stored_image.size == (40, 30)
    assert f'/media/{first_key}' in client.get("/").text
    assert f'/media/{first_key}' in client.get("/products/producto-con-imagen").text

    replacement_buffer = BytesIO()
    Image.new("RGB", (24, 18), (160, 30, 40)).save(
        replacement_buffer, format="JPEG"
    )
    edit_page = client.get(f"/admin/products/{product_id}/edit")
    replaced = client.post(
        f"/admin/products/{product_id}/edit",
        data={
            "csrf": csrf_from(edit_page.text),
            "name": "Producto con imagen",
            "description": "Prueba de imagen administrada",
            "category_id": "",
            "image_url": "",
            "marca_id": ["1"],
            "retail_price_1": "8.00",
            "stock_1": "20",
            "wholesale_price_1": "7.00",
            "wholesale_min_quantity_1": "",
        },
        files={
            "image_file": (
                "replacement.jpg",
                replacement_buffer.getvalue(),
                "image/jpeg",
            )
        },
        follow_redirects=False,
    )
    assert replaced.status_code == 303
    with sessions() as db:
        product = db.get(Product, product_id)
        assert product is not None
        second_key = product.producto_imagen_key
    assert second_key is not None and second_key != first_key
    assert not first_image_path.exists()
    assert (tmp_path / "product-images" / second_key).exists()

    edit_page = client.get(f"/admin/products/{product_id}/edit")
    removed = client.post(
        f"/admin/products/{product_id}/edit",
        data={
            "csrf": csrf_from(edit_page.text),
            "name": "Producto con imagen",
            "description": "Prueba de imagen administrada",
            "category_id": "",
            "image_url": "",
            "remove_image": "on",
            "marca_id": ["1"],
            "retail_price_1": "8.00",
            "stock_1": "20",
            "wholesale_price_1": "7.00",
            "wholesale_min_quantity_1": "",
        },
        follow_redirects=False,
    )
    assert removed.status_code == 303
    with sessions() as db:
        product = db.get(Product, product_id)
        assert product is not None
        assert product.producto_imagen_key is None
        assert product.producto_imagen_url is None
    assert not (tmp_path / "product-images" / second_key).exists()

    edit_page = client.get(f"/admin/products/{product_id}/edit")
    legacy_url = "https://images.example.test/product.jpg"
    legacy_update = client.post(
        f"/admin/products/{product_id}/edit",
        data={
            "csrf": csrf_from(edit_page.text),
            "name": "Producto con imagen",
            "description": "Prueba de imagen administrada",
            "category_id": "",
            "image_url": legacy_url,
            "marca_id": ["1"],
            "retail_price_1": "8.00",
            "stock_1": "20",
            "wholesale_price_1": "7.00",
            "wholesale_min_quantity_1": "",
        },
        follow_redirects=False,
    )
    assert legacy_update.status_code == 303
    with sessions() as db:
        product = db.get(Product, product_id)
        assert product is not None
        assert product.producto_imagen_key is None
        assert product.producto_imagen_url == legacy_url
    assert legacy_url in client.get("/").text


def test_admin_can_manage_brand_images_without_changing_general_product_image(
    store, tmp_path
):
    client, sessions = store
    login_page = client.get("/admin/login")
    login = client.post(
        "/admin/login",
        data={
            "csrf": csrf_from(login_page.text),
            "username": "store-admin",
            "password": "test-password-with-14-chars",
        },
        follow_redirects=False,
    )
    assert login.status_code == 303

    def png(color):
        buffer = BytesIO()
        Image.new("RGB", (24, 18), color).save(buffer, format="PNG")
        return buffer.getvalue()

    products_page = client.get("/admin/products")
    fields = {
        "csrf": csrf_from(products_page.text),
        "name": "Producto con imagen por marca",
        "description": "Prueba de imagen específica de marca",
        "category_id": "",
        "image_url": "",
        "marca_id": ["1"],
        "retail_price_1": "8.00",
        "stock_1": "20",
        "wholesale_price_1": "7.00",
    }
    created = client.post(
        "/admin/products",
        data=fields,
        files={
            "image_file": ("product.png", png((20, 60, 120)), "image/png"),
            "brand_image_file_1": (
                "brand.png",
                png((160, 30, 40)),
                "image/png",
            ),
        },
        follow_redirects=False,
    )
    assert created.status_code == 303

    with sessions() as db:
        product = db.scalar(
            select(Product).where(
                Product.producto_slug == "producto-con-imagen-por-marca"
            )
        )
        assert product is not None
        product_id = product.producto_id
        general_image_key = product.producto_imagen_key
        option = product.brand_options[0]
        original_brand_image_key = option.proma_imagen_key
    assert general_image_key is not None
    assert original_brand_image_key is not None
    assert original_brand_image_key != general_image_key
    with sessions() as db:
        shared_brand = Brand(
            marca_marca="Marca con imagen compartida",
            marca_slug="marca-con-imagen-compartida",
            marca_orden=1,
        )
        shared_product = Product(
            producto_producto="Producto de referencia de imagen",
            producto_slug="producto-referencia-imagen",
            producto_descripcion="",
            producto_activo=True,
            brand_options=[
                ProductBrand(
                    brand=shared_brand,
                    proma_precio_unitario=Decimal("8.00"),
                    proma_precio_costo=Decimal("5.00"),
                    proma_precio_mayor=Decimal("7.00"),
                    proma_existencia=10,
                    proma_imagen_key=original_brand_image_key,
                )
            ],
        )
        db.add(shared_product)
        db.commit()

    detail = client.get("/products/producto-con-imagen-por-marca")
    assert f'src="/media/{original_brand_image_key}"' in detail.text
    assert f'data-general-image="/media/{general_image_key}"' in detail.text
    assert f'data-image="/media/{original_brand_image_key}"' in detail.text

    edit_page = client.get(f"/admin/products/{product_id}/edit")
    assert (
        'name="brand_image_url_1" type="url" maxlength="2048" value=""'
        in edit_page.text
    )
    replaced = client.post(
        f"/admin/products/{product_id}/edit",
        data={
            "csrf": csrf_from(edit_page.text),
            "name": "Producto con imagen por marca",
            "description": "Prueba de imagen específica de marca",
            "category_id": "",
            "image_url": "",
            "marca_id": ["1"],
            "retail_price_1": "8.00",
            "stock_1": "20",
            "wholesale_price_1": "7.00",
        },
        files={
            "brand_image_file_1": (
                "replacement.png",
                png((40, 120, 60)),
                "image/png",
            )
        },
        follow_redirects=False,
    )
    assert replaced.status_code == 303
    with sessions() as db:
        product = db.get(Product, product_id)
        assert product is not None
        replacement_image_key = product.brand_options[0].proma_imagen_key
        assert product.producto_imagen_key == general_image_key
    assert replacement_image_key is not None
    assert replacement_image_key != original_brand_image_key
    assert (tmp_path / "product-images" / original_brand_image_key).exists()
    assert (tmp_path / "product-images" / replacement_image_key).exists()

    edit_page = client.get(f"/admin/products/{product_id}/edit")
    removed = client.post(
        f"/admin/products/{product_id}/edit",
        data={
            "csrf": csrf_from(edit_page.text),
            "name": "Producto con imagen por marca",
            "description": "Prueba de imagen específica de marca",
            "category_id": "",
            "image_url": "",
            "marca_id": ["1"],
            "retail_price_1": "8.00",
            "stock_1": "20",
            "wholesale_price_1": "7.00",
            "brand_remove_image_1": "on",
        },
        follow_redirects=False,
    )
    assert removed.status_code == 303
    with sessions() as db:
        product = db.get(Product, product_id)
        assert product is not None
        assert product.producto_imagen_key == general_image_key
        assert product.brand_options[0].proma_imagen_key is None
    assert not (tmp_path / "product-images" / replacement_image_key).exists()

    detail_after_removal = client.get("/products/producto-con-imagen-por-marca")
    assert f'src="/media/{general_image_key}"' in detail_after_removal.text
    assert 'data-image=""' in detail_after_removal.text

    external_url = "https://images.example.test/brand.jpg"
    edit_page = client.get(f"/admin/products/{product_id}/edit")
    external_image = client.post(
        f"/admin/products/{product_id}/edit",
        data={
            "csrf": csrf_from(edit_page.text),
            "name": "Producto con imagen por marca",
            "description": "Prueba de imagen específica de marca",
            "category_id": "",
            "image_url": "",
            "marca_id": ["1"],
            "retail_price_1": "8.00",
            "stock_1": "20",
            "wholesale_price_1": "7.00",
            "brand_image_url_1": external_url,
        },
        follow_redirects=False,
    )
    assert external_image.status_code == 303
    with sessions() as db:
        product = db.get(Product, product_id)
        assert product is not None
        assert product.producto_imagen_key == general_image_key
        assert product.brand_options[0].proma_imagen_key is None
        assert product.brand_options[0].proma_imagen_url == external_url
    external_detail = client.get("/products/producto-con-imagen-por-marca")
    assert f'src="{external_url}"' in external_detail.text
    assert f'data-image="{external_url}"' in external_detail.text


def test_catalog_search_ignores_stopwords_accents_and_separators(store):
    client, sessions = store
    with sessions() as db:
        product = db.scalar(
            select(Product).where(Product.producto_slug == "filtro-de-muestra")
        )
        assert product is not None
        product.producto_producto = "FILTRO DE ACEITE/ALTA-PRESIÓN*CON SELLO"
        product.producto_descripcion = "Repuesto de prueba"
        db.commit()

    for query in (
        "filtro aceite alta-presion sello",
        "filtro de aceite alta/presión con sello",
        "filtro*aceite alta presión",
    ):
        response = client.get("/", params={"q": query})
        assert response.status_code == 200
        assert "FILTRO DE ACEITE/ALTA-PRESIÓN*CON SELLO" in response.text
        assert "JUEGO DE HERRAMIENTAS COMPACTO" not in response.text

    stopwords_only = client.get("/", params={"q": "de la por con"})
    assert stopwords_only.status_code == 200
    assert 'class="product-card"' in stopwords_only.text


def test_catalog_search_matches_product_name_only(store):
    client, sessions = store
    with sessions() as db:
        product = db.scalar(
            select(Product).where(Product.producto_slug == "filtro-de-muestra")
        )
        assert product is not None
        product.producto_producto = "FILTRO ESPECIAL"
        product.producto_descripcion = "Repuesto de prueba ver producto"
        db.commit()

    name_match = client.get("/", params={"q": "filtro especial"})
    assert "FILTRO ESPECIAL" in name_match.text

    description_only_match = client.get("/", params={"q": "ver producto"})
    assert 'class="product-card"' not in description_only_match.text


def test_catalog_shows_one_product_with_priority_brand_price_and_brand_stock(store):
    client, sessions = store
    with sessions() as db:
        product = db.scalar(
            select(Product).where(Product.producto_slug == "filtro-de-muestra")
        )
        assert product is not None
        general = db.scalar(select(Brand).where(Brand.marca_slug == "general"))
        assert general is not None
        general.marca_orden = 2
        brand = Brand(
            marca_marca="Marca prioritaria",
            marca_slug="marca-prioritaria",
            marca_orden=0,
        )
        product.brand_options.append(
            ProductBrand(
                brand=brand,
                proma_precio_unitario=Decimal("5.25"),
                proma_precio_mayor=Decimal("4.25"),
                proma_cantidad_min_mayor=3,
                proma_existencia=6,
            )
        )
        db.commit()
        brand_id = brand.marca_id

    catalog = client.get("/")
    assert catalog.text.count('class="product-card"') == 1
    assert "$4,25" in catalog.text
    assert "Bs. 3.757,00" in catalog.text
    assert "Al detal: $5,25" in catalog.text
    assert "Diferencia detal−mayor: +$1,00 USD" in catalog.text
    assert "Ganancia potencial: 23,53%" in catalog.text
    assert "Marca prioritaria" in catalog.text
    assert 'data-cart-add' in catalog.text
    assert f'data-brand-id="{brand_id}"' in catalog.text

    detail = client.get("/products/filtro-de-muestra")
    assert "$4,25" in detail.text
    assert "Al detal: $5,25" in detail.text
    assert "Ganancia potencial: 23,53%" in detail.text
    modal_detail = client.get("/products/filtro-de-muestra/modal")
    assert modal_detail.status_code == 200
    assert "$4,25" in modal_detail.text
    assert 'id="add-to-cart-form"' in modal_detail.text
    assert 'id="quantity" name="quantity" type="number"' in modal_detail.text
    assert 'class="catalog-add-button" id="add-to-cart-button"' in modal_detail.text
    assert 'data-quantity-decrement' in modal_detail.text
    assert 'data-quantity-increment' in modal_detail.text
    added = client.post(
        "/cart/items/filtro-de-muestra",
        data={
            "csrf": csrf_from(detail.text),
            "brand_id": brand_id,
            "quantity": 3,
        },
        follow_redirects=False,
    )
    assert added.status_code == 303
    cart = client.get("/cart")
    assert "Marca prioritaria" in cart.text
    assert "$12,75" in cart.text
    assert "Bs. 11.271,00" in cart.text
    assert 'data-cart-quantity-form' in cart.text
    assert 'data-quantity-decrement' in cart.text
    assert 'data-quantity-increment' in cart.text


def test_catalog_floating_cart_shows_session_quantity_and_add_json_updates_it(store):
    client, _ = store
    empty_catalog = client.get("/")
    assert 'class="floating-cart"' in empty_catalog.text
    assert 'class="floating-cart" href="/cart" hidden' in empty_catalog.text

    product_detail = client.get("/products/filtro-de-muestra")
    added = client.post(
        "/cart/items/filtro-de-muestra",
        data={
            "csrf": csrf_from(product_detail.text),
            "brand_id": 1,
            "quantity": 2,
        },
        headers={"Accept": "application/json"},
    )
    assert added.status_code == 200
    assert added.json() == {"cart_count": 2, "product_quantity": 2}

    catalog = client.get("/")
    assert 'class="floating-cart" href="/cart" ' in catalog.text
    assert "Ver Carrito (<span class=\"floating-cart-count\"" in catalog.text
    assert "2</span>)" in catalog.text
    assert 'data-quantity="2"' in catalog.text
    assert 'data-cart-quantity' in catalog.text

    updated = client.post(
        "/cart/items/filtro-de-muestra/update",
        data={
            "csrf": csrf_from(product_detail.text),
            "brand_id": 1,
            "quantity": 4,
        },
        headers={"Accept": "application/json"},
    )
    assert updated.status_code == 200
    result = updated.json()
    assert {key: value for key, value in result.items() if key != "lines"} == {
        "cart_count": 4,
        "product_quantity": 4,
        "unit_price_usd": "7,25",
        "unit_price_ves": "6.409,00",
        "line_total_usd": "29,00",
        "line_total_ves": "25.636,00",
        "cart_total_usd": "29,00",
        "cart_total_ves": "25.636,00",
        "candidate_wholesale_total_usd": "29,00",
        "candidate_wholesale_total_ves": "25.636,00",
        "can_checkout": False,
        "wholesale_minimum_configured": False,
        "wholesale_minimum_usd": None,
        "wholesale_minimum_ves": None,
        "minimum_gap_usd": None,
        "minimum_gap_ves": None,
        "wholesale_applied": True,
    }
    assert result["lines"] == [
        {
            "slug": "filtro-de-muestra",
            "brand_id": 1,
            "unit_price_usd": "7,25",
            "unit_price_ves": "6.409,00",
            "line_total_usd": "29,00",
            "line_total_ves": "25.636,00",
            "wholesale_applied": True,
        }
    ]

    refreshed_catalog = client.get("/")
    assert 'data-quantity="4"' in refreshed_catalog.text
    assert 'value="4"' in refreshed_catalog.text

    removed = client.post(
        "/cart/items/filtro-de-muestra/remove",
        data={"csrf": csrf_from(product_detail.text), "brand_id": 1},
        headers={"Accept": "application/json"},
    )
    assert removed.status_code == 200
    assert removed.json() == {"cart_count": 0, "product_quantity": 0}
    empty_catalog = client.get("/")
    assert 'data-quantity="0"' in empty_catalog.text
    assert 'class="catalog-quantity-control" data-cart-stepper hidden' in empty_catalog.text


def test_cart_can_be_cleared_with_csrf_protection(store):
    client, _ = store
    product_detail = client.get("/products/filtro-de-muestra")
    client.post(
        "/cart/items/filtro-de-muestra",
        data={
            "csrf": csrf_from(product_detail.text),
            "brand_id": 1,
            "quantity": 2,
        },
    )

    cart_page = client.get("/cart")
    assert "filtro de muestra" in cart_page.text.lower()
    assert 'action="/cart/clear"' in cart_page.text
    denied = client.post("/cart/clear", data={"csrf": "invalid"})
    assert denied.status_code == 403

    cleared = client.post(
        "/cart/clear",
        data={"csrf": csrf_from(cart_page.text)},
        follow_redirects=False,
    )
    assert cleared.status_code == 303
    assert cleared.headers["location"] == "/cart"
    empty_cart = client.get("/cart")
    assert "Tu carrito está vacío" in empty_cart.text
    assert 'class="cart-count">0</span>' in empty_cart.text


def test_existing_session_cart_migrates_to_the_general_brand(store):
    from app.main import normalize_cart

    _, sessions = store
    with sessions() as db:
        assert normalize_cart(db, {"filtro-de-muestra": 2}) == {
            "filtro-de-muestra:1": 2
        }


def test_order_reserves_and_restores_inventory_per_brand(store):
    client, sessions = store
    configure_wholesale_minimum(sessions, Decimal("26.50"))
    with sessions() as db:
        product = db.scalar(
            select(Product).where(Product.producto_slug == "filtro-de-muestra")
        )
        assert product is not None
        brand = Brand(
            marca_marca="Otra marca",
            marca_slug="otra-marca",
            marca_orden=1,
        )
        product.brand_options.append(
            ProductBrand(
                brand=brand,
                proma_precio_unitario=Decimal("5.00"),
                proma_precio_costo=Decimal("3.00"),
                proma_precio_mayor=Decimal("4.00"),
                proma_existencia=10,
            )
        )
        db.commit()
        other_brand_id = brand.marca_id

    token = csrf_from(client.get("/products/filtro-de-muestra").text)
    client.post(
        "/cart/items/filtro-de-muestra",
        data={"csrf": token, "quantity": 2, "brand_id": 1},
    )
    client.post(
        "/cart/items/filtro-de-muestra",
        data={"csrf": token, "quantity": 3, "brand_id": other_brand_id},
    )
    checkout = client.get("/checkout")
    created = client.post(
        "/orders",
        data={
            "csrf": csrf_from(checkout.text),
            "customer_name": "Cliente",
            "customer_phone": "+584120000001",
            "delivery_method": "pickup",
            "delivery_address": "",
            "customer_notes": "",
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    with sessions() as db:
        variants = {
            item.marca_id: item.proma_existencia
            for item in db.scalars(select(ProductBrand)).all()
        }
        order = db.scalar(select(Order))
        assert variants[1] == 38
        assert variants[other_brand_id] == 7
        assert order is not None
        assert order.orden_exchange_rate == Decimal("884.000000")
        assert {item.brand_name for item in order.items} == {"General", "Otra marca"}
        order_url = created.headers["location"]

    with sessions() as db:
        rate = db.get(ExchangeRate, 1)
        assert rate is not None
        rate.tasa_usd_ves = Decimal("900.000000")
        db.commit()
    tracked_order = client.get(order_url)
    assert "$26,50" in tracked_order.text
    assert "Bs. 23.426,00" in tracked_order.text
    assert "884,00 Bs/USD" in tracked_order.text
    assert "Pendiente" in tracked_order.text
    assert "Pending" not in tracked_order.text

    token = csrf_from(client.get("/admin/login").text)
    login = client.post(
        "/admin/login",
        data={
            "csrf": token,
            "username": "store-admin",
            "password": "test-password-with-14-chars",
        },
        follow_redirects=False,
    )
    assert login.status_code == 303
    order_detail = client.get(f"/admin/orders/{order.orden_id}")
    cancelled = client.post(
        f"/admin/orders/{order.orden_id}/status",
        data={"csrf": csrf_from(order_detail.text), "new_status": "cancelled"},
        follow_redirects=False,
    )
    assert cancelled.status_code == 303
    with sessions() as db:
        variants = {
            item.marca_id: item.proma_existencia
            for item in db.scalars(select(ProductBrand)).all()
        }
        assert variants[1] == 40
        assert variants[other_brand_id] == 10


def test_admin_can_manage_brands_and_cannot_delete_assigned_brand(store):
    client, sessions = store
    login_page = client.get("/admin/login")
    login = client.post(
        "/admin/login",
        data={
            "csrf": csrf_from(login_page.text),
            "username": "store-admin",
            "password": "test-password-with-14-chars",
        },
        follow_redirects=False,
    )
    assert login.status_code == 303

    page = client.get("/admin/brands")
    created = client.post(
        "/admin/brands",
        data={"csrf": csrf_from(page.text), "name": "Marca nueva", "order": 2},
        follow_redirects=False,
    )
    assert created.status_code == 303
    with sessions() as db:
        brand = db.scalar(select(Brand).where(Brand.marca_slug == "marca-nueva"))
        assert brand is not None
        assert brand.marca_marca == "MARCA NUEVA"
        brand_id = brand.marca_id

    page = client.get("/admin/brands")
    edited = client.post(
        f"/admin/brands/{brand_id}/edit",
        data={
            "csrf": csrf_from(page.text),
            "name": "Marca editada",
            "order": 1,
        },
        follow_redirects=False,
    )
    assert edited.status_code == 303
    with sessions() as db:
        brand = db.get(Brand, brand_id)
        assert brand is not None
        assert brand.marca_marca == "MARCA EDITADA"
    products_page = client.get("/admin/products")
    created_product = client.post(
        "/admin/products",
        data={
            "csrf": csrf_from(products_page.text),
            "name": "Producto con marcas",
            "description": "Descripción",
            "category_id": "",
            "image_url": "",
            "marca_id": ["1", str(brand_id)],
            "retail_price_1": "8.00",
            "stock_1": "20",
            "wholesale_price_1": "7.00",
            "wholesale_min_quantity_1": "",
            f"retail_price_{brand_id}": "6.00",
            f"stock_{brand_id}": "7",
            f"wholesale_price_{brand_id}": "5.00",
            f"wholesale_min_quantity_{brand_id}": "4",
        },
        follow_redirects=False,
    )
    assert created_product.status_code == 303
    duplicate_product = client.post(
        "/admin/products",
        data={
            "csrf": csrf_from(products_page.text),
            "name": "  producto CON marcas ",
            "description": "Mismo nombre, aunque cambie la marca o categoría",
            "category_id": "1",
            "image_url": "",
            "marca_id": ["1"],
            "retail_price_1": "8.00",
            "stock_1": "1",
            "wholesale_price_1": "7.00",
            "wholesale_min_quantity_1": "",
        },
        follow_redirects=False,
    )
    assert duplicate_product.status_code == 422
    assert "Ya existe un producto con ese nombre." in duplicate_product.text
    with sessions() as db:
        product = db.scalar(
            select(Product).where(Product.producto_slug == "producto-con-marcas")
        )
        assert product is not None
        assert product.producto_producto == "PRODUCTO CON MARCAS"
        assert {option.marca_id for option in product.brand_options} == {1, brand_id}
        option_by_brand = {
            option.marca_id: option for option in product.brand_options
        }
        assert option_by_brand[brand_id].proma_precio_mayor == Decimal("5.00")
        assert option_by_brand[brand_id].proma_existencia == 7
        existing_product_id = product.producto_id
    edit_page = client.get(f"/admin/products/{existing_product_id}/edit")
    duplicate_edit = client.post(
        f"/admin/products/{existing_product_id}/edit",
        data={
            "csrf": csrf_from(edit_page.text),
            "name": "Filtro de muestra",
            "description": "Descripción",
            "category_id": "",
            "image_url": "",
            "marca_id": ["1"],
            "retail_price_1": "8.00",
            "stock_1": "20",
            "wholesale_price_1": "7.00",
            "wholesale_min_quantity_1": "",
        },
        follow_redirects=False,
    )
    assert duplicate_edit.status_code == 422
    assert "Ya existe un producto con ese nombre." in duplicate_edit.text
    with sessions() as db:
        product = db.scalar(
            select(Product).where(Product.producto_slug == "filtro-de-muestra")
        )
        brand = db.get(Brand, brand_id)
        assert product is not None and brand is not None
        product.brand_options.append(
            ProductBrand(
                brand=brand,
                proma_precio_unitario=Decimal("6.00"),
                proma_existencia=5,
            )
        )
        db.commit()

    page = client.get("/admin/brands")
    denied = client.post(
        f"/admin/brands/{brand_id}/delete",
        data={"csrf": csrf_from(page.text)},
        follow_redirects=False,
    )
    assert denied.status_code == 409


def test_cart_uses_server_side_wholesale_pricing_and_requires_csrf(store):
    client, sessions = store
    configure_wholesale_minimum(sessions, Decimal("43.50"))
    response = client.get("/products/filtro-de-muestra")
    token = csrf_from(response.text)

    denied = client.post(
        "/cart/items/filtro-de-muestra",
        data={"csrf": "invalid", "quantity": 6, "brand_id": 1},
    )
    assert denied.status_code == 403

    added = client.post(
        "/cart/items/filtro-de-muestra",
        data={"csrf": token, "quantity": 6, "brand_id": 1},
        follow_redirects=False,
    )
    assert added.status_code == 303

    cart = client.get("/cart")
    assert "$43,50" in cart.text
    assert "Mayor: $7,25" in cart.text
    assert (
        '<p class="minimum-status minimum-status-reached" data-wholesale-status role="status">'
        "<strong data-wholesale-status-message>El monto mínimo está alcanzado"
        in cart.text
    )


def test_storefront_and_order_use_prices_adjusted_by_parallel_to_bcv(store):
    client, sessions = store
    with sessions() as db:
        rates = db.get(ExchangeRate, 1)
        assert rates is not None
        rates.tasa_usd_ves = Decimal("884.000000")
        rates.tasa_usd_ves_paralela = Decimal("1768.000000")
        db.commit()
    configure_wholesale_minimum(sessions, Decimal("29.00"))

    product_page = client.get("/products/filtro-de-muestra")
    assert "$14,50" in product_page.text
    assert "Al detal: $17,00" in product_page.text

    added = client.post(
        "/cart/items/filtro-de-muestra",
        data={
            "csrf": csrf_from(product_page.text),
            "brand_id": 1,
            "quantity": 2,
        },
        follow_redirects=False,
    )
    assert added.status_code == 303
    cart_page = client.get("/cart")
    assert "$29,00" in cart_page.text
    assert "Bs. 25.636,00" in cart_page.text

    checkout = client.get("/checkout")
    created = client.post(
        "/orders",
        data={
            "csrf": csrf_from(checkout.text),
            "customer_name": "Cliente",
            "customer_phone": "+584120000001",
            "delivery_method": "pickup",
            "delivery_address": "",
            "customer_notes": "",
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    with sessions() as db:
        order = db.scalar(select(Order))
        assert order is not None
        assert order.orden_total == Decimal("29.00")
        assert order.items[0].unit_price == Decimal("14.50")


def test_wholesale_price_is_always_used_and_minimum_blocks_checkout(store):
    client, sessions = store
    configure_wholesale_minimum(sessions, Decimal("16.00"))
    with sessions() as db:
        brand = db.scalar(select(Brand).where(Brand.marca_slug == "general"))
        category = db.scalar(
            select(Category).where(Category.categoria_slug == "mantenimiento")
        )
        assert brand is not None
        product = Product(
            producto_producto="Segundo producto",
            producto_slug="segundo-producto",
            producto_descripcion="Segundo artículo de prueba",
            producto_activo=True,
            categories=[category] if category is not None else [],
            brand_options=[
                ProductBrand(
                    brand=brand,
                    proma_precio_unitario=Decimal("9.50"),
                    proma_precio_costo=Decimal("4.00"),
                    proma_precio_mayor=Decimal("8.00"),
                    proma_cantidad_min_mayor=20,
                    proma_existencia=10,
                )
            ],
        )
        db.add(product)
        db.commit()

    token = csrf_from(client.get("/products/filtro-de-muestra").text)
    client.post(
        "/cart/items/filtro-de-muestra",
        data={"csrf": token, "quantity": 1, "brand_id": 1},
    )
    client.post(
        "/cart/items/segundo-producto",
        data={"csrf": token, "quantity": 1, "brand_id": 1},
    )

    below_wholesale_total = client.post(
        "/cart/items/filtro-de-muestra/update",
        data={"csrf": token, "quantity": 1, "brand_id": 1},
        headers={"accept": "application/json"},
    )
    assert below_wholesale_total.status_code == 200
    assert below_wholesale_total.json()["cart_total_usd"] == "15,25"
    assert (
        below_wholesale_total.json()["candidate_wholesale_total_usd"] == "15,25"
    )
    assert all(
        line["wholesale_applied"]
        for line in below_wholesale_total.json()["lines"]
    )
    assert below_wholesale_total.json()["can_checkout"] is False
    below_minimum_cart = client.get("/cart")
    assert (
        '<p class="minimum-status minimum-status-pending" data-wholesale-status role="status">'
        "<strong data-wholesale-status-message>Faltan $0,75 USD"
        in below_minimum_cart.text
    )
    assert client.get("/checkout", follow_redirects=False).status_code == 303
    rejected = client.post(
        "/orders",
        data={
            "csrf": token,
            "customer_name": "Cliente",
            "customer_phone": "+584120000001",
            "delivery_method": "pickup",
            "delivery_address": "",
            "customer_notes": "",
        },
    )
    assert rejected.status_code == 409

    configure_wholesale_minimum(sessions, Decimal("15.25"))
    at_threshold = client.post(
        "/cart/items/filtro-de-muestra/update",
        data={"csrf": token, "quantity": 1, "brand_id": 1},
        headers={"accept": "application/json"},
    )
    assert at_threshold.status_code == 200
    assert at_threshold.json()["cart_total_usd"] == "15,25"
    assert at_threshold.json()["candidate_wholesale_total_usd"] == "15,25"
    assert len(at_threshold.json()["lines"]) == 2
    assert at_threshold.json()["can_checkout"] is True
    at_threshold_cart = client.get("/cart")
    assert "minimum-status-reached" in at_threshold_cart.text
    assert all(line["wholesale_applied"] for line in at_threshold.json()["lines"])
    assert client.get("/checkout").status_code == 200


def test_order_snapshots_wholesale_price_and_reserves_stock(store):
    client, sessions = store
    configure_wholesale_minimum(sessions, Decimal("43.50"))
    token = csrf_from(client.get("/products/filtro-de-muestra").text)
    client.post(
        "/cart/items/filtro-de-muestra",
        data={"csrf": token, "quantity": 6, "brand_id": 1},
    )
    checkout = client.get("/checkout")
    token = csrf_from(checkout.text)

    created = client.post(
        "/orders",
        data={
            "csrf": token,
            "customer_name": "Cliente de prueba",
            "customer_phone": "+584120000001",
            "delivery_method": "pickup",
            "delivery_address": "",
            "customer_notes": "",
        },
        follow_redirects=False,
    )

    assert created.status_code == 303
    token_path = urlparse(created.headers["location"]).path
    tracking = client.get(token_path)
    assert tracking.status_code == 200
    assert "DRM-" in tracking.text
    assert "Consultar por WhatsApp" in tracking.text
    assert tracking.headers["Cache-Control"] == "no-store"
    with sessions() as db:
        order = db.scalar(select(Order))
        product = db.scalar(
            select(Product).where(Product.producto_slug == "filtro-de-muestra")
        )
        option = db.scalar(select(ProductBrand))
        assert order is not None
        assert order.orden_total == Decimal("43.50")
        assert order.items[0].unit_price == Decimal("7.25")
        assert option is not None and option.proma_existencia == 34


def test_order_rejects_missing_shipping_address_without_creating_order(store):
    client, sessions = store
    token = csrf_from(client.get("/products/filtro-de-muestra").text)
    client.post(
        "/cart/items/filtro-de-muestra",
        data={"csrf": token, "quantity": 1, "brand_id": 1},
    )
    checkout = client.get("/checkout")
    token = csrf_from(checkout.text)

    response = client.post(
        "/orders",
        data={
            "csrf": token,
            "customer_name": "Cliente",
            "customer_phone": "+584120000001",
            "delivery_method": "shipping",
            "delivery_address": "",
            "customer_notes": "",
        },
    )

    assert response.status_code == 422
    with sessions() as db:
        assert db.scalar(select(Order)) is None
        product = db.scalar(
            select(Product).where(Product.producto_slug == "filtro-de-muestra")
        )
        option = db.scalar(select(ProductBrand))
        assert option is not None and option.proma_existencia == 40


def test_order_total_supports_maximum_product_price_and_quantity(store):
    client, sessions = store
    with sessions() as db:
        product = db.scalar(
            select(Product).where(Product.producto_slug == "filtro-de-muestra")
        )
        option = db.scalar(select(ProductBrand))
        assert product is not None
        assert option is not None
        option.proma_precio_unitario = Decimal("9999999999.99")
        option.proma_precio_mayor = Decimal("9999999999.99")
        option.proma_cantidad_min_mayor = None
        option.proma_existencia = 99
        db.commit()
    configure_wholesale_minimum(sessions, Decimal("989999999999.01"))

    token = csrf_from(client.get("/products/filtro-de-muestra").text)
    client.post(
        "/cart/items/filtro-de-muestra",
        data={"csrf": token, "quantity": 99, "brand_id": 1},
    )
    checkout = client.get("/checkout")
    response = client.post(
        "/orders",
        data={
            "csrf": csrf_from(checkout.text),
            "customer_name": "Cliente",
            "customer_phone": "+584120000001",
            "delivery_method": "pickup",
            "delivery_address": "",
            "customer_notes": "",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    with sessions() as db:
        order = db.scalar(select(Order))
        assert order is not None
        assert order.orden_total == Decimal("989999999999.01")


def test_admin_login_product_edit_and_cancel_releases_reserved_stock(store):
    client, sessions = store
    assert client.get("/admin", follow_redirects=False).status_code == 303

    login = client.get("/admin/login")
    response = client.post(
        "/admin/login",
        data={
            "csrf": csrf_from(login.text),
            "username": "store-admin",
            "password": "test-password-with-14-chars",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert client.get("/admin/products").status_code == 200

    with sessions() as db:
        product = db.scalar(
            select(Product).where(Product.producto_slug == "filtro-de-muestra")
        )
        assert product is not None
        option = db.scalar(select(ProductBrand))
        assert option is not None
        option.proma_existencia = 34
        brand = db.scalar(select(Brand))
        assert brand is not None
        order = Order(
            orden_reference="DRM-TEST0001",
            orden_tracking_token_hash="0" * 64,
            orden_status="pending",
            orden_customer_name="Cliente de prueba",
            orden_customer_phone="+584120000001",
            orden_delivery_method="pickup",
            orden_currency="USD",
            orden_total=Decimal("43.50"),
            orden_exchange_rate=Decimal("884.000000"),
        )
        order.items.append(
            OrderItem(
                product_id=product.producto_id,
                brand_id=brand.marca_id,
                brand_name=brand.marca_marca,
                product_name=product.producto_producto,
                quantity=6,
                unit_price=Decimal("7.25"),
            )
        )
        db.add(order)
        db.commit()
        order_id = order.orden_id
        product_id = product.producto_id

    edit = client.get(f"/admin/products/{product_id}/edit")
    assert edit.status_code == 200
    updated = client.post(
        f"/admin/products/{product_id}/edit",
        data={
            "csrf": csrf_from(edit.text),
            "name": "Filtro de muestra actualizado",
            "description": "Descripción propia",
            "category_id": "1",
            "marca_id": str(brand.marca_id),
            f"retail_price_{brand.marca_id}": "9.25",
            f"cost_price_{brand.marca_id}": "6.40",
            f"stock_{brand.marca_id}": "34",
            f"wholesale_price_{brand.marca_id}": "7.75",
            f"wholesale_min_quantity_{brand.marca_id}": "5",
            "image_url": "",
        },
        follow_redirects=False,
    )
    assert updated.status_code == 303

    detail = client.get(f"/admin/orders/{order_id}")
    cancelled = client.post(
        f"/admin/orders/{order_id}/status",
        data={"csrf": csrf_from(detail.text), "new_status": "cancelled"},
        follow_redirects=False,
    )
    assert cancelled.status_code == 303

    with sessions() as db:
        product = db.scalar(
            select(Product).where(Product.producto_id == product_id)
        )
        order = db.scalar(select(Order).where(Order.orden_id == order_id))
        assert product is not None
        assert product.producto_producto == "FILTRO DE MUESTRA ACTUALIZADO"
        option = db.scalar(select(ProductBrand))
        assert option is not None
        assert option.proma_precio_costo == Decimal("6.40")
        assert option.proma_cantidad_min_mayor == 6
        assert option.proma_existencia == 40
        assert order is not None and order.orden_status == "cancelled"


def test_admin_updates_exchange_rate_and_customer_sees_both_currencies(store):
    client, _ = store
    login_page = client.get("/admin/login")
    login = client.post(
        "/admin/login",
        data={
            "csrf": csrf_from(login_page.text),
            "username": "store-admin",
            "password": "test-password-with-14-chars",
        },
        follow_redirects=False,
    )
    assert login.status_code == 303

    dashboard = client.get("/admin")
    assert "Tasas USD/VES" in dashboard.text
    assert "Tasa BCV (Bs/USD)" in dashboard.text
    assert "Tasa paralela (Bs/USD)" in dashboard.text

    rate_page = client.get("/admin/exchange-rate")
    assert "884,000000" in rate_page.text
    assert "884,000000" in rate_page.text
    assert "Tasas de cambio" in rate_page.text
    assert "Tasa (Bs por 1 USD) BCV" in rate_page.text
    assert "Tasa (Bs por 1 USD) Paralela" in rate_page.text
    updated = client.post(
        "/admin/exchange-rate",
        data={
            "csrf": csrf_from(rate_page.text),
            "rate": "900.125000",
            "parallel_rate": "1200.500000",
        },
        follow_redirects=False,
    )
    assert updated.status_code == 303
    with store[1]() as db:
        rates = db.get(ExchangeRate, 1)
        assert rates is not None
        assert rates.tasa_usd_ves == Decimal("900.125000")
        assert rates.tasa_usd_ves_paralela == Decimal("1200.500000")

    detail = client.get("/products/filtro-de-muestra")
    assert "$9,67" in detail.text
    assert "Bs. 8.704,21" in detail.text
    assert "Al detal: $11,34" in detail.text
    assert "Bs. 10.207,42" in detail.text

    invalid_page = client.get("/admin/exchange-rate")
    invalid = client.post(
        "/admin/exchange-rate",
        data={
            "csrf": csrf_from(invalid_page.text),
            "rate": "0",
            "parallel_rate": "1200.500000",
        },
        follow_redirects=False,
    )
    assert invalid.status_code == 422
    assert "mayores que cero" in invalid.text

    invalid_parallel_page = client.get("/admin/exchange-rate")
    invalid_parallel = client.post(
        "/admin/exchange-rate",
        data={
            "csrf": csrf_from(invalid_parallel_page.text),
            "rate": "910.000000",
            "parallel_rate": "0",
        },
        follow_redirects=False,
    )
    assert invalid_parallel.status_code == 422
    with store[1]() as db:
        rates = db.get(ExchangeRate, 1)
        assert rates is not None
        assert rates.tasa_usd_ves == Decimal("900.125000")
        assert rates.tasa_usd_ves_paralela == Decimal("1200.500000")


def test_tracking_token_does_not_expose_order_without_high_entropy_token(store):
    client, _ = store

    assert client.get("/orders/not-a-valid-token").status_code == 404


def test_product_brand_prices_cannot_be_below_cost(store):
    client, sessions = store
    login_page = client.get("/admin/login")
    login = client.post(
        "/admin/login",
        data={
            "csrf": csrf_from(login_page.text),
            "username": "store-admin",
            "password": "test-password-with-14-chars",
        },
        follow_redirects=False,
    )
    assert login.status_code == 303

    products_page = client.get("/admin/products")
    invalid_retail = client.post(
        "/admin/products",
        data={
            "csrf": csrf_from(products_page.text),
            "name": "Producto con detal menor",
            "description": "",
            "category_id": "1",
            "image_url": "",
            "marca_id": "1",
            "cost_price_1": "10.00",
            "retail_price_1": "9.99",
            "stock_1": "20",
            "wholesale_price_1": "",
            "wholesale_min_quantity_1": "",
        },
    )
    assert invalid_retail.status_code == 422
    assert "precio al detal" in invalid_retail.text

    products_page = client.get("/admin/products")
    invalid_wholesale = client.post(
        "/admin/products",
        data={
            "csrf": csrf_from(products_page.text),
            "name": "Producto con mayor menor",
            "description": "",
            "category_id": "1",
            "image_url": "",
            "marca_id": "1",
            "cost_price_1": "10.00",
            "retail_price_1": "12.00",
            "stock_1": "20",
            "wholesale_price_1": "9.99",
            "wholesale_min_quantity_1": "5",
        },
    )
    assert invalid_wholesale.status_code == 422
    assert "precio mayorista" in invalid_wholesale.text

    valid_page = client.get("/admin/products")
    valid = client.post(
        "/admin/products",
        data={
            "csrf": csrf_from(valid_page.text),
            "name": "Producto con precios validos",
            "description": "",
            "category_id": "1",
            "image_url": "",
            "marca_id": "1",
            "cost_price_1": "10.00",
            "retail_price_1": "12.00",
            "stock_1": "20",
            "wholesale_price_1": "11.00",
            "wholesale_min_quantity_1": "5",
        },
        follow_redirects=False,
    )
    assert valid.status_code == 303

    with sessions() as db:
        product = db.scalar(
            select(Product).where(Product.producto_slug == "producto-con-precios-validos")
        )
        assert product is not None
        option = product.brand_options[0]
        assert option.proma_precio_costo == Decimal("10.00")
        assert option.proma_precio_unitario == Decimal("12.00")
        assert option.proma_precio_mayor == Decimal("11.00")

    missing_wholesale = client.post(
        "/admin/products",
        data={
            "csrf": csrf_from(valid_page.text),
            "name": "Producto sin precio mayorista",
            "description": "",
            "category_id": "1",
            "image_url": "",
            "marca_id": "1",
            "cost_price_1": "5.00",
            "retail_price_1": "8.00",
            "stock_1": "20",
            "wholesale_price_1": "",
            "wholesale_min_quantity_1": "",
        },
    )
    assert missing_wholesale.status_code == 422
    assert "precio mayorista" in missing_wholesale.text
    assert "es obligatorio" in missing_wholesale.text


def test_admin_can_manage_system_parameters(store):
    client, sessions = store
    assert client.get("/admin/parameters", follow_redirects=False).status_code == 303

    login_page = client.get("/admin/login")
    login = client.post(
        "/admin/login",
        data={
            "csrf": csrf_from(login_page.text),
            "username": "store-admin",
            "password": "test-password-with-14-chars",
        },
        follow_redirects=False,
    )
    assert login.status_code == 303

    dashboard = client.get("/admin")
    assert 'href="/admin/parameters"' in dashboard.text
    parameters_page = client.get("/admin/parameters")
    assert "Parámetros del sistema" in parameters_page.text
    assert all(
        data_type in parameters_page.text
        for data_type in ("NUMBER", "STRING", "DATETIME", "BOOLEAN")
    )

    invalid_type = client.post(
        "/admin/parameters",
        data={
            "csrf": csrf_from(parameters_page.text),
            "group": "GENERAL",
            "sequence": "1",
            "name": "timeout",
            "value": "30",
            "data_type": "INVALID",
        },
    )
    assert invalid_type.status_code == 422

    invalid_wholesale_amount = client.post(
        "/admin/parameters",
        data={
            "csrf": csrf_from(parameters_page.text),
            "group": "MINMONMAYR",
            "sequence": "1",
            "name": "Wholesale minimum",
            "value": "not-a-number",
            "data_type": "NUMBER",
        },
    )
    assert invalid_wholesale_amount.status_code == 422

    valid_wholesale_amount = client.post(
        "/admin/parameters",
        data={
            "csrf": csrf_from(parameters_page.text),
            "group": "MINMONMAYR",
            "sequence": "1",
            "name": "Wholesale minimum",
            "value": "51.25",
            "data_type": "NUMBER",
        },
        follow_redirects=False,
    )
    assert valid_wholesale_amount.status_code == 303

    created = client.post(
        "/admin/parameters",
        data={
            "csrf": csrf_from(parameters_page.text),
            "group": "GENERAL",
            "sequence": "1",
            "name": "timeout",
            "value": "30",
            "data_type": "NUMBER",
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    with sessions() as db:
        parameter = db.scalar(
            select(SystemParameter).where(
                SystemParameter.parametro_parametro == "timeout"
            )
        )
        assert parameter is not None
        assert parameter.parametro_grupo == "GENERAL"
        assert parameter.parametro_secuencia == 1
        assert parameter.parametro_valor == "30"
        assert parameter.parametro_tipodato == "NUMBER"
        parameter_id = parameter.parametro_id

    duplicate_sequence = client.post(
        "/admin/parameters",
        data={
            "csrf": csrf_from(client.get("/admin/parameters").text),
            "group": "GENERAL",
            "sequence": "1",
            "name": "another-timeout",
            "value": "60",
            "data_type": "NUMBER",
        },
    )
    assert duplicate_sequence.status_code == 409

    second_parameter = client.post(
        "/admin/parameters",
        data={
            "csrf": csrf_from(client.get("/admin/parameters").text),
            "group": "GENERAL",
            "sequence": "2",
            "name": "enabled",
            "value": "true",
            "data_type": "BOOLEAN",
        },
        follow_redirects=False,
    )
    assert second_parameter.status_code == 303
    with sessions() as db:
        second = db.scalar(
            select(SystemParameter).where(
                SystemParameter.parametro_parametro == "enabled"
            )
        )
        assert second is not None
        second_parameter_id = second.parametro_id

    parameters_page = client.get("/admin/parameters")
    edited = client.post(
        f"/admin/parameters/{parameter_id}/edit",
        data={
            "csrf": csrf_from(parameters_page.text),
            "group": "GLOBAL",
            "sequence": "3",
            "name": "timeout",
            "value": "30",
            "data_type": "BOOLEAN",
        },
        follow_redirects=False,
    )
    assert edited.status_code == 303
    with sessions() as db:
        parameter = db.get(SystemParameter, parameter_id)
        assert parameter is not None
        assert parameter.parametro_grupo == "GLOBAL"
        assert parameter.parametro_secuencia == 3
        assert parameter.parametro_parametro == "timeout"
        assert parameter.parametro_valor == "30"
        assert parameter.parametro_tipodato == "BOOLEAN"

    parameters_page = client.get("/admin/parameters")
    conflicting_edit = client.post(
        f"/admin/parameters/{parameter_id}/edit",
        data={
            "csrf": csrf_from(parameters_page.text),
            "group": "GENERAL",
            "sequence": "2",
            "name": "timeout",
            "value": "30",
            "data_type": "BOOLEAN",
        },
    )
    assert conflicting_edit.status_code == 409

    deleted = client.post(
        f"/admin/parameters/{second_parameter_id}/delete",
        data={"csrf": csrf_from(parameters_page.text)},
        follow_redirects=False,
    )
    assert deleted.status_code == 303
    with sessions() as db:
        assert db.get(SystemParameter, second_parameter_id) is None


def test_admin_can_edit_and_delete_unused_categories(store):
    client, sessions = store
    login_page = client.get("/admin/login")
    login = client.post(
        "/admin/login",
        data={
            "csrf": csrf_from(login_page.text),
            "username": "store-admin",
            "password": "test-password-with-14-chars",
        },
        follow_redirects=False,
    )
    assert login.status_code == 303

    categories_page = client.get("/admin/categories")
    category_id = 1
    edited = client.post(
        f"/admin/categories/{category_id}/edit",
        data={
            "csrf": csrf_from(categories_page.text),
            "name": "Repuestos",
            "order": "3",
        },
        follow_redirects=False,
    )
    assert edited.status_code == 303

    with sessions() as db:
        category = db.get(Category, category_id)
        assert category is not None
        assert category.categoria_categoria == "REPUESTOS"
        assert category.categoria_slug == "repuestos"
        assert category.categoria_orden == 3

    categories_page = client.get("/admin/categories")
    denied = client.post(
        f"/admin/categories/{category_id}/delete",
        data={"csrf": csrf_from(categories_page.text)},
        follow_redirects=False,
    )
    assert denied.status_code == 409
    assert "asignada a productos" in denied.text

    unused_page = client.get("/admin/categories")
    created = client.post(
        "/admin/categories",
        data={
            "csrf": csrf_from(unused_page.text),
            "name": "Sin uso",
        },
        follow_redirects=False,
    )
    assert created.status_code == 303

    with sessions() as db:
        unused = db.scalar(
            select(Category).where(Category.categoria_slug == "sin-uso")
        )
        assert unused is not None
        assert unused.categoria_categoria == "SIN USO"
        unused_id = unused.categoria_id

    unused_page = client.get("/admin/categories")
    deleted = client.post(
        f"/admin/categories/{unused_id}/delete",
        data={"csrf": csrf_from(unused_page.text)},
        follow_redirects=False,
    )
    assert deleted.status_code == 303

    with sessions() as db:
        assert db.get(Category, unused_id) is None
