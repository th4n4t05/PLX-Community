"""Bounded, metadata-free raster ingestion. Never serve uploaded bytes directly."""
from io import BytesIO
import warnings
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD = 2 * 1024 * 1024
MAX_PIXELS = 12_000_000
MAX_OUTPUT = 64 * 1024
MAX_LIBRARY = 250
MAX_BATCH = 6


def normalize(upload):
    if not upload or not 0 < upload.size <= MAX_UPLOAD:
        raise ValueError('Image vide ou supérieure à 2 Mo.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(upload) as src:
                if src.format not in ('JPEG', 'PNG', 'WEBP') or getattr(src, 'n_frames', 1) != 1:
                    raise ValueError('Utilise une image JPG, PNG ou WebP fixe.')
                w, h = src.size
                if min(w, h) < 16 or max(w, h) > 4096 or w*h > MAX_PIXELS:
                    raise ValueError('Dimensions acceptées : 16 à 4096 px, 12 mégapixels maximum.')
                src.load()
                im = ImageOps.fit(ImageOps.exif_transpose(src).convert('RGBA'), (256, 256), Image.Resampling.LANCZOS)
                rgb = Image.new('RGB', (256, 256), '#182736')
                rgb.paste(im, mask=im.getchannel('A'))
                for quality in (86, 75, 60, 45):
                    out = BytesIO()
                    rgb.save(out, 'JPEG', quality=quality, optimize=True)
                    if out.tell() <= MAX_OUTPUT:
                        return out.getvalue()
    except (OSError, SyntaxError, UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning, OverflowError, TypeError, RuntimeError) as exc:
        raise ValueError('Image illisible ou non autorisée.') from exc
    raise ValueError('Image impossible à optimiser.')
