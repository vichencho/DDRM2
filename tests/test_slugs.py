import pytest

from app.slugs import slugify


def test_slugify_preserves_base_letters_when_stripping_accents():
    assert slugify("Filtro de aceite de demostración") == "filtro-de-aceite-de-demostracion"


def test_slugify_rejects_names_without_ascii_letters_or_numbers():
    with pytest.raises(ValueError, match="letters or numbers"):
        slugify("日本語")
