# DISTRIBUIDORA DRM

Catálogo y pedidos para ventas exclusivamente al mayor. El proyecto usa FastAPI,
plantillas Jinja, SQLAlchemy y PostgreSQL. La interfaz y los datos de ejemplo
son originales; no incorpora recursos ni contenido del sitio analizado.

## Desarrollo local

Requisitos: Docker Engine con Compose v2.

1. Genera un `.env` local con secretos aleatorios:

   ```sh
   ./scripts/init-local.sh
   ```

2. Arranca los servicios:

   ```sh
   docker compose -f compose.yaml -f compose.dev.yaml up --build
   ```

3. Abre <http://localhost:8080>. PostgreSQL y la aplicación no se publican
   fuera de la interfaz local.
4. Crea el primer usuario administrador:

   ```sh
   docker compose exec app python -m app.cli create-admin
   ```

   La contraseña se pide interactivamente y se almacena con Argon2.

Los datos de prueba son genéricos y se agregan sin duplicarlos:

```sh
docker compose exec app python -m app.cli seed-demo
```

Para agregar 100 productos sintéticos de repuestos y accesorios para
motocicletas al catálogo local de pruebas. Incluye referencias a modelos como
Honda CG 125, Yamaha YBR 125, Suzuki GN 125 y Bera BR 150. El comando es
idempotente y no funciona en producción:

```sh
docker compose exec app python -m app.cli seed-test-products
```

Las migraciones iniciales se aplican al arrancar la aplicación. Para detener el entorno:

```sh
docker compose -f compose.yaml -f compose.dev.yaml down
```

Los datos de PostgreSQL permanecen en un volumen Docker. Para eliminarlos se
requiere una acción explícita: `docker compose down --volumes`.

## Imágenes de productos

Desde la administración de productos puedes cargar imágenes JPG, PNG o WebP
de hasta 5 MB. El backend valida el contenido real, elimina metadatos,
redimensiona y convierte cada archivo a WebP con un nombre aleatorio. El
catálogo entrega esas imágenes desde `/media/` mediante un contenedor Nginx
separado, de solo lectura y sin puerto público. Caddy enruta las imágenes bajo
el mismo dominio HTTPS; las cargas pasan por FastAPI y están limitadas a 6 MB
en el proxy.

Las imágenes se guardan en el volumen Docker `product_images`, independiente
del contenedor y de PostgreSQL. El servicio `media-init` configura los permisos
de escritura del volumen para el usuario no privilegiado de FastAPI; Nginx lo
monta en solo lectura. Haz copias de seguridad de ese volumen junto con la base
de datos; restaurar solo PostgreSQL no recupera los archivos. Las URLs HTTPS
externas ya registradas continúan siendo compatibles. Una imagen cargada
localmente reemplaza la URL externa y puede cambiarse o quitarse desde la
edición del producto. Cada marca asociada puede tener además una imagen
independiente, administrada al crear o editar el producto; en el detalle, la
imagen de la marca seleccionada tiene prioridad y la imagen general del
producto se usa como alternativa. La tarjeta del catálogo conserva la imagen
general.

## Precios y pedidos

Cada producto puede asociarse a varias marcas, cada una con precio de costo,
precio al detal de referencia, precio al mayor y existencia propios. La
aplicación cobra siempre el precio al mayor; las marcas sin ese precio se
excluyen de la compra hasta que se configure. Para confirmar un pedido, el total
calculado exclusivamente con precios mayoristas debe alcanzar el monto mínimo
en USD del parámetro `MINMONMAYR`, secuencia `1`. El carrito se puede editar
mientras no alcance ese mínimo, pero no se puede abrir ni confirmar el checkout.
El catálogo destaca el precio al mayor y muestra el precio al detal como
referencia junto con la diferencia en USD y la ganancia porcentual potencial,
calculada como `(detal - mayor) / mayor × 100`; si el precio mayor es cero, el
porcentaje no se calcula. La antigua cantidad mínima por producto queda
deprecada y no participa en el cálculo. El catálogo muestra una sola tarjeta
por producto y toma el precio principal de la marca con menor prioridad
configurada; en el detalle se elige la marca deseada. El servidor vuelve a
validar precios, mínimo e inventario por marca al confirmar el pedido; no confía
en importes enviados por el navegador. Las unidades se descuentan del
inventario de esa marca al crear un pedido pendiente y se devuelven al
cancelarlo desde administración; no hay caducidad automática de reservas. Los
precios e inventarios existentes se migran a la marca «General».

El checkout registra el pedido y ofrece una opción de contacto por WhatsApp
cuando se configura `WHATSAPP_PHONE`. Aún no se procesan pagos en línea.

Los precios base se almacenan en USD. En `/admin/exchange-rate` se administran
las tasas BCV y paralela en bolívares por USD. Antes de mostrar o cobrar los
precios al detal y al mayor, el backend calcula el precio final como
`precio_base × tasa_paralela / tasa_BCV`; la tasa BCV debe ser mayor que cero.
El factor se aplica por igual a ambos precios, no se envía al navegador ni se
expone como parte de la interfaz. La equivalencia en bolívares se calcula sobre
el precio final usando la tasa BCV, lo que produce el equivalente de la tasa
paralela. Cada pedido guarda los precios finales y la tasa BCV vigente al
momento de registrarse, de modo que sus importes históricos no dependen de
cambios posteriores. Los importes se presentan con punto para miles, coma para
decimales y
el símbolo de moneda antes de la cifra (por ejemplo, `$1.234,56` y
`Bs. 1.091.351,04`).

Los parámetros generales del sistema se administran desde `/admin/parameters`.
Cada registro identifica su grupo, nombre, valor opcional y tipo de dato
(`NUMBER`, `STRING`, `DATETIME` o `BOOLEAN`).

La búsqueda del catálogo comienza a partir del tercer carácter, ignora
partículas frecuentes como «de», «para» y «con», no distingue vocales
acentuadas y trata guiones, barras, asteriscos y espacios como separadores
intercambiables.

## Producción

El despliegue de producción usa Caddy como proxy inverso y gestor automático de
certificados ACME/Let's Encrypt. Requiere un dominio configurado en DNS, acceso
entrante a TCP 80/443 y valores propios para los secretos. Parte del `.env`
generado en desarrollo: configura `SITE_DOMAIN` con tu dominio real y cambia
`APP_ENV` a `production` antes de desplegar. No uses el dominio de ejemplo ni
los secretos de desarrollo:

```sh
docker compose -f compose.yaml -f compose.production.yaml up --build -d
```

No se aplican cambios de SSH, firewall ni Fail2ban automáticamente. En
AlmaLinux esos pasos deben prepararse para el servidor concreto y revisarse
antes de ejecutarlos; los cambios de acceso remoto requieren una sesión de
recuperación disponible.

## Validación

```sh
docker compose -f compose.yaml -f compose.dev.yaml config --quiet
docker compose -f compose.yaml -f compose.dev.yaml exec app python -m pytest -q -p no:cacheprovider
```

El segundo comando de validación ejecuta las pruebas en el contenedor de
desarrollo, que incluye las dependencias declaradas en `requirements.txt`.
