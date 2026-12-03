# Esquema de la base de datos

Este documento describe el esquema relacional de PostgreSQL definido por los
modelos de SQLAlchemy y las migraciones Alembic.

## Convenciones

- `INTEGER` es el tipo de los identificadores y las cantidades enteras.
- `NUMERIC(p, s)` almacena importes decimales exactos: `p` es la precisión
  total y `s` la cantidad de decimales.
- `TIMESTAMP WITH TIME ZONE` corresponde a `DateTime(timezone=True)`.
- Los campos marcados como obligatorios son `NOT NULL`.
- Los valores predeterminados de la aplicación (por ejemplo, `active = true`,
  `stock = 0` y las fechas UTC) se asignan desde SQLAlchemy; la migración no
  define valores `DEFAULT` en PostgreSQL.
- Los `INTEGER PRIMARY KEY` se generan como identificadores autoincrementales
  por PostgreSQL al crear el esquema con la migración.

## Diagrama de relaciones

```mermaid
erDiagram
    DRR_TCATEGORIA ||--o{ DRR_TPRODUCTO_CATEGORIA : incluye
    DRR_TPRODUCTO ||--o{ DRR_TPRODUCTO_CATEGORIA : clasificado
    drr_torden ||--o{ drr_torder_items : contiene
    drr_tproducto o|--o{ drr_torder_items : referencia
    drr_tmarca ||--o{ drr_tproducto_marca : ofrece
    drr_tproducto ||--o{ drr_tproducto_marca : opciones
    drr_tmarca o|--o{ drr_torder_items : identifica
```

## Tablas

### `drr_tcategoria` (antes `categories`)

Categorías disponibles para clasificar productos.

| Columna | Tipo PostgreSQL | Nulo | Claves / restricciones | Descripción |
|---|---|---:|---|---|
| `categoria_id` | `INTEGER` | No | PK | Identificador autogenerado. |
| `categoria_categoria` | `VARCHAR(100)` | No | UNIQUE | Nombre de la categoría, normalizado a mayúsculas al crear o editar. |
| `categoria_slug` | `VARCHAR(120)` | No | UNIQUE; índice único `ix_drr_tcategoria_categoria_slug` | Identificador legible para URL, normalizado a minúsculas. |
| `categoria_orden` | `INTEGER` | No | — | Orden de presentación; la aplicación usa `0` como valor inicial. |

En el código Python se usan los atributos `Category.categoria_id`,
`Category.categoria_categoria`, `Category.categoria_slug` y
`Category.categoria_orden`.

### `drr_tproducto` (antes `products`)

Datos comunes del producto. La imagen general se muestra en el catálogo;
precios, inventario e imágenes específicas por marca se definen en
`drr_tproducto_marca`.

| Columna | Tipo PostgreSQL | Nulo | Claves / restricciones | Descripción |
|---|---|---:|---|---|
| `producto_id` | `INTEGER` | No | PK | Identificador autogenerado. |
| `producto_producto` | `VARCHAR(160)` | No | — | Nombre del producto; al crearlo o editarlo desde administración se almacena en mayúsculas. |
| `producto_slug` | `VARCHAR(180)` | No | UNIQUE; índice único `ix_drr_tproducto_producto_slug` | Identificador legible para URL. |
| `producto_descripcion` | `TEXT` | No | — | Descripción; la aplicación usa una cadena vacía como valor inicial. |
| `producto_imagen_url` | `VARCHAR(2048)` | Sí | — | URL de la imagen del producto. |
| `producto_imagen_key` | `VARCHAR(64)` | Sí | — | Nombre aleatorio del WebP en el volumen de imágenes, servido por `/media/`. |
| `producto_activo` | `BOOLEAN` | No | — | Indica si el producto está activo; la aplicación usa `true` inicialmente. |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | — | Fecha de creación en UTC, asignada por la aplicación. |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | No | — | Fecha de actualización en UTC, asignada por la aplicación. |

En el código Python estos campos se exponen con los mismos nombres
estandarizados: `Product.producto_id`, `Product.producto_producto`,
`Product.producto_slug`, `Product.producto_descripcion`,
`Product.producto_imagen_url`, `Product.producto_imagen_key` y
`Product.producto_activo`.

### `drr_tmarca`

Entidad maestra de marcas. `marca_orden` define la prioridad ascendente: para
mostrar el precio principal en el catálogo se utiliza la marca asociada con el
menor orden y, en caso de empate, el menor `marca_id`.

| Columna | Tipo PostgreSQL | Nulo | Claves / restricciones | Descripción |
|---|---|---:|---|---|
| `marca_id` | `INTEGER` | No | PK | Identificador autogenerado. |
| `marca_marca` | `VARCHAR(100)` | No | UNIQUE | Nombre visible de la marca; al crearla o editarla desde administración se almacena en mayúsculas. |
| `marca_slug` | `VARCHAR(120)` | No | UNIQUE | Identificador de marca; «General» conserva los datos heredados. |
| `marca_orden` | `INTEGER` | No | `ck_brand_order_nonnegative` | Prioridad configurable no negativa para elegir el precio principal. |

### `drr_tproducto_marca`

Relación entre producto y marca. Además de la asociación, guarda los precios y
el inventario independiente de esa combinación.

| Columna | Tipo PostgreSQL | Nulo | Claves / restricciones | Descripción |
|---|---|---:|---|---|
| `producto_id` | `INTEGER` | No | PK compuesta; FK a `drr_tproducto.producto_id` (`ON DELETE CASCADE`) | Producto. |
| `marca_id` | `INTEGER` | No | PK compuesta; FK a `drr_tmarca.marca_id` (`ON DELETE RESTRICT`); índice `ix_drr_tproducto_marca_marca_id` | Marca asociada. |
| `proma_precio_unitario` | `NUMERIC(12, 2)` | No | `ck_product_brand_retail_price_nonnegative` | Precio al detal de la marca. |
| `proma_precio_costo` | `NUMERIC(12, 2)` | No | `ck_product_brand_cost_price_nonnegative` | Precio de costo de la marca. |
| `proma_precio_mayor` | `NUMERIC(12, 2)` | Sí | `ck_product_brand_wholesale_pair` | Precio de venta al mayor; sigue siendo nullable en la base para preservar opciones heredadas sin precio. |
| `proma_cantidad_min_mayor` | `INTEGER` | Sí | — | Campo legado deprecado; se conserva por compatibilidad y no interviene en la regla de precios. |
| `proma_existencia` | `INTEGER` | No | `ck_product_brand_stock_nonnegative` | Inventario independiente para la marca. |
| `proma_imagen_url` | `VARCHAR(2048)` | Sí | — | URL HTTPS opcional de la imagen de esta combinación producto-marca. |
| `proma_imagen_key` | `VARCHAR(64)` | Sí | — | Nombre aleatorio del WebP de esta marca en el volumen persistente, servido por `/media/`. |

El precio al mayor debe ser no negativo y no menor que el precio de costo. La
administración exige configurarlo para cada marca seleccionada; las asociaciones
heredadas que aún lo tienen nulo no están disponibles en catálogo ni pueden
agregarse al carrito. Todos los pedidos usan siempre este precio. Para confirmar,
el total mayorista debe alcanzar el mínimo en USD de `drr_tparametro`
(`parametro_grupo = 'MINMONMAYR'`, `parametro_secuencia = 1`,
`parametro_tipodato = 'NUMBER'`); por debajo de ese monto el carrito sigue
editable, pero el checkout y la creación del pedido se bloquean. El precio al
detal se conserva como referencia, y la ganancia porcentual potencial se calcula
como `(detal - mayor) / mayor × 100`; no se calcula cuando el precio mayor es
cero. La antigua `proma_cantidad_min_mayor` se conserva, pero no se consulta ni
se edita. La clave primaria compuesta evita asociar dos veces la misma marca a
un producto. Cada asociación puede almacenar una imagen propia: el detalle del
producto presenta la imagen de la marca seleccionada, con la imagen general del
producto como alternativa; el catálogo sigue usando exclusivamente la imagen
general.

### `drr_tproducto_categoria` (antes `product_categories`)

Tabla de unión muchos-a-muchos entre productos y categorías.

| Columna | Tipo PostgreSQL | Nulo | Claves / restricciones | Descripción |
|---|---|---:|---|---|
| `procat_tproducto` | `INTEGER` | No | PK compuesta; FK a `drr_tproducto.producto_id` (`ON DELETE CASCADE`) | Producto asociado. |
| `procat_tcategoria` | `INTEGER` | No | PK compuesta; FK a `drr_tcategoria.categoria_id` (`ON DELETE CASCADE`) | Categoría asociada. |

La clave primaria está formada por (`procat_tproducto`, `procat_tcategoria`),
por lo que no se puede repetir una misma asociación.

### `drr_tadmin_users` (antes `admin_users`)

Usuarios con acceso a la administración.

| Columna | Tipo PostgreSQL | Nulo | Claves / restricciones | Descripción |
|---|---|---:|---|---|
| `id` | `INTEGER` | No | PK | Identificador autogenerado. |
| `username` | `VARCHAR(80)` | No | UNIQUE | Nombre de usuario. |
| `password_hash` | `VARCHAR(512)` | No | — | Hash de la contraseña; no almacena la contraseña en claro. |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | — | Fecha de creación en UTC, asignada por la aplicación. |

### `drr_torden` (antes `drr_torder`, originalmente `orders`)

Pedidos y datos de contacto y entrega asociados.

| Columna | Tipo PostgreSQL | Nulo | Claves / restricciones | Descripción |
|---|---|---:|---|---|
| `orden_id` | `INTEGER` | No | PK | Identificador autogenerado. |
| `orden_reference` | `VARCHAR(32)` | No | UNIQUE; índice único `ix_drr_torden_orden_reference` | Referencia pública del pedido. |
| `orden_tracking_token_hash` | `VARCHAR(64)` | No | UNIQUE | Hash del token usado para consultar el pedido. |
| `orden_status` | `VARCHAR(16)` | No | `ck_orders_status` | Estado interno: `pending`, `confirmed`, `fulfilled` o `cancelled`; la interfaz los presenta como Pendiente, Confirmado, Entregado y Cancelado. |
| `orden_customer_name` | `VARCHAR(120)` | No | — | Nombre del cliente. |
| `orden_customer_phone` | `VARCHAR(32)` | No | — | Teléfono del cliente. |
| `orden_delivery_method` | `VARCHAR(16)` | No | — | Método de entrega. |
| `orden_delivery_address` | `VARCHAR(500)` | Sí | — | Dirección de entrega, si aplica. |
| `orden_customer_notes` | `VARCHAR(1000)` | Sí | — | Notas del cliente. |
| `orden_currency` | `VARCHAR(3)` | No | — | Código de moneda. |
| `orden_total` | `NUMERIC(16, 2)` | No | `ck_orders_total_nonnegative` | Total del pedido; debe ser mayor o igual a cero. |
| `orden_exchange_rate` | `NUMERIC(16, 6)` | No | `ck_orders_exchange_rate_positive` | Tasa Bs/USD fijada al registrar el pedido. |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | — | Fecha de creación en UTC, asignada por la aplicación. |

### `drr_ttasa_cambio`

Configuración singleton de las tasas BCV y paralela, mantenida manualmente por
los administradores desde `/admin/exchange-rate`. El backend aplica a los
precios base al detal y al mayor el factor
`tasa_usd_ves_paralela / tasa_usd_ves` antes de mostrarlos o guardar un pedido.
Los precios base no se modifican en esta tabla de productos y el factor no se
expone en la interfaz pública. Las equivalencias finales en bolívares usan la
tasa BCV, por lo que corresponden al precio base convertido con la tasa
paralela. Cada pedido conserva el precio final calculado y su tasa BCV de
creación.

| Columna | Tipo PostgreSQL | Nulo | Claves / restricciones | Descripción |
|---|---|---:|---|---|
| `tasa_id` | `INTEGER` | No | PK; la aplicación usa el registro `1` | Identificador singleton. |
| `tasa_usd_ves` | `NUMERIC(16, 6)` | No | `ck_exchange_rate_positive` | Tasa BCV en bolívares por USD; debe ser mayor que cero. |
| `tasa_usd_ves_paralela` | `NUMERIC(16, 6)` | No | `ck_exchange_rate_parallel_positive` | Tasa paralela en bolívares por USD; debe ser mayor que cero. |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | No | — | Última actualización de la tasa. |

### `drr_tparametro`

Parámetros administrables del sistema. El tipo de dato se restringe a
`NUMBER`, `STRING`, `DATETIME` o `BOOLEAN`; el valor se almacena como texto y
puede ser nulo. Para permitir la confirmación de pedidos, configura el registro
de grupo `MINMONMAYR`, secuencia `1`, con un valor numérico que represente el
monto mínimo en USD del total calculado con precios al mayor. Si el registro no
existe, no se puede abrir checkout ni crear pedidos.

| Columna | Tipo PostgreSQL | Nulo | Claves / restricciones | Descripción |
|---|---|---:|---|---|
| `parametro_id` | `INTEGER` | No | PK | Identificador autogenerado. |
| `parametro_grupo` | `VARCHAR(10)` | No | — | Grupo lógico del parámetro. |
| `parametro_secuencia` | `INTEGER` | No | Única junto con `parametro_grupo` | Orden del parámetro dentro de su grupo. |
| `parametro_parametro` | `VARCHAR(30)` | No | — | Nombre del parámetro. |
| `parametro_valor` | `VARCHAR(100)` | Sí | — | Valor del parámetro en formato texto. |
| `parametro_tipodato` | `VARCHAR(12)` | No | `ck_system_parameter_data_type` | Tipo: `NUMBER`, `STRING`, `DATETIME` o `BOOLEAN`. |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | No | — | Fecha de actualización en UTC, asignada por la aplicación. |

### `drr_torder_items` (antes `order_items`)

Detalle de productos y precios guardados para cada pedido.

| Columna | Tipo PostgreSQL | Nulo | Claves / restricciones | Descripción |
|---|---|---:|---|---|
| `id` | `INTEGER` | No | PK | Identificador autogenerado. |
| `order_id` | `INTEGER` | No | FK a `drr_torden.orden_id` (`ON DELETE CASCADE`) | Pedido al que pertenece el detalle. |
| `product_id` | `INTEGER` | Sí | FK a `drr_tproducto.producto_id` (`ON DELETE SET NULL`) | Producto relacionado; se conserva el detalle aunque se elimine el producto. |
| `brand_id` | `INTEGER` | No | FK a `drr_tmarca.marca_id` (`ON DELETE RESTRICT`) | Marca del precio reservado. |
| `brand_name` | `VARCHAR(100)` | No | — | Nombre histórico de marca guardado al crear el pedido. |
| `product_name` | `VARCHAR(160)` | No | — | Nombre del producto guardado en el pedido. |
| `quantity` | `INTEGER` | No | `ck_order_items_quantity_positive` | Cantidad; debe ser mayor que cero. |
| `unit_price` | `NUMERIC(12, 2)` | No | `ck_order_items_price_nonnegative` | Precio unitario registrado; debe ser mayor o igual a cero. |

## Relaciones y borrado

- Una categoría puede relacionarse con muchos productos y un producto con
  muchas categorías, mediante `drr_tproducto_categoria`.
- Un pedido contiene sus detalles en `drr_torder_items`. Al borrar un pedido,
  PostgreSQL elimina en cascada sus detalles.
- `drr_torder_items.product_id` puede quedar en `NULL` al borrar un producto. El
  nombre y precio guardados en el detalle permiten conservar la información
  histórica del pedido.
- El inventario se reserva y se devuelve por combinación producto/marca.
- Los precios base permanecen almacenados en USD. Antes de publicar o cobrar,
  el backend aplica a los precios al detal y al mayor
  `precio_base × tasa_usd_ves_paralela / tasa_usd_ves`, redondeado a dos
  decimales. El factor no se envía al cliente.
- Los equivalentes en bolívares se calculan sobre el precio final usando la tasa
  BCV `drr_ttasa_cambio.tasa_usd_ves`; por tanto, equivalen al precio base
  convertido con la tasa paralela.
- Cada pedido conserva la tasa de cambio vigente al crearse; cambios posteriores
  no modifican los importes en bolívares de pedidos anteriores.
- El catálogo muestra una sola tarjeta por producto. El precio visible es el
  de la marca vendible asociada con menor `marca_orden`; en el detalle se puede
  elegir entre las marcas que tienen precio mayorista configurado.
- Una marca no se puede eliminar mientras esté asociada a productos o aparezca
  en el historial de pedidos.
- Al borrar un producto o una categoría, se eliminan en cascada sus
  asociaciones de `drr_tproducto_categoria`.

## Migración de referencia

La migración `0001_initial` crea el esquema original y
[`migrations/versions/0002_rename_tables.py`](../migrations/versions/0002_rename_tables.py)
renombra las tablas y sus índices al estándar DRR. La migración
[`migrations/versions/0003_rename_category_columns.py`](../migrations/versions/0003_rename_category_columns.py)
renombra las columnas de `drr_tcategoria` y
[`migrations/versions/0004_rename_product_columns.py`](../migrations/versions/0004_rename_product_columns.py)
renombra las columnas de `drr_tproducto`. La migración
[`migrations/versions/0005_rename_category_name.py`](../migrations/versions/0005_rename_category_name.py)
cambia `categoria_nombre` a `categoria_categoria`, preservando los datos.
La migración
[`migrations/versions/0006_rename_product_category_columns.py`](../migrations/versions/0006_rename_product_category_columns.py)
renombra las columnas de `drr_tproducto_categoria`, preservando las
asociaciones existentes. La migración
[`migrations/versions/0007_rename_order_table_and_columns.py`](../migrations/versions/0007_rename_order_table_and_columns.py)
renombra `drr_torder` a `drr_torden` y estandariza sus columnas, preservando
los pedidos existentes. La migración
[`migrations/versions/0008_add_brands_and_product_brand_pricing.py`](../migrations/versions/0008_add_brands_and_product_brand_pricing.py)
crea `drr_tmarca` y `drr_tproducto_marca`, mueve los precios e inventarios
actuales de cada producto a la marca «General» y conserva esa marca en los
detalles de pedidos ya registrados. Las migraciones se aplican al arrancar la
aplicación. La migración
[`migrations/versions/0009_rename_brand_name_column.py`](../migrations/versions/0009_rename_brand_name_column.py)
renombra `marca_nombre` a `marca_marca` sin alterar los valores existentes.
La migración
[`migrations/versions/0010_add_exchange_rate.py`](../migrations/versions/0010_add_exchange_rate.py)
crea `drr_ttasa_cambio` con una tasa inicial de `884.000000` Bs/USD y guarda
esa tasa en los pedidos existentes.
La migración
[`migrations/versions/0011_add_product_image_key.py`](../migrations/versions/0011_add_product_image_key.py)
agrega `producto_imagen_key` para asociar productos con archivos WebP del
volumen persistente de imágenes, sin cambiar las URLs HTTPS heredadas.

La migración
[`migrations/versions/0012_add_product_brand_cost_price.py`](../migrations/versions/0012_add_product_brand_cost_price.py)
agrega `proma_precio_costo` a `drr_tproducto_marca`, inicializa las opciones
existentes en `0.00` y establece una restricción de precio no negativo.
La migración
[`migrations/versions/0013_parallel_rate.py`](../migrations/versions/0013_parallel_rate.py)
agrega `tasa_usd_ves_paralela` e inicializa las filas existentes con la tasa BCV
actual para preservar una configuración válida.
La migración
[`migrations/versions/0014_system_parameters.py`](../migrations/versions/0014_system_parameters.py)
crea `drr_tparametro` y restringe los tipos de dato permitidos.
La migración
[`migrations/versions/0015_parameter_sequence.py`](../migrations/versions/0015_parameter_sequence.py)
agrega `parametro_secuencia`, asigna secuencias existentes por grupo y establece
la unicidad de la combinación `parametro_grupo` y `parametro_secuencia`.
La migración
[`migrations/versions/0016_wholesale_by_cart_amount.py`](../migrations/versions/0016_wholesale_by_cart_amount.py)
relaja la restricción mayorista para permitir precios sin cantidad mínima por
producto; los valores existentes de `proma_cantidad_min_mayor` se conservan.
La migración
[`migrations/versions/0017_product_brand_images.py`](../migrations/versions/0017_product_brand_images.py)
agrega `proma_imagen_url` y `proma_imagen_key` a `drr_tproducto_marca`, sin
modificar la imagen general ni las imágenes existentes de productos.
