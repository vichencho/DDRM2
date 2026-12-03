from io import BytesIO
from pathlib import Path
import re
from uuid import uuid4

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
MAX_IMAGE_DIMENSION = 2000
IMAGE_KEY_PATTERN = re.compile(r"[a-f0-9]{32}\.webp\Z")


def normalize_image(content: bytes) -> bytes:
    if not content:
        raise ValueError("Selecciona un archivo de imagen.")
    if len(content) > MAX_IMAGE_BYTES:
        raise ValueError("La imagen no puede superar los 5 MB.")

    try:
        with Image.open(BytesIO(content)) as source:
            if source.format not in {"JPEG", "PNG", "WEBP"}:
                raise ValueError("Usa una imagen JPG, PNG o WebP.")
            if source.width * source.height > MAX_IMAGE_PIXELS:
                raise ValueError("La imagen supera la resolución máxima permitida.")
            source.load()
            image = ImageOps.exif_transpose(source)
            has_alpha = "A" in image.getbands() or "transparency" in image.info
            image = image.convert("RGBA" if has_alpha else "RGB")
            image.thumbnail(
                (MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION),
                Image.Resampling.LANCZOS,
            )
            output = BytesIO()
            image.save(output, format="WEBP", quality=85, method=6)
            return output.getvalue()
    except UnidentifiedImageError:
        raise ValueError("El archivo seleccionado no es una imagen válida.") from None
    except Image.DecompressionBombError:
        raise ValueError("La imagen supera la resolución máxima permitida.") from None
    except OSError:
        raise ValueError("No se pudo leer la imagen seleccionada.") from None


def store_image(media_root: str | Path, content: bytes) -> str:
    root = Path(media_root)
    root.mkdir(parents=True, exist_ok=True)
    key = f"{uuid4().hex}.webp"
    image_path = root / key
    temporary_path = root / f".{uuid4().hex}.tmp"
    try:
        temporary_path.write_bytes(content)
        temporary_path.replace(image_path)
    except OSError:
        temporary_path.unlink(missing_ok=True)
        raise
    return key


def delete_image(media_root: str | Path, image_key: str) -> None:
    if not IMAGE_KEY_PATTERN.fullmatch(image_key):
        raise ValueError("La clave de imagen del producto no es válida.")
    (Path(media_root) / image_key).unlink(missing_ok=True)
