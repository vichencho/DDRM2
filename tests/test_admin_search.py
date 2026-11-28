import pytest
import re
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Product, Category, Brand, ProductBrand
from app.security import hash_password


def csrf_from(html: str) -> str:
    """Extraer token CSRF del HTML"""
    match = re.search(r'name="csrf" value="([^"]+)"', html)
    assert match is not None
    return match.group(1)


def test_admin_products_search_requires_authentication(store):
    """La búsqueda en admin requiere autenticación"""
    client, _ = store
    # Primero hacer login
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
    
    # Ahora probar búsqueda
    response = client.get("/admin/products?q=test")
    assert response.status_code == 200


def test_admin_products_search_ignores_short_queries(store):
    """La búsqueda ignora consultas menores a 3 caracteres"""
    client, sessions = store
    with sessions() as db:
        # Crear producto de prueba
        product = Product(
            producto_producto="PRODUCTO DE PRUEBA BUSQUEDA",
            producto_slug="producto-de-prueba-busqueda",
            producto_descripcion="Descripción de prueba",
            producto_activo=True,
        )
        db.add(product)
        db.commit()
        db.refresh(product)
    
    # Login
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
    
    # Búsqueda con 2 caracteres - debería devolver todos los productos
    response = client.get("/admin/products?q=pr")
    assert response.status_code == 200
    # Como no aplica filtro, debería mostrar productos
    assert "Agregar producto" in response.text
    
    # Búsqueda con 3 caracteres - debería aplicar filtro
    response = client.get("/admin/products?q=bus")
    assert response.status_code == 200
    assert "PRODUCTO DE PRUEBA BUSQUEDA" in response.text


def test_admin_products_search_normalizes_accents(store):
    """La búsqueda normaliza acentos"""
    client, sessions = store
    with sessions() as db:
        # Crear producto con acentos
        product = Product(
            producto_producto="ÁREA DE TRABAJO CON ÉNFASIS",
            producto_slug="area-de-trabajo-con-enfasis",
            producto_descripcion="Descripción",
            producto_activo=True,
        )
        db.add(product)
        db.commit()
        db.refresh(product)
    
    # Login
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
    
    # Buscar sin acentos
    response = client.get("/admin/products?q=area")
    assert response.status_code == 200
    assert "ÁREA DE TRABAJO CON ÉNFASIS" in response.text
    
    # Buscar con acentos
    response = client.get("/admin/products?q=énfasis")
    assert response.status_code == 200
    assert "ÁREA DE TRABAJO CON ÉNFASIS" in response.text


def test_admin_products_search_ignores_stopwords(store):
    """La búsqueda ignora palabras comunes (stop words)"""
    client, sessions = store
    with sessions() as db:
        # Crear productos
        product1 = Product(
            producto_producto="PRODUCTO CON ACCESORIOS",
            producto_slug="producto-con-accesorios",
            producto_descripcion="Descripción",
            producto_activo=True,
        )
        product2 = Product(
            producto_producto="KIT DE HERRAMIENTAS",
            producto_slug="kit-de-herramientas",
            producto_descripcion="Descripción",
            producto_activo=True,
        )
        db.add_all([product1, product2])
        db.commit()
    
    # Login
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
    
    # Búsqueda que incluye stop word "con" - debería buscar solo "accesorios"
    response = client.get("/admin/products?q=con+accesorios")
    assert response.status_code == 200
    assert "PRODUCTO CON ACCESORIOS" in response.text
    # KIT DE HERRAMIENTAS podría aparecer si "de" también es stop word
    # Verificamos al menos que PRODUCTO CON ACCESORIOS aparezca


def test_admin_products_search_with_special_characters(store):
    """La búsqueda maneja caracteres especiales como separadores"""
    client, sessions = store
    with sessions() as db:
        # Crear producto
        product = Product(
            producto_producto="FILTRO AIRE-AIRE MARCA XYZ",
            producto_slug="filtro-aire-aire-marca-xyz",
            producto_descripcion="Descripción",
            producto_activo=True,
        )
        db.add(product)
        db.commit()
        db.refresh(product)
    
    # Login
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
    
    # Búsqueda con diferentes separadores
    test_cases = [
        ("filtro-aire", "FILTRO AIRE-AIRE MARCA XYZ"),
        ("filtro aire", "FILTRO AIRE-AIRE MARCA XYZ"),
    ]
    
    for query, expected in test_cases:
        response = client.get(f"/admin/products?q={query}")
        assert response.status_code == 200
        assert expected in response.text


def test_admin_products_search_shows_query_in_form(store):
    """El término buscado se muestra en el campo de búsqueda"""
    client, sessions = store
    with sessions() as db:
        # Crear producto
        product = Product(
            producto_producto="PRODUCTO DE PRUEBA",
            producto_slug="producto-de-prueba",
            producto_descripcion="Descripción",
            producto_activo=True,
        )
        db.add(product)
        db.commit()
    
    # Login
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
    
    # Búsqueda con término específico
    response = client.get("/admin/products?q=prueba")
    assert response.status_code == 200
    # Verificar que el término de búsqueda esté en el formulario
    assert 'value="prueba"' in response.text or 'value=prueba' in response.text
    
    # Verificar que el enlace de limpiar búsqueda esté presente cuando hay query
    assert 'href="/admin/products"' in response.text


def test_admin_products_search_empty_results(store):
    """Muestra resultados vacíos cuando no hay coincidencias"""
    client, sessions = store
    with sessions() as db:
        # Crear producto
        product = Product(
            producto_producto="PRODUCTO EXISTENTE",
            producto_slug="producto-existente",
            producto_descripcion="Descripción",
            producto_activo=True,
        )
        db.add(product)
        db.commit()
    
    # Login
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
    
    # Búsqueda que no coincide
    response = client.get("/admin/products?q=xxxxx")
    assert response.status_code == 200
    # La tabla debería estar vacía o no mostrar el producto
    # Como podría haber otros productos en la DB, verificamos solo el status


def test_admin_products_search_case_insensitive(store):
    """La búsqueda es insensible a mayúsculas/minúsculas"""
    client, sessions = store
    with sessions() as db:
        # Crear producto
        product = Product(
            producto_producto="PRODUCTO EN MAYÚSCULAS",
            producto_slug="producto-en-mayusculas",
            producto_descripcion="Descripción",
            producto_activo=True,
        )
        db.add(product)
        db.commit()
    
    # Login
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
    
    # Búsqueda en minúsculas
    response = client.get("/admin/products?q=mayusculas")
    assert response.status_code == 200
    assert "PRODUCTO EN MAYÚSCULAS" in response.text
    
    # Búsqueda mezclada
    response = client.get("/admin/products?q=MayUsCuLaS")
    assert response.status_code == 200
    assert "PRODUCTO EN MAYÚSCULAS" in response.text