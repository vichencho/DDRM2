from contextlib import asynccontextmanager
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import logging
import re
import secrets
import unicodedata

from fastapi import Depends, FastAPI, Form, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, or_, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.middleware.sessions import SessionMiddleware

from app.config import Settings, get_settings
from app.db import make_engine, make_session_factory
from app.images import MAX_IMAGE_BYTES, delete_image, normalize_image, store_image
from app.models import (
    AdminUser,
    Brand,
    Category,
    ExchangeRate,
    Order,
    OrderItem,
    Product,
    ProductBrand,
    SystemParameter,
)
from app.pricing import (
    adjusted_price,
    customer_price_comparison,
    line_total,
    unit_price,
    wholesale_cart_total,
)
from app.security import (
    csrf_token,
    current_admin,
    hash_password,
    issue_tracking_token,
    tracking_token_digest,
    verify_csrf,
    verify_password,
    whatsapp_link,
)
from app.slugs import slugify

templates = Jinja2Templates(directory="app/templates")
logger = logging.getLogger(__name__)
ORDER_STATUS_LABELS = {
    "pending": "Pendiente",
    "confirmed": "Confirmado",
    "fulfilled": "Entregado",
    "cancelled": "Cancelado",
}
STATUSES = set(ORDER_STATUS_LABELS)
SYSTEM_PARAMETER_TYPES = {"NUMBER", "STRING", "DATETIME", "BOOLEAN"}
DELIVERY_METHODS = {"pickup", "shipping"}
MAX_CART_LINES = 12
MAX_LINE_QUANTITY = 99
SEARCH_STOP_WORDS = {
    "a",
    "con",
    "de",
    "el",
    "en",
    "la",
    "los",
    "para",
    "por",
    "un",
    "una",
}


def product_image_url(product: Product) -> str | None:
    if product.producto_imagen_key:
        return f"/media/{product.producto_imagen_key}"
    return product.producto_imagen_url


def product_brand_image_url(option: ProductBrand) -> str | None:
    if option.proma_imagen_key:
        return f"/media/{option.proma_imagen_key}"
    return option.proma_imagen_url


templates.env.globals["product_image_url"] = product_image_url
templates.env.globals["product_brand_image_url"] = product_brand_image_url
templates.env.globals["customer_price_comparison"] = customer_price_comparison
templates.env.globals["adjusted_price"] = adjusted_price


def order_status_label(value: str) -> str:
    return ORDER_STATUS_LABELS[value]


def purchasable_brand_options(product: Product) -> list[ProductBrand]:
    return sorted(
        (
            option
            for option in product.brand_options
            if option.proma_precio_mayor is not None
        ),
        key=lambda option: (option.brand.marca_orden, option.marca_id),
    )


async def read_product_image(form, field_name: str = "image_file") -> bytes | None:
    upload = form.get(field_name)
    if upload is None:
        return None
    if not isinstance(upload, UploadFile):
        raise ValueError("El archivo de imagen no es válido.")
    if not upload.filename:
        await upload.close()
        return None
    try:
        content = await upload.read(MAX_IMAGE_BYTES + 1)
    finally:
        await upload.close()
    return await run_in_threadpool(normalize_image, content)


def remove_product_image(media_root: str, image_key: str | None) -> None:
    if image_key is None:
        return
    try:
        delete_image(media_root, image_key)
    except OSError:
        logger.exception("Could not remove product image %s", image_key)


def remove_unreferenced_product_images(
    db: Session, media_root: str, image_keys: set[str]
) -> None:
    if not image_keys:
        return
    try:
        referenced_keys = set(
            db.scalars(
                select(Product.producto_imagen_key).where(
                    Product.producto_imagen_key.in_(image_keys)
                )
            )
        )
        referenced_keys.update(
            db.scalars(
                select(ProductBrand.proma_imagen_key).where(
                    ProductBrand.proma_imagen_key.in_(image_keys)
                )
            )
        )
    except SQLAlchemyError:
        logger.exception("Could not check references for product images")
        return
    for image_key in image_keys - referenced_keys:
        remove_product_image(media_root, image_key)


def normalize_search_query(value: str) -> list[str]:
    normalized_chars = []
    for char in value.lower():
        if char == "ñ":
            normalized_chars.append(char)
        else:
            normalized_chars.extend(
                part
                for part in unicodedata.normalize("NFD", char)
                if not unicodedata.combining(part)
            )
    normalized = "".join(normalized_chars)
    tokens = re.sub(r"[\W_]+", " ", normalized, flags=re.UNICODE).split()
    return [token for token in tokens if token not in SEARCH_STOP_WORDS]


def normalized_search_column(column):
    normalized = column
    accent_map = (
        ("á", "a"),
        ("à", "a"),
        ("ä", "a"),
        ("â", "a"),
        ("ã", "a"),
        ("é", "e"),
        ("è", "e"),
        ("ë", "e"),
        ("ê", "e"),
        ("í", "i"),
        ("ì", "i"),
        ("ï", "i"),
        ("î", "i"),
        ("ó", "o"),
        ("ò", "o"),
        ("ö", "o"),
        ("ô", "o"),
        ("õ", "o"),
        ("ú", "u"),
        ("ù", "u"),
        ("ü", "u"),
        ("û", "u"),
    )
    uppercase_accent_map = tuple(
        (accented.upper(), plain) for accented, plain in accent_map
    )
    for accented, plain in accent_map + uppercase_accent_map:
        normalized = func.replace(normalized, accented, plain)
    normalized = func.lower(normalized)
    for separator in ("-", "/", "*", "_"):
        normalized = func.replace(normalized, separator, " ")
    return normalized


def money(value: Decimal) -> str:
    formatted = f"{Decimal(value):,.2f}"
    return formatted.translate(str.maketrans({",": ".", ".": ","}))


def bolivars(value: Decimal, rate: Decimal) -> str:
    amount = (Decimal(value) * Decimal(rate)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return money(amount)


def rate_format(value: Decimal) -> str:
    formatted = f"{Decimal(value):,.6f}"
    return formatted.translate(str.maketrans({",": ".", ".": ","}))


def customer_rate_format(value: Decimal) -> str:
    rounded = Decimal(value).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return money(rounded)


def current_exchange_rate(db: Session) -> Decimal:
    rate = db.get(ExchangeRate, 1)
    if rate is None:
        raise HTTPException(
            status_code=503,
            detail="La tasa de cambio USD/VES no está configurada.",
        )
    return rate.tasa_usd_ves


def current_price_factor(db: Session) -> Decimal:
    rate = db.get(ExchangeRate, 1)
    if rate is None:
        raise HTTPException(
            status_code=503,
            detail="Las tasas de cambio USD/VES no están configuradas.",
        )
    return rate.tasa_usd_ves_paralela / rate.tasa_usd_ves


def wholesale_cart_minimum(db: Session) -> Decimal | None:
    parameter = db.scalar(
        select(SystemParameter).where(
            SystemParameter.parametro_grupo == "MINMONMAYR",
            SystemParameter.parametro_secuencia == 1,
        )
    )
    if parameter is None:
        return None
    if parameter.parametro_tipodato != "NUMBER" or parameter.parametro_valor is None:
        raise HTTPException(
            status_code=503,
            detail="El monto mínimo para ventas al mayor no está configurado correctamente.",
        )
    try:
        amount = Decimal(parameter.parametro_valor.strip())
    except InvalidOperation:
        raise HTTPException(
            status_code=503,
            detail="El monto mínimo para ventas al mayor no está configurado correctamente.",
        ) from None
    if not amount.is_finite() or amount < 0:
        raise HTTPException(
            status_code=503,
            detail="El monto mínimo para ventas al mayor no está configurado correctamente.",
        )
    return amount


def base_context(request: Request, settings: Settings, **values: object) -> dict[str, object]:
    return {
        "request": request,
        "store_name": settings.store_name,
        "currency": settings.store_currency,
        "csrf": csrf_token(request),
        "cart_count": sum(
            quantity
            for quantity in request.session.get("cart", {}).values()
            if isinstance(quantity, int) and quantity > 0
        ),
        "money": money,
        "bolivars": bolivars,
        "rate_format": rate_format,
        "customer_rate_format": customer_rate_format,
        "order_status_label": order_status_label,
        **values,
    }


def cart_key(slug: str, brand_id: int) -> str:
    return f"{slug}:{brand_id}"


def parse_cart_key(key: str) -> tuple[str, int | None]:
    slug, separator, brand_id = key.rpartition(":")
    if separator and brand_id.isdigit():
        return slug, int(brand_id)
    return key, None


def normalize_cart(db: Session, cart: dict[str, int]) -> dict[str, int]:
    if not cart:
        return {}
    slugs = {parse_cart_key(key)[0] for key in cart}
    products = db.scalars(
        select(Product)
        .where(Product.producto_slug.in_(slugs), Product.producto_activo.is_(True))
        .options(
            selectinload(Product.brand_options).selectinload(ProductBrand.brand)
        )
    ).all()
    by_slug = {product.producto_slug: product for product in products}
    normalized: dict[str, int] = {}
    for key, quantity in cart.items():
        if type(quantity) is not int or not 0 < quantity <= MAX_LINE_QUANTITY:
            continue
        slug, brand_id = parse_cart_key(key)
        product = by_slug.get(slug)
        if product is None:
            continue
        option = next(
            (
                item
                for item in product.brand_options
                if item.marca_id == brand_id
                or (brand_id is None and item.brand.marca_slug == "general")
            ),
            None,
        )
        if option is None:
            continue
        if option.proma_precio_mayor is None:
            continue
        normalized_key = cart_key(slug, option.marca_id)
        normalized[normalized_key] = normalized.get(normalized_key, 0) + quantity
    return normalized


def cart_lines(
    db: Session,
    cart: dict[str, int],
    price_factor: Decimal,
) -> list[dict[str, object]]:
    if not cart:
        return []
    parsed = [(parse_cart_key(key), quantity) for key, quantity in cart.items()]
    slugs = {slug for (slug, _), _ in parsed}
    products = db.scalars(
        select(Product)
        .where(Product.producto_slug.in_(slugs), Product.producto_activo.is_(True))
        .options(
            selectinload(Product.brand_options).selectinload(ProductBrand.brand)
        )
    ).all()
    by_slug = {product.producto_slug: product for product in products}
    line_details = []
    for (slug, brand_id), quantity in parsed:
        product = by_slug.get(slug)
        if product is None or brand_id is None:
            continue
        option = next(
            (item for item in product.brand_options if item.marca_id == brand_id),
            None,
        )
        if (
            option is None
            or option.proma_precio_mayor is None
            or type(quantity) is not int
            or not 0 < quantity <= MAX_LINE_QUANTITY
        ):
            continue
        line_details.append((product, option, quantity))

    lines = []
    for product, option, quantity in line_details:
        lines.append(
            {
                "product": product,
                "brand_option": option,
                "brand": option.brand,
                "brand_id": option.marca_id,
                "quantity": quantity,
                "cart_key": cart_key(product.producto_slug, option.marca_id),
                "unit_price": unit_price(option, quantity, price_factor),
                "retail_price": adjusted_price(
                    option.proma_precio_unitario, price_factor
                ),
                "price_comparison": customer_price_comparison(
                    option, price_factor
                ),
                "total": line_total(option, quantity, price_factor),
                "wholesale_applied": True,
            }
        )
    return lines


def create_app(
    settings: Settings | None = None,
    engine: Engine | None = None,
) -> FastAPI:
    configured = settings or get_settings()
    database_engine = engine or make_engine(configured.database_url)
    session_factory = make_session_factory(database_engine)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        if engine is None:
            database_engine.dispose()

    application = FastAPI(
        title=configured.store_name,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    application.state.session_factory = session_factory
    application.state.settings = configured
    application.add_middleware(
        SessionMiddleware,
        secret_key=configured.session_secret,
        session_cookie="drm_session",
        max_age=8 * 60 * 60,
        same_site="lax",
        https_only=configured.secure_cookies,
    )
    application.mount("/static", StaticFiles(directory="app/static"), name="static")

    @application.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' https: data:; style-src 'self'; "
            "script-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=()"
        )
        response.headers["X-Frame-Options"] = "DENY"
        if configured.secure_cookies:
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        if request.url.path.startswith("/orders/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def db_dependency(request: Request):
        with request.app.state.session_factory() as session:
            yield session

    @application.get("/healthz")
    def health(db: Session = Depends(db_dependency)):
        db.execute(text("SELECT 1"))
        return {"status": "ok"}

    @application.get("/", response_class=HTMLResponse)
    def catalog(
        request: Request,
        q: str = "",
        category: str = "",
        db: Session = Depends(db_dependency),
    ):
        statement = (
            select(Product)
            .where(Product.producto_activo.is_(True))
            .options(
                selectinload(Product.categories),
                selectinload(Product.brand_options).selectinload(ProductBrand.brand),
            )
            .order_by(Product.producto_producto)
        )
        search_query = q.strip()[:100]
        if len(search_query) >= 3:
            search_tokens = normalize_search_query(search_query)
            if search_tokens:
                product_name = normalized_search_column(Product.producto_producto)
                for token in search_tokens:
                    search = f"%{token}%"
                    statement = statement.where(product_name.ilike(search))
        if category:
            statement = statement.join(Product.categories).where(
                Category.categoria_slug == category
            )
        products = db.scalars(statement).unique().all()
        categories = db.scalars(
            select(Category).order_by(
                Category.categoria_orden, Category.categoria_categoria
            )
        ).all()
        selected_category = next(
            (item for item in categories if item.categoria_slug == category), None
        )
        sellable_options = {
            product.producto_id: purchasable_brand_options(product)
            for product in products
        }
        main_variants = {
            product_id: options[0]
            for product_id, options in sellable_options.items()
            if options
        }
        wholesale_stocks = {
            product_id: sum(option.proma_existencia for option in options)
            for product_id, options in sellable_options.items()
        }
        cart = normalize_cart(db, request.session.get("cart", {}))
        request.session["cart"] = cart
        catalog_quantities = {
            product.producto_id: cart.get(
                cart_key(
                    product.producto_slug,
                    main_variants[product.producto_id].marca_id,
                ),
                0,
            )
            for product in products
            if product.producto_id in main_variants
        }
        return templates.TemplateResponse(
            request=request,
            name="catalog.html",
            context=base_context(
                request,
                configured,
                ves_rate=current_exchange_rate(db),
                price_factor=current_price_factor(db),
                wholesale_minimum_amount=wholesale_cart_minimum(db),
                products=products,
                categories=categories,
                main_variants=main_variants,
                wholesale_stocks=wholesale_stocks,
                catalog_quantities=catalog_quantities,
                query=search_query,
                selected_category=selected_category,
            ),
        )

    @application.get("/products/{slug}", response_class=HTMLResponse)
    def product_detail(
        request: Request, slug: str, db: Session = Depends(db_dependency)
    ):
        product = db.scalar(
            select(Product)
            .where(
                Product.producto_slug == slug,
                Product.producto_activo.is_(True),
            )
            .options(selectinload(Product.categories))
            .options(
                selectinload(Product.brand_options).selectinload(ProductBrand.brand)
            )
        )
        if product is None:
            raise HTTPException(status_code=404, detail="No se encontró el producto solicitado.")
        return templates.TemplateResponse(
            request=request,
            name="product.html",
            context=base_context(
                request,
                configured,
                ves_rate=current_exchange_rate(db),
                price_factor=current_price_factor(db),
                wholesale_minimum_amount=wholesale_cart_minimum(db),
                product=product,
                brand_options=purchasable_brand_options(product),
            ),
        )

    @application.get("/products/{slug}/modal", response_class=HTMLResponse)
    def product_modal_detail(
        request: Request, slug: str, db: Session = Depends(db_dependency)
    ):
        product = db.scalar(
            select(Product)
            .where(
                Product.producto_slug == slug,
                Product.producto_activo.is_(True),
            )
            .options(selectinload(Product.categories))
            .options(
                selectinload(Product.brand_options).selectinload(ProductBrand.brand)
            )
        )
        if product is None:
            raise HTTPException(status_code=404, detail="No se encontró el producto solicitado.")
        return templates.TemplateResponse(
            request=request,
            name="product_modal.html",
            context=base_context(
                request,
                configured,
                ves_rate=current_exchange_rate(db),
                price_factor=current_price_factor(db),
                wholesale_minimum_amount=wholesale_cart_minimum(db),
                product=product,
                brand_options=purchasable_brand_options(product),
            ),
        )

    @application.get("/cart", response_class=HTMLResponse)
    def show_cart(request: Request, db: Session = Depends(db_dependency)):
        cart = normalize_cart(db, request.session.get("cart", {}))
        request.session["cart"] = cart
        price_factor = current_price_factor(db)
        lines = cart_lines(db, cart, price_factor)
        total = sum((line["total"] for line in lines), Decimal("0.00"))
        candidate_wholesale_total = total
        minimum_amount = wholesale_cart_minimum(db)
        return templates.TemplateResponse(
            request=request,
            name="cart.html",
            context=base_context(
                request,
                configured,
                ves_rate=current_exchange_rate(db),
                price_factor=price_factor,
                lines=lines,
                total=total,
                wholesale_minimum_amount=minimum_amount,
                candidate_wholesale_total=candidate_wholesale_total,
                can_checkout=(
                    minimum_amount is not None
                    and candidate_wholesale_total >= minimum_amount
                ),
            ),
        )

    @application.post("/cart/items/{slug}")
    def add_cart_item(
        request: Request,
        slug: str,
        csrf: str = Form(),
        brand_id: int = Form(),
        quantity: int = Form(1),
        db: Session = Depends(db_dependency),
    ):
        verify_csrf(request, csrf)
        product = db.scalar(
            select(Product).where(
                Product.producto_slug == slug,
                Product.producto_activo.is_(True),
            )
        )
        if product is None:
            raise HTTPException(status_code=404, detail="No se encontró el producto solicitado.")
        brand_option = db.get(ProductBrand, (product.producto_id, brand_id))
        if brand_option is None:
            raise HTTPException(
                status_code=404,
                detail="No se encontró la marca asociada al producto.",
            )
        if brand_option.proma_precio_mayor is None:
            raise HTTPException(
                status_code=409,
                detail="Esta marca no tiene un precio mayorista configurado.",
            )
        cart = normalize_cart(db, request.session.get("cart", {}))
        key = cart_key(slug, brand_id)
        next_quantity = cart.get(key, 0) + quantity
        if quantity < 1 or next_quantity > MAX_LINE_QUANTITY:
            raise HTTPException(status_code=400, detail="La cantidad del producto no es válida.")
        if next_quantity > brand_option.proma_existencia:
            raise HTTPException(
                status_code=409,
                detail="No hay suficiente existencia para la cantidad solicitada.",
            )
        if key not in cart and len(cart) >= MAX_CART_LINES:
            raise HTTPException(
                status_code=400,
                detail=f"El carrito no puede contener más de {MAX_CART_LINES} productos distintos.",
            )
        cart[key] = next_quantity
        request.session["cart"] = cart
        if "application/json" in request.headers.get("accept", ""):
            return JSONResponse(
                {
                    "cart_count": sum(cart.values()),
                    "product_quantity": cart[key],
                }
            )
        return RedirectResponse("/cart", status_code=status.HTTP_303_SEE_OTHER)

    @application.post("/cart/items/{slug}/update")
    def update_cart_item(
        request: Request,
        slug: str,
        csrf: str = Form(),
        brand_id: int = Form(),
        quantity: int = Form(),
        db: Session = Depends(db_dependency),
    ):
        verify_csrf(request, csrf)
        cart = normalize_cart(db, request.session.get("cart", {}))
        product = db.scalar(
            select(Product).where(
                Product.producto_slug == slug,
                Product.producto_activo.is_(True),
            )
        )
        key = cart_key(slug, brand_id)
        brand_option = (
            db.get(ProductBrand, (product.producto_id, brand_id))
            if product is not None
            else None
        )
        if brand_option is not None and brand_option.proma_precio_mayor is None:
            raise HTTPException(
                status_code=409,
                detail="Esta marca no tiene un precio mayorista configurado.",
            )
        if product is None or brand_option is None or key not in cart:
            raise HTTPException(
                status_code=404,
                detail="No se encontró el producto en el carrito.",
            )
        if (
            quantity < 1
            or quantity > MAX_LINE_QUANTITY
            or quantity > brand_option.proma_existencia
        ):
            raise HTTPException(status_code=400, detail="La cantidad del producto no es válida.")
        cart[key] = quantity
        request.session["cart"] = cart
        if "application/json" in request.headers.get("accept", ""):
            price_factor = current_price_factor(db)
            lines = cart_lines(db, cart, price_factor)
            updated_line = next(line for line in lines if line["cart_key"] == key)
            total = sum((line["total"] for line in lines), Decimal("0.00"))
            candidate_wholesale_total = total
            minimum_amount = wholesale_cart_minimum(db)
            exchange_rate = current_exchange_rate(db)
            return JSONResponse(
                {
                    "cart_count": sum(cart.values()),
                    "product_quantity": quantity,
                    "unit_price_usd": money(updated_line["unit_price"]),
                    "unit_price_ves": bolivars(
                        updated_line["unit_price"], exchange_rate
                    ),
                    "line_total_usd": money(updated_line["total"]),
                    "line_total_ves": bolivars(updated_line["total"], exchange_rate),
                    "cart_total_usd": money(total),
                    "cart_total_ves": bolivars(total, exchange_rate),
                    "candidate_wholesale_total_usd": money(candidate_wholesale_total),
                    "candidate_wholesale_total_ves": bolivars(
                        candidate_wholesale_total, exchange_rate
                    ),
                    "can_checkout": (
                        minimum_amount is not None
                        and candidate_wholesale_total >= minimum_amount
                    ),
                    "wholesale_minimum_configured": minimum_amount is not None,
                    "wholesale_minimum_usd": (
                        money(minimum_amount) if minimum_amount is not None else None
                    ),
                    "wholesale_minimum_ves": (
                        bolivars(minimum_amount, exchange_rate)
                        if minimum_amount is not None
                        else None
                    ),
                    "minimum_gap_usd": (
                        money(max(minimum_amount - candidate_wholesale_total, Decimal("0.00")))
                        if minimum_amount is not None
                        else None
                    ),
                    "minimum_gap_ves": (
                        bolivars(
                            max(minimum_amount - candidate_wholesale_total, Decimal("0.00")),
                            exchange_rate,
                        )
                        if minimum_amount is not None
                        else None
                    ),
                    "wholesale_applied": True,
                    "lines": [
                        {
                            "slug": line["product"].producto_slug,
                            "brand_id": line["brand_id"],
                            "unit_price_usd": money(line["unit_price"]),
                            "unit_price_ves": bolivars(
                                line["unit_price"], exchange_rate
                            ),
                            "line_total_usd": money(line["total"]),
                            "line_total_ves": bolivars(
                                line["total"], exchange_rate
                            ),
                            "wholesale_applied": True,
                        }
                        for line in lines
                    ],
                }
            )
        return RedirectResponse("/cart", status_code=status.HTTP_303_SEE_OTHER)

    @application.post("/cart/items/{slug}/remove")
    def remove_cart_item(
        request: Request,
        slug: str,
        csrf: str = Form(),
        brand_id: int = Form(),
        db: Session = Depends(db_dependency),
    ):
        verify_csrf(request, csrf)
        cart = normalize_cart(db, request.session.get("cart", {}))
        key = cart_key(slug, brand_id)
        cart.pop(key, None)
        request.session["cart"] = cart
        if "application/json" in request.headers.get("accept", ""):
            return JSONResponse(
                {
                    "cart_count": sum(cart.values()),
                    "product_quantity": 0,
                }
            )
        return RedirectResponse("/cart", status_code=status.HTTP_303_SEE_OTHER)

    @application.post("/cart/clear")
    def clear_cart(request: Request, csrf: str = Form()):
        verify_csrf(request, csrf)
        request.session["cart"] = {}
        return RedirectResponse("/cart", status_code=status.HTTP_303_SEE_OTHER)

    @application.get("/checkout", response_class=HTMLResponse)
    def checkout(request: Request, db: Session = Depends(db_dependency)):
        cart = normalize_cart(db, request.session.get("cart", {}))
        request.session["cart"] = cart
        price_factor = current_price_factor(db)
        lines = cart_lines(db, cart, price_factor)
        if not lines:
            return RedirectResponse("/cart", status_code=status.HTTP_303_SEE_OTHER)
        total = sum((line["total"] for line in lines), Decimal("0.00"))
        candidate_wholesale_total = total
        minimum_amount = wholesale_cart_minimum(db)
        if minimum_amount is None or candidate_wholesale_total < minimum_amount:
            return RedirectResponse("/cart", status_code=status.HTTP_303_SEE_OTHER)
        return templates.TemplateResponse(
            request=request,
            name="checkout.html",
            context=base_context(
                request,
                configured,
                ves_rate=current_exchange_rate(db),
                price_factor=price_factor,
                lines=lines,
                total=total,
                wholesale_minimum_amount=minimum_amount,
                candidate_wholesale_total=candidate_wholesale_total,
                error=None,
            ),
        )

    @application.post("/orders")
    def create_order(
        request: Request,
        csrf: str = Form(),
        customer_name: str = Form(),
        customer_phone: str = Form(),
        delivery_method: str = Form(),
        delivery_address: str = Form(""),
        customer_notes: str = Form(""),
        db: Session = Depends(db_dependency),
    ):
        verify_csrf(request, csrf)
        name = customer_name.strip()
        phone = customer_phone.strip()
        address = delivery_address.strip()
        notes = customer_notes.strip()
        cart = normalize_cart(db, request.session.get("cart", {}))
        request.session["cart"] = cart
        if not name or len(name) > 120 or not re.fullmatch(r"[+0-9(). -]{7,32}", phone):
            raise HTTPException(
                status_code=422,
                detail="Revisa el nombre y el teléfono del cliente.",
            )
        if delivery_method not in DELIVERY_METHODS:
            raise HTTPException(
                status_code=422,
                detail="El método de entrega seleccionado no es válido.",
            )
        if delivery_method == "shipping" and not address:
            raise HTTPException(
                status_code=422,
                detail="Indica la dirección de entrega.",
            )
        if len(address) > 500 or len(notes) > 1000:
            raise HTTPException(
                status_code=422,
                detail="La dirección o las notas superan la longitud máxima permitida.",
            )
        if not cart or len(cart) > MAX_CART_LINES:
            raise HTTPException(
                status_code=400,
                detail="El carrito está vacío o sus datos no son válidos.",
            )

        tracking_token, token_hash = issue_tracking_token()
        reference = f"DRM-{secrets.token_hex(4).upper()}"
        cart_entries = [
            (parse_cart_key(key), quantity) for key, quantity in cart.items()
        ]
        slugs = {slug for (slug, _), _ in cart_entries}
        products = db.scalars(
            select(Product)
            .where(Product.producto_slug.in_(slugs), Product.producto_activo.is_(True))
            .options(selectinload(Product.brand_options).selectinload(ProductBrand.brand))
            .with_for_update()
        ).all()
        products_by_slug = {item.producto_slug: item for item in products}
        options = {
            (product.producto_slug, option.marca_id): option
            for product in products
            for option in product.brand_options
        }
        if len(products_by_slug) != len(slugs):
            raise HTTPException(
                status_code=409,
                detail="Uno de los productos del carrito ya no está disponible.",
            )

        valid_entries: list[tuple[Product, ProductBrand, int]] = []
        for (slug, brand_id), quantity in cart_entries:
            if not isinstance(quantity, int) or quantity < 1 or quantity > MAX_LINE_QUANTITY:
                raise HTTPException(
                    status_code=400,
                    detail="La cantidad de un producto del carrito no es válida.",
                )
            product = products_by_slug[slug]
            option = options.get((slug, brand_id))
            if option is None:
                raise HTTPException(
                    status_code=409,
                    detail="Una de las marcas seleccionadas ya no está disponible.",
                )
            if option.proma_precio_mayor is None:
                raise HTTPException(
                    status_code=409,
                    detail="Una de las marcas ya no tiene un precio mayorista configurado.",
                )
            if option.proma_existencia < quantity:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"No hay suficiente existencia de {product.producto_producto} "
                        f"({option.brand.marca_marca}) para completar el pedido."
                    ),
                )
            valid_entries.append((product, option, quantity))

        price_factor = current_price_factor(db)
        candidate_wholesale_total = wholesale_cart_total(
            ((option, quantity) for _, option, quantity in valid_entries),
            price_factor,
        )
        minimum_amount = wholesale_cart_minimum(db)
        if minimum_amount is None:
            raise HTTPException(
                status_code=503,
                detail="El monto mínimo para ventas al mayor no está configurado.",
            )
        if candidate_wholesale_total < minimum_amount:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"El pedido debe alcanzar el mínimo mayorista de "
                    f"${money(minimum_amount)} USD."
                ),
            )

        items: list[OrderItem] = []
        total = Decimal("0.00")
        for product, option, quantity in valid_entries:
            price = unit_price(option, quantity, price_factor)
            total += price * quantity
            option.proma_existencia -= quantity
            items.append(
                OrderItem(
                    product_id=product.producto_id,
                    brand_id=option.marca_id,
                    brand_name=option.brand.marca_marca,
                    product_name=product.producto_producto,
                    quantity=quantity,
                    unit_price=price,
                )
            )

        order = Order(
            orden_reference=reference,
            orden_tracking_token_hash=token_hash,
            orden_customer_name=name,
            orden_customer_phone=phone,
            orden_delivery_method=delivery_method,
            orden_delivery_address=address if delivery_method == "shipping" else None,
            orden_customer_notes=notes or None,
            orden_currency=configured.store_currency,
            orden_total=total,
            orden_exchange_rate=current_exchange_rate(db),
            items=items,
        )
        try:
            db.add(order)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="No se pudo reservar el pedido. Revisa el carrito e inténtalo de nuevo.",
            ) from None
        request.session["cart"] = {}
        return RedirectResponse(
            f"/orders/{tracking_token}", status_code=status.HTTP_303_SEE_OTHER
        )

    @application.get("/orders/{token}", response_class=HTMLResponse)
    def track_order(
        request: Request, token: str, db: Session = Depends(db_dependency)
    ):
        token_hash = tracking_token_digest(token)
        order = db.scalar(
            select(Order)
            .where(Order.orden_tracking_token_hash == token_hash)
            .options(selectinload(Order.items))
        )
        if order is None:
            raise HTTPException(status_code=404, detail="No se encontró el pedido solicitado.")
        message = (
            f"Hola, quiero consultar el pedido {order.orden_reference}. "
            f"Total: ${money(order.orden_total)} / "
            f"Bs. {bolivars(order.orden_total, order.orden_exchange_rate)} "
            f"(tasa: {customer_rate_format(order.orden_exchange_rate)} Bs/USD)."
        )
        return templates.TemplateResponse(
            request=request,
            name="order.html",
            context=base_context(
                request,
                configured,
                order=order,
                whatsapp_url=whatsapp_link(configured.whatsapp_phone, message),
            ),
            headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"},
        )

    @application.get("/admin/login", response_class=HTMLResponse)
    def admin_login(request: Request):
        return templates.TemplateResponse(
            request=request,
            name="admin_login.html",
            context=base_context(request, configured, error=None),
        )

    @application.post("/admin/login", response_class=HTMLResponse)
    def admin_login_submit(
        request: Request,
        username: str = Form(),
        password: str = Form(),
        csrf: str = Form(),
        db: Session = Depends(db_dependency),
    ):
        verify_csrf(request, csrf)
        admin = db.scalar(
            select(AdminUser).where(AdminUser.username == username.strip())
        )
        if admin is None or not verify_password(password, admin.password_hash):
            response = templates.TemplateResponse(
                request=request,
                name="admin_login.html",
                context=base_context(
                    request, configured, error="Usuario o contraseña incorrectos"
                ),
                status_code=401,
            )
            return response
        request.session.clear()
        request.session["admin_id"] = admin.id
        csrf_token(request)
        return RedirectResponse("/admin", status_code=status.HTTP_303_SEE_OTHER)

    @application.post("/admin/logout")
    def admin_logout(request: Request, csrf: str = Form()):
        verify_csrf(request, csrf)
        request.session.clear()
        return RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)

    @application.get("/admin", response_class=HTMLResponse)
    def admin_dashboard(
        request: Request, db: Session = Depends(db_dependency)
    ):
        current_admin(request, db)
        counts = {
            "products": db.scalar(
                select(func.count())
                .select_from(Product)
                .where(Product.producto_activo.is_(True))
            )
            or 0,
            "pending_orders": db.scalar(
                select(func.count())
                .select_from(Order)
                .where(Order.orden_status == "pending")
            )
            or 0,
            "categories": db.scalar(select(func.count()).select_from(Category)) or 0,
            "brands": db.scalar(select(func.count()).select_from(Brand)) or 0,
            "parameters": db.scalar(
                select(func.count()).select_from(SystemParameter)
            )
            or 0,
        }
        return templates.TemplateResponse(
            request=request,
            name="admin_dashboard.html",
            context=base_context(
                request,
                configured,
                ves_rate=current_exchange_rate(db),
                parallel_rate=db.get(ExchangeRate, 1).tasa_usd_ves_paralela,
                counts=counts,
            ),
        )

    @application.get("/admin/exchange-rate", response_class=HTMLResponse)
    def admin_exchange_rate(
        request: Request, db: Session = Depends(db_dependency)
    ):
        current_admin(request, db)
        exchange_rate = db.get(ExchangeRate, 1)
        if exchange_rate is None:
            raise HTTPException(
                status_code=503,
                detail="Las tasas de cambio USD/VES no están configuradas.",
            )
        return templates.TemplateResponse(
            request=request,
            name="admin_exchange_rate.html",
            context=base_context(
                request,
                configured,
                ves_rate=exchange_rate.tasa_usd_ves,
                parallel_rate=exchange_rate.tasa_usd_ves_paralela,
                rate_value=None,
                parallel_rate_value=None,
                error=None,
                notice=None,
            ),
        )

    @application.post("/admin/exchange-rate", response_class=HTMLResponse)
    async def update_exchange_rate(
        request: Request, db: Session = Depends(db_dependency)
    ):
        current_admin(request, db)
        form = await request.form()
        verify_csrf(request, str(form.get("csrf", "")))
        exchange_rate = db.get(ExchangeRate, 1, with_for_update=True)
        if exchange_rate is None:
            raise HTTPException(
                status_code=503,
                detail="Las tasas de cambio USD/VES no están configuradas.",
            )
        rate_value = str(form.get("rate", "")).strip()
        parallel_rate_value = str(
            form.get(
                "parallel_rate",
                exchange_rate.tasa_usd_ves_paralela,
            )
        ).strip()
        try:
            rate = Decimal(rate_value)
        except InvalidOperation:
            rate = Decimal("NaN")
        try:
            parallel_rate = Decimal(parallel_rate_value)
        except InvalidOperation:
            parallel_rate = Decimal("NaN")
        valid_rates = all(
            value.is_finite()
            and value > 0
            and value <= Decimal("9999999999.999999")
            for value in (rate, parallel_rate)
        )
        if not valid_rates:
            return templates.TemplateResponse(
                request=request,
                name="admin_exchange_rate.html",
                context=base_context(
                    request,
                    configured,
                    ves_rate=exchange_rate.tasa_usd_ves,
                    parallel_rate=exchange_rate.tasa_usd_ves_paralela,
                    rate_value=rate_value,
                    parallel_rate_value=parallel_rate_value,
                    error="Indica ambas tasas mayores que cero y con hasta 6 decimales.",
                    notice=None,
                ),
                status_code=422,
            )
        exchange_rate.tasa_usd_ves = rate.quantize(Decimal("0.000001"))
        exchange_rate.tasa_usd_ves_paralela = parallel_rate.quantize(
            Decimal("0.000001")
        )
        db.commit()
        return RedirectResponse(
            "/admin/exchange-rate?updated=1",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    @application.get("/admin/products", response_class=HTMLResponse)
    def admin_products(
        request: Request, db: Session = Depends(db_dependency), q: str = ""
    ):
        current_admin(request, db)
        statement = (
            select(Product)
            .options(
                selectinload(Product.categories),
                selectinload(Product.brand_options).selectinload(ProductBrand.brand),
            )
            .order_by(Product.producto_producto)
        )
        
        # Aplicar búsqueda si se proporciona (misma lógica que el catálogo)
        search_query = q.strip()[:100]
        if len(search_query) >= 3:
            search_tokens = normalize_search_query(search_query)
            if search_tokens:
                product_name = normalized_search_column(Product.producto_producto)
                for token in search_tokens:
                    search = f"%{token}%"
                    statement = statement.where(product_name.ilike(search))
        
        products = db.scalars(statement).all()
        categories = db.scalars(
            select(Category).order_by(
                Category.categoria_orden, Category.categoria_categoria
            )
        ).all()
        brands = db.scalars(
            select(Brand).order_by(Brand.marca_orden, Brand.marca_id)
        ).all()
        return templates.TemplateResponse(
            request=request,
            name="admin_products.html",
            context=base_context(
                request,
                configured,
                products=products,
                categories=categories,
                brands=brands,
                error=None,
                query=search_query,  # Pasar query para mostrar en el template
            ),
        )

    def validate_image_url(value: str, label: str) -> str | None:
        image = value.strip() or None
        if image:
            from urllib.parse import urlsplit

            parsed = urlsplit(image)
            if (
                parsed.scheme != "https"
                or not parsed.netloc
                or parsed.username
                or parsed.password
                or len(image) > 2048
            ):
                raise ValueError(f"{label} debe ser una URL HTTPS pública válida")
        return image

    def validate_product_fields(
        name: str,
        description: str,
        image_url: str,
    ) -> dict[str, object]:
        product_name = name.strip().upper()
        if not product_name or len(product_name) > 160:
            raise ValueError("El nombre debe tener entre 1 y 160 caracteres")
        if len(description) > 5000:
            raise ValueError("La descripción no puede superar 5.000 caracteres")
        image = validate_image_url(image_url, "La imagen")
        return {
            "producto_producto": product_name,
            "producto_descripcion": description.strip(),
            "producto_imagen_url": image,
        }

    def product_name_exists(
        db: Session,
        product_name: str,
        exclude_product_id: int | None = None,
    ) -> bool:
        query = select(Product.producto_id).where(
            func.upper(Product.producto_producto) == product_name
        )
        if exclude_product_id is not None:
            query = query.where(Product.producto_id != exclude_product_id)
        return db.scalar(query.limit(1)) is not None

    def validate_brand_options(form, brands: list[Brand]) -> list[dict[str, object]]:
        try:
            selected_ids = {int(value) for value in form.getlist("marca_id")}
        except ValueError:
            raise ValueError("La selección de marcas no es válida") from None
        brand_by_id = {brand.marca_id: brand for brand in brands}
        if not selected_ids or not selected_ids.issubset(brand_by_id):
            raise ValueError("Selecciona al menos una marca válida para el producto")
        options = []
        for brand_id in sorted(selected_ids):
            try:
                retail = Decimal(str(form.get(f"retail_price_{brand_id}", "")))
                cost_text = str(
                    form.get(f"cost_price_{brand_id}", "")
                ).strip()
                cost = Decimal(cost_text) if cost_text else Decimal("0.00")
                wholesale_text = str(form.get(f"wholesale_price_{brand_id}", "")).strip()
                wholesale = Decimal(wholesale_text) if wholesale_text else None
                stock = int(str(form.get(f"stock_{brand_id}", "")))
            except (InvalidOperation, ValueError):
                raise ValueError(
                    f"Revisa los precios e inventario de {brand_by_id[brand_id].marca_marca}"
                ) from None
            image_url = validate_image_url(
                str(form.get(f"brand_image_url_{brand_id}", "")),
                f"La imagen de {brand_by_id[brand_id].marca_marca}",
            )
            if not retail.is_finite() or retail < 0 or retail > Decimal("9999999999.99"):
                raise ValueError(f"El precio al detal de {brand_by_id[brand_id].marca_marca} no es válido")
            if not cost.is_finite() or cost < 0 or cost > Decimal("9999999999.99"):
                raise ValueError(f"El precio de costo de {brand_by_id[brand_id].marca_marca} no es válido")
            if retail < cost:
                raise ValueError(
                    f"El precio al detal de {brand_by_id[brand_id].marca_marca} no puede ser menor que su precio de costo"
                )
            if stock < 0 or stock > 2_147_483_647:
                raise ValueError(f"El inventario de {brand_by_id[brand_id].marca_marca} no es válido")
            if wholesale is None:
                raise ValueError(
                    f"El precio mayorista de {brand_by_id[brand_id].marca_marca} es obligatorio para vender este producto"
                )
            if (
                not wholesale.is_finite()
                or wholesale < 0
                or wholesale > Decimal("9999999999.99")
            ):
                raise ValueError(
                    f"Los datos mayoristas de {brand_by_id[brand_id].marca_marca} no son válidos"
                )
            if wholesale < cost:
                raise ValueError(
                    f"El precio mayorista de {brand_by_id[brand_id].marca_marca} no puede ser menor que su precio de costo"
                )
            options.append(
                {
                    "marca_id": brand_id,
                    "proma_precio_unitario": retail.quantize(Decimal("0.01")),
                    "proma_precio_costo": cost.quantize(Decimal("0.01")),
                    "proma_precio_mayor": wholesale.quantize(Decimal("0.01")),
                    "proma_existencia": stock,
                    "proma_imagen_url": image_url,
                }
            )
        return options

    def render_product_admin(request: Request, db: Session, error: str):
        products = db.scalars(
            select(Product)
            .options(
                selectinload(Product.categories),
                selectinload(Product.brand_options).selectinload(ProductBrand.brand),
            )
            .order_by(Product.producto_producto)
        ).all()
        categories = db.scalars(
            select(Category).order_by(Category.categoria_categoria)
        ).all()
        brands = db.scalars(
            select(Brand).order_by(Brand.marca_orden, Brand.marca_id)
        ).all()
        return templates.TemplateResponse(
            request=request,
            name="admin_products.html",
            context=base_context(
                request,
                configured,
                products=products,
                categories=categories,
                brands=brands,
                error=error,
            ),
            status_code=422,
        )

    @application.post("/admin/products")
    async def create_product(request: Request, db: Session = Depends(db_dependency)):
        current_admin(request, db)
        form = await request.form()
        verify_csrf(request, str(form.get("csrf", "")))
        brands = db.scalars(select(Brand).order_by(Brand.marca_orden, Brand.marca_id)).all()
        new_image_keys: list[str] = []
        try:
            fields = validate_product_fields(
                str(form.get("name", "")),
                str(form.get("description", "")),
                str(form.get("image_url", "")),
            )
            product_image_content = await read_product_image(form)
            if product_image_content is not None:
                fields["producto_imagen_url"] = None
            if product_name_exists(db, str(fields["producto_producto"])):
                raise ValueError("Ya existe un producto con ese nombre.")
            options = validate_brand_options(form, brands)
            for option in options:
                brand_id = int(option["marca_id"])
                brand_image_content = await read_product_image(
                    form, f"brand_image_file_{brand_id}"
                )
                if brand_image_content is None:
                    option["proma_imagen_key"] = None
                    continue
                image_key = store_image(
                    configured.media_root, brand_image_content
                )
                new_image_keys.append(image_key)
                option["proma_imagen_key"] = image_key
                option["proma_imagen_url"] = None
            category_text = str(form.get("category_id", "")).strip()
            category_id = int(category_text) if category_text else None
            category = db.get(Category, category_id) if category_id is not None else None
            if category_id is not None and category is None:
                raise ValueError("La categoría no existe")
            slug = slugify(str(fields["producto_producto"]))
            if db.scalar(
                select(Product.producto_id).where(Product.producto_slug == slug)
            ):
                slug = f"{slug}-{secrets.token_hex(3)}"
            product = Product(
                producto_slug=slug,
                **fields,
                categories=[category] if category is not None else [],
                brand_options=[ProductBrand(**option) for option in options],
            )
            if product_image_content is not None:
                product_image_key = store_image(
                    configured.media_root, product_image_content
                )
                new_image_keys.append(product_image_key)
                product.producto_imagen_key = product_image_key
            db.add(product)
            db.commit()
        except ValueError as error:
            db.rollback()
            for image_key in new_image_keys:
                remove_product_image(configured.media_root, image_key)
            return render_product_admin(request, db, str(error))
        except IntegrityError:
            db.rollback()
            for image_key in new_image_keys:
                remove_product_image(configured.media_root, image_key)
            raise HTTPException(
                status_code=409,
                detail="No se pudo guardar el producto.",
            ) from None
        except SQLAlchemyError:
            db.rollback()
            for image_key in new_image_keys:
                remove_product_image(configured.media_root, image_key)
            raise
        except OSError:
            db.rollback()
            for image_key in new_image_keys:
                remove_product_image(configured.media_root, image_key)
            raise
        return RedirectResponse("/admin/products", status_code=status.HTTP_303_SEE_OTHER)

    @application.get("/admin/products/{product_id}/edit", response_class=HTMLResponse)
    def edit_product_form(
        request: Request, product_id: int, db: Session = Depends(db_dependency)
    ):
        current_admin(request, db)
        product = db.scalar(
            select(Product)
            .where(Product.producto_id == product_id)
            .options(
                selectinload(Product.categories),
                selectinload(Product.brand_options).selectinload(ProductBrand.brand),
            )
        )
        if product is None:
            raise HTTPException(status_code=404, detail="No se encontró el producto solicitado.")
        categories = db.scalars(
            select(Category).order_by(Category.categoria_categoria)
        ).all()
        brands = db.scalars(
            select(Brand).order_by(Brand.marca_orden, Brand.marca_id)
        ).all()
        return templates.TemplateResponse(
            request=request,
            name="admin_edit_product.html",
            context=base_context(
                request,
                configured,
                product=product,
                categories=categories,
                brands=brands,
                error=None,
            ),
        )

    @application.post("/admin/products/{product_id}/edit")
    async def edit_product(
        request: Request, product_id: int, db: Session = Depends(db_dependency)
    ):
        current_admin(request, db)
        form = await request.form()
        verify_csrf(request, str(form.get("csrf", "")))
        product = db.scalar(
            select(Product)
            .where(Product.producto_id == product_id)
            .options(
                selectinload(Product.categories),
                selectinload(Product.brand_options).selectinload(ProductBrand.brand),
            )
            .with_for_update()
        )
        if product is None:
            raise HTTPException(status_code=404, detail="No se encontró el producto solicitado.")
        previous_image_key = product.producto_imagen_key
        previous_brand_image_keys = {
            option.proma_imagen_key
            for option in product.brand_options
            if option.proma_imagen_key
        }
        brands = db.scalars(select(Brand).order_by(Brand.marca_orden, Brand.marca_id)).all()
        new_image_keys: list[str] = []
        try:
            fields = validate_product_fields(
                str(form.get("name", "")),
                str(form.get("description", "")),
                str(form.get("image_url", "")),
            )
            image_content = await read_product_image(form)
            remove_image = str(form.get("remove_image", "")) == "on"
            if image_content is not None and remove_image:
                raise ValueError("No puedes quitar y reemplazar la imagen en la misma acción.")
            submitted_image_url = fields.pop("producto_imagen_url")
            if image_content is not None or remove_image:
                fields["producto_imagen_url"] = None
            if product_name_exists(
                db,
                str(fields["producto_producto"]),
                exclude_product_id=product.producto_id,
            ):
                raise ValueError("Ya existe un producto con ese nombre.")
            options = validate_brand_options(form, brands)
            existing = {option.marca_id: option for option in product.brand_options}
            category_text = str(form.get("category_id", "")).strip()
            category_id = int(category_text) if category_text else None
            category = db.get(Category, category_id) if category_id is not None else None
            if category_id is not None and category is None:
                raise ValueError("La categoría no existe")
            for field, value in fields.items():
                setattr(product, field, value)
            if image_content is not None:
                product_image_key = store_image(
                    configured.media_root, image_content
                )
                new_image_keys.append(product_image_key)
                product.producto_imagen_key = product_image_key
            elif remove_image:
                product.producto_imagen_key = None
            elif submitted_image_url:
                product.producto_imagen_url = submitted_image_url
                product.producto_imagen_key = None
            elif product.producto_imagen_key is None:
                product.producto_imagen_url = None
            product.categories = [category] if category is not None else []
            submitted_ids = {int(option["marca_id"]) for option in options}
            reserved_rows = db.execute(
                select(OrderItem.brand_id, func.sum(OrderItem.quantity))
                .join(Order, OrderItem.order_id == Order.orden_id)
                .where(
                    OrderItem.product_id == product.producto_id,
                    Order.orden_status.in_(("pending", "confirmed")),
                )
                .group_by(OrderItem.brand_id)
            ).all()
            reserved = {brand_id: quantity for brand_id, quantity in reserved_rows}
            for brand_id, quantity in reserved.items():
                if brand_id not in submitted_ids:
                    raise ValueError(
                        "No se puede quitar una marca con pedidos pendientes o confirmados"
                    )
            updated_options = []
            for values in options:
                brand_id = int(values["marca_id"])
                if values["proma_existencia"] < reserved.get(brand_id, 0):
                    raise ValueError(
                        "El inventario no puede ser menor que las unidades reservadas"
                    )
                brand_image_content = await read_product_image(
                    form, f"brand_image_file_{brand_id}"
                )
                remove_brand_image = (
                    str(form.get(f"brand_remove_image_{brand_id}", "")) == "on"
                )
                if brand_image_content is not None and remove_brand_image:
                    raise ValueError(
                        "No puedes quitar y reemplazar la imagen de una marca en la misma acción."
                    )
                submitted_brand_image_url = values.pop("proma_imagen_url")
                if brand_image_content is not None:
                    brand_image_key = store_image(
                        configured.media_root, brand_image_content
                    )
                    new_image_keys.append(brand_image_key)
                    values["proma_imagen_key"] = brand_image_key
                    values["proma_imagen_url"] = None
                elif remove_brand_image:
                    values["proma_imagen_key"] = None
                    values["proma_imagen_url"] = None
                elif submitted_brand_image_url:
                    values["proma_imagen_key"] = None
                    values["proma_imagen_url"] = submitted_brand_image_url
                elif existing_option := existing.get(brand_id):
                    values["proma_imagen_key"] = (
                        existing_option.proma_imagen_key
                    )
                    values["proma_imagen_url"] = (
                        existing_option.proma_imagen_url
                        if existing_option.proma_imagen_key is None
                        else None
                    )
                else:
                    values["proma_imagen_key"] = None
                    values["proma_imagen_url"] = None
                option = existing.get(brand_id)
                if option is None:
                    option = ProductBrand(**values)
                else:
                    for field, value in values.items():
                        setattr(option, field, value)
                updated_options.append(option)
            product.brand_options = updated_options
            db.commit()
            retained_image_keys = {
                key
                for key in (
                    product.producto_imagen_key,
                    *(option.proma_imagen_key for option in product.brand_options),
                )
                if key
            }
            removed_image_keys = {
                key
                for key in (previous_image_key, *previous_brand_image_keys)
                if key
            } - retained_image_keys
            remove_unreferenced_product_images(
                db, configured.media_root, removed_image_keys
            )
        except ValueError as error:
            db.rollback()
            for image_key in new_image_keys:
                remove_product_image(configured.media_root, image_key)
            product = db.scalar(
                select(Product)
                .where(Product.producto_id == product_id)
                .options(
                    selectinload(Product.categories),
                    selectinload(Product.brand_options).selectinload(ProductBrand.brand),
                )
            )
            if product is None:
                raise HTTPException(status_code=404, detail="No se encontró el producto solicitado.")
            categories = db.scalars(
                select(Category).order_by(Category.categoria_categoria)
            ).all()
            brands = db.scalars(
                select(Brand).order_by(Brand.marca_orden, Brand.marca_id)
            ).all()
            return templates.TemplateResponse(
                request=request,
                name="admin_edit_product.html",
                context=base_context(
                    request,
                    configured,
                    product=product,
                    categories=categories,
                    brands=brands,
                    error=str(error),
                ),
                status_code=422,
            )
        except IntegrityError:
            db.rollback()
            for image_key in new_image_keys:
                remove_product_image(configured.media_root, image_key)
            raise HTTPException(
                status_code=409,
                detail="No se pudo guardar el producto.",
            ) from None
        except SQLAlchemyError:
            db.rollback()
            for image_key in new_image_keys:
                remove_product_image(configured.media_root, image_key)
            raise
        except OSError:
            db.rollback()
            for image_key in new_image_keys:
                remove_product_image(configured.media_root, image_key)
            raise
        return RedirectResponse("/admin/products", status_code=status.HTTP_303_SEE_OTHER)

    @application.post("/admin/products/{product_id}/toggle")
    def toggle_product(
        request: Request,
        product_id: int,
        csrf: str = Form(),
        db: Session = Depends(db_dependency),
    ):
        current_admin(request, db)
        verify_csrf(request, csrf)
        product = db.get(Product, product_id)
        if product is None:
            raise HTTPException(status_code=404, detail="No se encontró el producto solicitado.")
        product.producto_activo = not product.producto_activo
        db.commit()
        return RedirectResponse("/admin/products", status_code=status.HTTP_303_SEE_OTHER)

    @application.get("/admin/categories", response_class=HTMLResponse)
    def admin_categories(
        request: Request, db: Session = Depends(db_dependency)
    ):
        current_admin(request, db)
        categories = db.scalars(
            select(Category).order_by(
                Category.categoria_orden, Category.categoria_categoria
            )
        ).all()
        return templates.TemplateResponse(
            request=request,
            name="admin_categories.html",
            context=base_context(
                request, configured, categories=categories, error=None
            ),
        )

    @application.post("/admin/categories")
    def create_category(
        request: Request,
        csrf: str = Form(),
        name: str = Form(),
        db: Session = Depends(db_dependency),
    ):
        current_admin(request, db)
        verify_csrf(request, csrf)
        category_name = name.strip().upper()
        if not category_name or len(category_name) > 100:
            raise HTTPException(
                status_code=422,
                detail="El nombre de la categoría no es válido.",
            )
        try:
            slug = slugify(category_name)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        if db.scalar(
            select(Category.categoria_id).where(Category.categoria_slug == slug)
        ):
            raise HTTPException(status_code=409, detail="Ya existe una categoría con ese nombre.")
        db.add(
            Category(categoria_categoria=category_name, categoria_slug=slug)
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Ya existe una categoría con ese nombre.",
            ) from None
        return RedirectResponse("/admin/categories", status_code=status.HTTP_303_SEE_OTHER)

    @application.post("/admin/categories/{category_id}/edit")
    def edit_category(
        request: Request,
        category_id: int,
        csrf: str = Form(),
        name: str = Form(),
        order: int = Form(0),
        db: Session = Depends(db_dependency),
    ):
        current_admin(request, db)
        verify_csrf(request, csrf)
        category = db.get(Category, category_id)
        if category is None:
            raise HTTPException(status_code=404, detail="No se encontró la categoría solicitada.")
        category_name = name.strip().upper()
        if (
            not category_name
            or len(category_name) > 100
            or not 0 <= order <= 2_147_483_647
        ):
            raise HTTPException(
                status_code=422,
                detail="El nombre o el orden de la categoría no son válidos.",
            )
        try:
            slug = slugify(category_name)[:120]
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        duplicate = db.scalar(
            select(Category.categoria_id).where(
                or_(
                    Category.categoria_categoria.ilike(category_name),
                    Category.categoria_slug == slug,
                ),
                Category.categoria_id != category_id,
            )
        )
        if duplicate is not None:
            raise HTTPException(status_code=409, detail="Ya existe una categoría con ese nombre.")
        category.categoria_categoria = category_name
        category.categoria_slug = slug
        category.categoria_orden = order
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Ya existe una categoría con ese nombre.",
            ) from None
        return RedirectResponse("/admin/categories", status_code=status.HTTP_303_SEE_OTHER)

    @application.post("/admin/categories/{category_id}/delete")
    def delete_category(
        request: Request,
        category_id: int,
        csrf: str = Form(),
        db: Session = Depends(db_dependency),
    ):
        current_admin(request, db)
        verify_csrf(request, csrf)
        category = db.get(Category, category_id)
        if category is None:
            raise HTTPException(status_code=404, detail="No se encontró la categoría solicitada.")
        if category.products:
            raise HTTPException(
                status_code=409,
                detail="No se puede eliminar una categoría asignada a productos",
            )
        db.delete(category)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="No se puede eliminar la categoría porque sigue en uso.",
            ) from None
        return RedirectResponse("/admin/categories", status_code=status.HTTP_303_SEE_OTHER)

    @application.get("/admin/parameters", response_class=HTMLResponse)
    def admin_parameters(request: Request, db: Session = Depends(db_dependency)):
        current_admin(request, db)
        parameters = db.scalars(
            select(SystemParameter).order_by(
                SystemParameter.parametro_grupo,
                SystemParameter.parametro_secuencia,
                SystemParameter.parametro_id,
            )
        ).all()
        return templates.TemplateResponse(
            request=request,
            name="admin_parameters.html",
            context=base_context(
                request,
                configured,
                parameters=parameters,
                parameter_types=sorted(SYSTEM_PARAMETER_TYPES),
            ),
        )

    def validate_system_parameter(
        group: str,
        sequence: int,
        name: str,
        data_type: str,
    ) -> tuple[str, int, str, str]:
        group = group.strip()
        name = name.strip()
        data_type = data_type.strip().upper()
        if not group or len(group) > 10:
            raise HTTPException(
                status_code=422,
                detail="El grupo debe tener entre 1 y 10 caracteres.",
            )
        if not name or len(name) > 30:
            raise HTTPException(
                status_code=422,
                detail="El parámetro debe tener entre 1 y 30 caracteres.",
            )
        if not -2_147_483_648 <= sequence <= 2_147_483_647:
            raise HTTPException(
                status_code=422,
                detail="La secuencia debe ser un entero de 32 bits.",
            )
        if data_type not in SYSTEM_PARAMETER_TYPES:
            raise HTTPException(status_code=422, detail="Tipo de dato no válido.")
        return group, sequence, name, data_type

    def validate_system_parameter_value(
        group: str,
        sequence: int,
        value: str,
        data_type: str,
    ) -> str:
        if group != "MINMONMAYR" or sequence != 1:
            return value
        value = value.strip()
        if data_type != "NUMBER" or not value:
            raise HTTPException(
                status_code=422,
                detail="El monto mínimo al mayor debe ser un valor NUMBER.",
            )
        try:
            amount = Decimal(value)
        except InvalidOperation:
            raise HTTPException(
                status_code=422,
                detail="El monto mínimo al mayor debe ser un número válido.",
            ) from None
        if not amount.is_finite() or amount < 0:
            raise HTTPException(
                status_code=422,
                detail="El monto mínimo al mayor debe ser un número no negativo.",
            )
        return value

    def ensure_system_parameter_sequence_available(
        db: Session,
        group: str,
        sequence: int,
        exclude_parameter_id: int | None = None,
    ) -> None:
        statement = select(SystemParameter.parametro_id).where(
            SystemParameter.parametro_grupo == group,
            SystemParameter.parametro_secuencia == sequence,
        )
        if exclude_parameter_id is not None:
            statement = statement.where(
                SystemParameter.parametro_id != exclude_parameter_id
            )
        if db.scalar(statement) is not None:
            raise HTTPException(
                status_code=409,
                detail="Ya existe un parámetro con esa secuencia en el grupo.",
            )

    @application.post("/admin/parameters")
    def create_system_parameter(
        request: Request,
        csrf: str = Form(),
        group: str = Form(),
        sequence: int = Form(),
        name: str = Form(),
        value: str = Form(""),
        data_type: str = Form(),
        db: Session = Depends(db_dependency),
    ):
        current_admin(request, db)
        verify_csrf(request, csrf)
        group, sequence, name, data_type = validate_system_parameter(
            group, sequence, name, data_type
        )
        value = validate_system_parameter_value(group, sequence, value, data_type)
        if len(value) > 100:
            raise HTTPException(
                status_code=422,
                detail="El valor no puede superar 100 caracteres.",
            )
        ensure_system_parameter_sequence_available(db, group, sequence)
        db.add(
            SystemParameter(
                parametro_grupo=group,
                parametro_secuencia=sequence,
                parametro_parametro=name,
                parametro_valor=value or None,
                parametro_tipodato=data_type,
            )
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Ya existe un parámetro con esa secuencia en el grupo.",
            ) from None
        return RedirectResponse(
            "/admin/parameters", status_code=status.HTTP_303_SEE_OTHER
        )

    @application.post("/admin/parameters/{parameter_id}/edit")
    def edit_system_parameter(
        request: Request,
        parameter_id: int,
        csrf: str = Form(),
        group: str = Form(),
        sequence: int = Form(),
        name: str = Form(),
        value: str = Form(""),
        data_type: str = Form(),
        db: Session = Depends(db_dependency),
    ):
        current_admin(request, db)
        verify_csrf(request, csrf)
        parameter = db.get(SystemParameter, parameter_id)
        if parameter is None:
            raise HTTPException(status_code=404, detail="No se encontró el parámetro solicitado.")
        group, sequence, name, data_type = validate_system_parameter(
            group, sequence, name, data_type
        )
        value = validate_system_parameter_value(group, sequence, value, data_type)
        if len(value) > 100:
            raise HTTPException(
                status_code=422,
                detail="El valor no puede superar 100 caracteres.",
            )
        ensure_system_parameter_sequence_available(
            db, group, sequence, exclude_parameter_id=parameter_id
        )
        parameter.parametro_grupo = group
        parameter.parametro_secuencia = sequence
        parameter.parametro_parametro = name
        parameter.parametro_valor = value or None
        parameter.parametro_tipodato = data_type
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Ya existe un parámetro con esa secuencia en el grupo.",
            ) from None
        return RedirectResponse(
            "/admin/parameters", status_code=status.HTTP_303_SEE_OTHER
        )

    @application.post("/admin/parameters/{parameter_id}/delete")
    def delete_system_parameter(
        request: Request,
        parameter_id: int,
        csrf: str = Form(),
        db: Session = Depends(db_dependency),
    ):
        current_admin(request, db)
        verify_csrf(request, csrf)
        parameter = db.get(SystemParameter, parameter_id)
        if parameter is None:
            raise HTTPException(status_code=404, detail="No se encontró el parámetro solicitado.")
        db.delete(parameter)
        db.commit()
        return RedirectResponse(
            "/admin/parameters", status_code=status.HTTP_303_SEE_OTHER
        )

    @application.get("/admin/brands", response_class=HTMLResponse)
    def admin_brands(request: Request, db: Session = Depends(db_dependency)):
        current_admin(request, db)
        brands = db.scalars(
            select(Brand).order_by(Brand.marca_orden, Brand.marca_id)
        ).all()
        return templates.TemplateResponse(
            request=request,
            name="admin_brands.html",
            context=base_context(
                request, configured, brands=brands, error=None, notice=None
            ),
        )

    @application.post("/admin/brands")
    def create_brand(
        request: Request,
        csrf: str = Form(),
        name: str = Form(),
        order: int = Form(0),
        db: Session = Depends(db_dependency),
    ):
        current_admin(request, db)
        verify_csrf(request, csrf)
        brand_name = name.strip().upper()
        if not brand_name or len(brand_name) > 100 or not 0 <= order <= 2_147_483_647:
            raise HTTPException(
                status_code=422,
                detail="El nombre o el orden de la marca no son válidos.",
            )
        try:
            slug = slugify(brand_name)[:120]
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        if db.scalar(select(Brand.marca_id).where(Brand.marca_slug == slug)):
            raise HTTPException(status_code=409, detail="Ya existe una marca con ese nombre.")
        db.add(Brand(marca_marca=brand_name, marca_slug=slug, marca_orden=order))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Ya existe una marca con ese nombre.",
            ) from None
        return RedirectResponse("/admin/brands", status_code=status.HTTP_303_SEE_OTHER)

    @application.post("/admin/brands/{brand_id}/edit")
    def edit_brand(
        request: Request,
        brand_id: int,
        csrf: str = Form(),
        name: str = Form(),
        order: int = Form(),
        db: Session = Depends(db_dependency),
    ):
        current_admin(request, db)
        verify_csrf(request, csrf)
        brand = db.get(Brand, brand_id)
        if brand is None:
            raise HTTPException(status_code=404, detail="No se encontró la marca solicitada.")
        brand_name = name.strip().upper()
        if not brand_name or len(brand_name) > 100 or not 0 <= order <= 2_147_483_647:
            raise HTTPException(
                status_code=422,
                detail="El nombre o el orden de la marca no son válidos.",
            )
        try:
            slug = (
                "general"
                if brand.marca_slug == "general"
                else slugify(brand_name)[:120]
            )
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        if db.scalar(
            select(Brand.marca_id).where(
                Brand.marca_slug == slug, Brand.marca_id != brand_id
            )
        ):
            raise HTTPException(status_code=409, detail="Ya existe una marca con ese nombre.")
        brand.marca_marca = brand_name
        brand.marca_slug = slug
        brand.marca_orden = order
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="Ya existe una marca con ese nombre.",
            ) from None
        return RedirectResponse("/admin/brands", status_code=status.HTTP_303_SEE_OTHER)

    @application.post("/admin/brands/{brand_id}/delete")
    def delete_brand(
        request: Request,
        brand_id: int,
        csrf: str = Form(),
        db: Session = Depends(db_dependency),
    ):
        current_admin(request, db)
        verify_csrf(request, csrf)
        brand = db.get(Brand, brand_id)
        if brand is None:
            raise HTTPException(status_code=404, detail="No se encontró la marca solicitada.")
        if brand.marca_slug == "general":
            raise HTTPException(
                status_code=409,
                detail="No se puede eliminar la marca General del sistema.",
            )
        in_product = db.scalar(
            select(ProductBrand.producto_id)
            .where(ProductBrand.marca_id == brand_id)
            .limit(1)
        )
        in_orders = db.scalar(
            select(OrderItem.id).where(OrderItem.brand_id == brand_id).limit(1)
        )
        if in_product is not None or in_orders is not None:
            raise HTTPException(
                status_code=409,
                detail="Retira esta marca de los productos y conserva el historial de pedidos antes de eliminarla.",
            )
        db.delete(brand)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="No se puede eliminar la marca porque sigue en uso.",
            ) from None
        return RedirectResponse("/admin/brands", status_code=status.HTTP_303_SEE_OTHER)

    @application.get("/admin/orders", response_class=HTMLResponse)
    def admin_orders(
        request: Request, db: Session = Depends(db_dependency)
    ):
        current_admin(request, db)
        orders = db.scalars(
            select(Order).order_by(Order.created_at.desc()).limit(200)
        ).all()
        return templates.TemplateResponse(
            request=request,
            name="admin_orders.html",
            context=base_context(request, configured, orders=orders),
        )

    @application.get("/admin/orders/{order_id}", response_class=HTMLResponse)
    def admin_order_detail(
        request: Request, order_id: int, db: Session = Depends(db_dependency)
    ):
        current_admin(request, db)
        order = db.scalar(
            select(Order)
            .where(Order.orden_id == order_id)
            .options(selectinload(Order.items))
        )
        if order is None:
            raise HTTPException(status_code=404, detail="No se encontró el pedido solicitado.")
        return templates.TemplateResponse(
            request=request,
            name="admin_order.html",
            context=base_context(request, configured, order=order),
        )

    @application.post("/admin/orders/{order_id}/status")
    def change_order_status(
        request: Request,
        order_id: int,
        csrf: str = Form(),
        new_status: str = Form(),
        db: Session = Depends(db_dependency),
    ):
        current_admin(request, db)
        verify_csrf(request, csrf)
        if new_status not in STATUSES:
            raise HTTPException(status_code=422, detail="El estado del pedido no es válido.")
        order = db.scalar(
            select(Order)
            .where(Order.orden_id == order_id)
            .options(selectinload(Order.items))
            .with_for_update()
        )
        if order is None:
            raise HTTPException(status_code=404, detail="No se encontró el pedido solicitado.")
        if order.orden_status == "cancelled" and new_status != "cancelled":
            raise HTTPException(
                status_code=409,
                detail="Los pedidos cancelados no se pueden reabrir.",
            )
        if order.orden_status == "fulfilled" and new_status != "fulfilled":
            raise HTTPException(
                status_code=409,
                detail="Los pedidos entregados no se pueden modificar.",
            )
        if new_status == "cancelled" and order.orden_status != "cancelled":
            for item in order.items:
                if item.product_id is None or item.brand_id is None:
                    continue
                option = db.scalar(
                    select(ProductBrand)
                    .where(
                        ProductBrand.producto_id == item.product_id,
                        ProductBrand.marca_id == item.brand_id,
                    )
                    .with_for_update()
                )
                if option is None:
                    raise HTTPException(
                        status_code=409,
                        detail="Una marca reservada para este pedido ya no está disponible.",
                    )
                option.proma_existencia += item.quantity
        order.orden_status = new_status
        db.commit()
        return RedirectResponse(
            f"/admin/orders/{order.orden_id}", status_code=status.HTTP_303_SEE_OTHER
        )

    @application.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException):
        if error.status_code == status.HTTP_303_SEE_OTHER:
            return RedirectResponse(
                error.headers["Location"], status_code=status.HTTP_303_SEE_OTHER
            )
        if error.status_code == status.HTTP_404_NOT_FOUND:
            return templates.TemplateResponse(
                request=request,
                name="error.html",
                context=base_context(
                    request, configured, title="No encontramos esa página"
                ),
                status_code=404,
            )
        return PlainTextResponse(
            str(error.detail),
            status_code=error.status_code,
            headers=error.headers,
        )

    @application.exception_handler(RequestValidationError)
    async def request_validation_error(
        request: Request, error: RequestValidationError
    ):
        error_types = {item["type"] for item in error.errors()}
        if "missing" in error_types:
            message = "Completa todos los campos obligatorios."
        elif error_types & {
            "int_parsing",
            "int_type",
            "float_parsing",
            "float_type",
            "decimal_parsing",
        }:
            message = "Uno o más campos numéricos no son válidos."
        else:
            message = "Revisa los datos ingresados y vuelve a intentarlo."
        return JSONResponse({"detail": message}, status_code=422)

    return application


app = create_app()
