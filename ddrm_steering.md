# DDRM (Distribuidora DRM) - Steering Document

## Información del Proyecto

**Nombre**: DDRM (Distribuidora DRM)
**Descripción**: Sistema de comercio electrónico B2B para gestión de catálogo de productos y pedidos, diseñado para ventas al detal y al mayor
**Stack Tecnológico**: FastAPI + Python + PostgreSQL + Docker
**Estado**: Proyecto activo con estructura completa
**Versión del Documento**: 1.2

### Política de Actualización del Documento Steering

**Regla de Actualización**: Cualquier modificación al proyecto DDRM que afecte significativamente:
1. La filosofía de diseño del sistema
2. La arquitectura descrita en este documento
3. Los flujos de negocio principales
4. Las convenciones y estándares establecidos
5. Los componentes tecnológicos clave

**Debe generar una nueva versión de este documento steering**, actualizando la sección correspondiente y la versión del documento. Esto asegura que el documento permanezca como una fuente de verdad actualizada y confiable para futuras interacciones con agentes de IA.

**Proceso de actualización**:
1. Identificar los cambios que afectan el alcance del documento
2. Actualizar la sección correspondiente del documento
3. Incrementar la versión del documento (ej: 1.0 → 1.1, 2.0 → 2.1)
4. Documentar los cambios realizados en una sección de "Historial de Cambios" si es significativo

## Arquitectura y Estructura

### Estructura de Directorios
```
DDRM/
├── app/                    # Aplicación principal
│   ├── main.py           # Punto de entrada FastAPI
│   ├── config.py         # Configuración y settings
│   ├── models.py         # Modelos SQLAlchemy
│   ├── db.py             # Configuración de base de datos
│   ├── pricing.py        # Lógica de precios
│   ├── security.py       # Seguridad y autenticación
│   ├── images.py         # Manejo de imágenes
│   ├── slugs.py          # Generación de slugs
│   ├── cli.py            # Comandos CLI
│   ├── static/           # Archivos estáticos (CSS, JS)
│   └── templates/        # Plantillas Jinja2
├── migrations/           # Migraciones Alembic
├── tests/               # Pruebas unitarias
├── docs/                # Documentación
├── deploy/              # Configuraciones de despliegue
├── scripts/             # Scripts de utilidad
└── varios archivos de configuración
```

### Componentes Principales

#### Backend (FastAPI)
- **FastAPI**: Framework principal, asíncrono
- **SQLAlchemy**: ORM para PostgreSQL
- **Alembic**: Migraciones de base de datos
- **Pillow**: Procesamiento de imágenes
- **Argon2**: Hash de contraseñas

#### Frontend
- **Jinja2**: Plantillas renderizadas en servidor
- **CSS personalizado**: `app/static/style.css`
- **JavaScript**: Scripts para funcionalidad interactiva

#### Infraestructura
- **Docker Compose**: Orquestación multi-servicio
- **PostgreSQL**: Base de datos
- **Caddy**: Reverse proxy con SSL automático
- **Nginx**: Servicio de imágenes estáticas

## Modelo de Datos

### Tablas Principales
1. **Productos** (`drr_tproducto`)
   - Productos base del catálogo
   - Relación muchos-a-muchos con categorías
   - Múltiples marcas por producto

2. **Categorías** (`drr_tcategoria`)
   - Organización de productos
   - Sistema jerárquico implícito

3. **Marcas** (`drr_tmarca`)
   - Marcas de productos
   - Cada producto puede tener múltiples marcas

4. **ProductBrand** (`drr_tproducto_marca`)
   - Asociación producto-marca
   - Precios, inventario y prioridad específicos

5. **Pedidos** (`drr_torden`)
   - Sistema de pedidos B2B
   - Estados: pending, confirmed, fulfilled, cancelled

6. **Tasas de Cambio** (`drr_ttasa_cambio`)
   - Tasas BCV y paralela en VES por USD
   - La conversión pública y los pedidos usan la tasa BCV

7. **Parámetros del Sistema** (`drr_tparametro`)
   - Administración de grupo, nombre, valor opcional y tipo de dato
   - Tipos admitidos: NUMBER, STRING, DATETIME y BOOLEAN

### Características del Modelo
- Precios almacenados en USD
- Conversión automática a VES
- Inventario por marca
- Sistema de slugs para URLs amigables
- Metadatos de fecha automáticos

## Flujos de Negocio

### Catálogo y Búsqueda
- Búsqueda a partir del 3er carácter
- Ignorado de stop words comunes
- Normalización de acentos
- Separadores intercambiables (guiones, barras, espacios)

### Sistema de Precios
1. **Almacenamiento**: Precios en USD
2. **Conversión**: Tasa BCV configurable; la tasa paralela se registra para consulta
3. **Formato**: Punto para miles, coma para decimales
4. **Mayoristas**: Reglas basadas en cantidad
5. **Múltiples marcas**: Precios específicos por marca

### Proceso de Pedido
1. **Carrito**: Sesión del usuario
2. **Validación**: Inventario en tiempo real
3. **Checkout**: Información de contacto
4. **Confirmación**: Resumen del pedido
5. **Seguimiento**: Token único de tracking

### Gestión de Imágenes
- Subida y validación de imágenes
- Conversión automática a WebP
- Redimensionamiento y optimización
- Almacenamiento en volumen Docker
- Servicio a través de Nginx

## Seguridad y Configuración

### Autenticación
- **Administradores**: Sistema de sesiones seguras
- **Contraseñas**: Hash con Argon2
- **Cookies**: HTTP-only, secure en producción

### Configuración por Entorno
- **Desarrollo**: Local, sin SSL, datos de prueba
- **Producción**: SSL automático, configuración de dominio real
- **Variables**: `.env` para secrets

### Headers de Seguridad
- CSP (Content Security Policy)
- HSTS (HTTP Strict Transport Security)
- X-Frame-Options
- X-Content-Type-Options

## Comandos y Utilidades

### Inicialización del Entorno
```bash
# Script de inicialización
./scripts/init-local.sh

# Arranque de desarrollo
docker compose -f compose.yaml -f compose.dev.yaml up --build

# Crear usuario administrador
docker compose exec app python -m app.cli create-admin

# Datos de prueba
docker compose exec app python -m app.cli seed-demo
docker compose exec app python -m app.cli seed-test-products
```

### Pruebas
```bash
# Ejecutar pruebas
docker compose -f compose.yaml -f compose.dev.yaml exec app python -m pytest
```

### Producción
```bash
# Despliegue de producción
docker compose -f compose.yaml -f compose.production.yaml up --build -d
```

## Convenciones y Estándares

### Código Python
- Tipado estático (type hints)
- Estructura modular clara
- Separación de responsabilidades
- Manejo de errores específico

### Base de Datos
- Nomenclatura en español para tablas
- IDs como claves primarias
- Relaciones explícitas con foreign keys
- Índices para búsquedas frecuentes

### Nombres de Archivos
- Snake_case para Python
- Kebab-case para templates HTML
- Nombres descriptivos y consistentes

## Consideraciones de Desarrollo

### Migraciones
- Alembic para gestión de esquema
- Migraciones incrementales
- Reversibilidad cuando sea posible

### Internacionalización
- Precios en USD con conversión a VES
- Formateo regional (punto para miles, coma para decimales)
- Configuración de moneda adaptable

### Escalabilidad
- Servicios Docker independientes
- Volúmenes para datos persistentes
- Proxy reverso para SSL y enrutamiento

## Errores Comunes y Soluciones

### Problemas de Conexión a BD
- Verificar variables de entorno DATABASE_URL
- Asegurar que PostgreSQL esté saludable
- Comprobar migraciones aplicadas

### Problemas de Imágenes
- Verificar permisos del volumen product_images
- Comprobar servicio Nginx de imágenes
- Validar formato y tamaño de imágenes

### Problemas de Precios
- Verificar tasa de cambio configurada
- Comprobar reglas de precios mayoristas
- Validar formato de moneda

## Mejores Prácticas para Agentes

1. **Lectura previa**: Siempre leer archivos relevantes antes de modificar
2. **Pruebas**: Ejecutar pruebas después de cambios significativos
3. **Migrations**: Crear migraciones Alembic para cambios de esquema
4. **Configuración**: Respetar variables de entorno y configuración existente
5. **Seguridad**: Seguir patrones de seguridad establecidos (CSRF, sanitización)
6. **Formato**: Mantener consistencia con el estilo de código existente

## Recursos de Referencia

- `Descripción_General`: Documentación técnica completa
- `README.md`: Instrucciones de uso y despliegue
- `docs/database-schema.md`: Esquema de base de datos
- `app/models.py`: Definiciones completas de modelos
- `app/config.py`: Configuración y settings

## Historial de Cambios

### Versión 1.1 (Octubre 2026)
- **Nueva funcionalidad**: Implementación de búsqueda en administración de productos
- **Detalles**:
  - Misma lógica de búsqueda que el catálogo público (a partir del 3er carácter, normalización de acentos, ignorado de stop words)
  - Campo de búsqueda integrado en el panel de administración
  - Estilos CSS actualizados para el formulario de búsqueda
  - Mantenimiento de consistencia con la funcionalidad existente del catálogo

### Versión 1.2 (Diciembre 2026)
- **Nueva funcionalidad**: Módulo administrativo para parámetros del sistema
- **Detalles**:
  - Tabla `drr_tparametro` con grupo, nombre, valor opcional, tipo de dato y fecha de actualización
  - Tipos restringidos a NUMBER, STRING, DATETIME y BOOLEAN
  - Operaciones administrativas de creación, edición y eliminación protegidas por sesión y CSRF

### Versión 1.0 (Octubre 2026)
- **Creación inicial**: Documento steering completo basado en análisis de la estructura del proyecto DDRM
- **Contenido**: Información del proyecto, arquitectura, modelo de datos, flujos de negocio, seguridad, comandos, convenciones y mejores prácticas
- **Política de actualización**: Establecida regla para generar nueva versión ante cambios significativos que afecten la filosofía o funcionalidad descrita

### Directrices para Actualizaciones Futuras

Al realizar cambios significativos al proyecto, seguir este proceso para el documento steering:

1. **Evaluar impacto**: Determinar si los cambios afectan áreas cubiertas por este documento
2. **Actualizar contenido**: Modificar las secciones relevantes manteniendo coherencia
3. **Incrementar versión**: Aumentar versión según semántica (1.0 → 1.1 para cambios menores, 1.0 → 2.0 para cambios mayores)
4. **Registrar cambios**: Documentar cambios en esta sección de historial
5. **Mantener consistencia**: Asegurar que todo el documento refleje el estado actual del proyecto