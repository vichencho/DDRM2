from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    Column,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


producto_categoria = Table(
    "drr_tproducto_categoria",
    Base.metadata,
    Column(
        "procat_tproducto",
        ForeignKey("drr_tproducto.producto_id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "procat_tcategoria",
        ForeignKey("drr_tcategoria.categoria_id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class Category(Base):
    __tablename__ = "drr_tcategoria"

    categoria_id: Mapped[int] = mapped_column(primary_key=True)
    categoria_categoria: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False
    )
    categoria_slug: Mapped[str] = mapped_column(
        String(120), unique=True, nullable=False, index=True
    )
    categoria_orden: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    products: Mapped[list["Product"]] = relationship(
        secondary=producto_categoria, back_populates="categories"
    )


class Product(Base):
    __tablename__ = "drr_tproducto"

    producto_id: Mapped[int] = mapped_column(primary_key=True)
    producto_producto: Mapped[str] = mapped_column(String(160), nullable=False)
    producto_slug: Mapped[str] = mapped_column(
        "producto_slug", String(180), unique=True, nullable=False, index=True
    )
    producto_descripcion: Mapped[str] = mapped_column(
        "producto_descripcion", Text, nullable=False, default=""
    )
    producto_imagen_url: Mapped[str | None] = mapped_column(
        "producto_imagen_url", String(2048), nullable=True
    )
    producto_imagen_key: Mapped[str | None] = mapped_column(
        "producto_imagen_key", String(64), nullable=True
    )
    producto_activo: Mapped[bool] = mapped_column(
        "producto_activo", nullable=False, default=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )
    categories: Mapped[list[Category]] = relationship(
        secondary=producto_categoria, back_populates="products"
    )
    brand_options: Mapped[list["ProductBrand"]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )


class Brand(Base):
    __tablename__ = "drr_tmarca"
    __table_args__ = (
        CheckConstraint("marca_orden >= 0", name="ck_brand_order_nonnegative"),
    )

    marca_id: Mapped[int] = mapped_column(primary_key=True)
    marca_marca: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    marca_slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    marca_orden: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    product_options: Mapped[list["ProductBrand"]] = relationship(
        back_populates="brand", cascade="all, delete-orphan"
    )


class ProductBrand(Base):
    __tablename__ = "drr_tproducto_marca"
    __table_args__ = (
        CheckConstraint(
            "proma_precio_unitario >= 0",
            name="ck_product_brand_retail_price_nonnegative",
        ),
        CheckConstraint(
            "proma_precio_costo >= 0",
            name="ck_product_brand_cost_price_nonnegative",
        ),
        CheckConstraint(
            "proma_precio_unitario >= proma_precio_costo",
            name="ck_product_brand_retail_not_below_cost",
        ),
        CheckConstraint(
            "proma_precio_mayor IS NULL OR proma_precio_mayor >= proma_precio_costo",
            name="ck_product_brand_wholesale_not_below_cost",
        ),
        CheckConstraint(
            "proma_existencia >= 0",
            name="ck_product_brand_stock_nonnegative",
        ),
        CheckConstraint(
            "(proma_precio_mayor IS NULL OR "
            "proma_precio_mayor >= 0)",
            name="ck_product_brand_wholesale_pair",
        ),
    )

    producto_id: Mapped[int] = mapped_column(
        ForeignKey("drr_tproducto.producto_id", ondelete="CASCADE"),
        primary_key=True,
    )
    marca_id: Mapped[int] = mapped_column(
        ForeignKey("drr_tmarca.marca_id", ondelete="RESTRICT"),
        primary_key=True,
    )
    proma_precio_unitario: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    proma_precio_costo: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    proma_precio_mayor: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    proma_imagen_url: Mapped[str | None] = mapped_column(
        String(2048), nullable=True
    )
    proma_imagen_key: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    proma_cantidad_min_mayor: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    proma_existencia: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    product: Mapped[Product] = relationship(back_populates="brand_options")
    brand: Mapped[Brand] = relationship(back_populates="product_options")


class AdminUser(Base):
    __tablename__ = "drr_tadmin_users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ExchangeRate(Base):
    __tablename__ = "drr_ttasa_cambio"
    __table_args__ = (
        CheckConstraint("tasa_usd_ves > 0", name="ck_exchange_rate_positive"),
        CheckConstraint(
            "tasa_usd_ves_paralela > 0",
            name="ck_exchange_rate_parallel_positive",
        ),
    )

    tasa_id: Mapped[int] = mapped_column(primary_key=True)
    tasa_usd_ves: Mapped[Decimal] = mapped_column(Numeric(16, 6), nullable=False)
    tasa_usd_ves_paralela: Mapped[Decimal] = mapped_column(
        Numeric(16, 6), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class SystemParameter(Base):
    __tablename__ = "drr_tparametro"
    __table_args__ = (
        CheckConstraint(
            "parametro_tipodato IN ('NUMBER', 'STRING', 'DATETIME', 'BOOLEAN')",
            name="ck_system_parameter_data_type",
        ),
        UniqueConstraint(
            "parametro_grupo",
            "parametro_secuencia",
            name="uq_system_parameter_group_sequence",
        ),
    )

    parametro_id: Mapped[int] = mapped_column(primary_key=True)
    parametro_grupo: Mapped[str] = mapped_column(String(10), nullable=False)
    parametro_secuencia: Mapped[int] = mapped_column(Integer, nullable=False)
    parametro_parametro: Mapped[str] = mapped_column(String(30), nullable=False)
    parametro_valor: Mapped[str | None] = mapped_column(String(100), nullable=True)
    parametro_tipodato: Mapped[str] = mapped_column(String(12), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class Order(Base):
    __tablename__ = "drr_torden"
    __table_args__ = (
        CheckConstraint(
            "orden_status IN ('pending', 'confirmed', 'fulfilled', 'cancelled')",
            name="ck_orders_status",
        ),
        CheckConstraint("orden_total >= 0", name="ck_orders_total_nonnegative"),
        CheckConstraint("orden_exchange_rate > 0", name="ck_orders_exchange_rate_positive"),
    )

    orden_id: Mapped[int] = mapped_column(primary_key=True)
    orden_reference: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False, index=True
    )
    orden_tracking_token_hash: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False
    )
    orden_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending"
    )
    orden_customer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    orden_customer_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    orden_delivery_method: Mapped[str] = mapped_column(String(16), nullable=False)
    orden_delivery_address: Mapped[str | None] = mapped_column(
        String(500), nullable=True
    )
    orden_customer_notes: Mapped[str | None] = mapped_column(
        String(1000), nullable=True
    )
    orden_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    orden_total: Mapped[Decimal] = mapped_column(Numeric(16, 2), nullable=False)
    orden_exchange_rate: Mapped[Decimal] = mapped_column(
        Numeric(16, 6), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )


class OrderItem(Base):
    __tablename__ = "drr_torder_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_order_items_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="ck_order_items_price_nonnegative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("drr_torden.orden_id", ondelete="CASCADE")
    )
    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("drr_tproducto.producto_id", ondelete="SET NULL"), nullable=True
    )
    brand_id: Mapped[int] = mapped_column(
        ForeignKey("drr_tmarca.marca_id", ondelete="RESTRICT"), nullable=False
    )
    brand_name: Mapped[str] = mapped_column(String(100), nullable=False)
    product_name: Mapped[str] = mapped_column(String(160), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    order: Mapped[Order] = relationship(back_populates="items")
