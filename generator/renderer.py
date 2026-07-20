import asyncio
from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

from config import settings
from db.models import Certificate
from generator.layouts import CANVAS, LAYOUT, QR
from generator.qr import make_qr

PLACE_TEXT = {1: "1 МЕСТО", 2: "2 МЕСТО", 3: "3 МЕСТО"}


@lru_cache(maxsize=16)
def _font(size: int) -> ImageFont.FreeTypeFont:
    """Шрифты кэшируются — загрузка .ttf дороже самой отрисовки."""
    path = settings.fonts_dir / "Montserrat-Bold.ttf"
    if not path.exists():
        raise FileNotFoundError(
            f"Шрифт не найден: {path}. Положи Montserrat-Bold.ttf в fonts/"
        )
    return ImageFont.truetype(str(path), size)


def _fit_text(draw: ImageDraw.ImageDraw, text: str, size: int, max_width: int) -> ImageFont.FreeTypeFont:
    """Уменьшает кегль, пока строка не влезет в отведённую ширину."""
    while size > 24:
        font = _font(size)
        if draw.textlength(text, font=font) <= max_width:
            return font
        size -= 4
    return _font(24)


def _draw_field(draw: ImageDraw.ImageDraw, key: str, text: str) -> None:
    cfg = LAYOUT[key]
    if "max_width" in cfg:
        font = _fit_text(draw, text, cfg["size"], cfg["max_width"])
    else:
        font = _font(cfg["size"])
    draw.text(cfg["xy"], text, font=font, fill=cfg["color"], anchor=cfg["anchor"])


def _render_sync(
    template_file: str,
    name: str,
    club: str,
    place: int,
    minutes: int,
    issued_at: str,
    public_id: str,
    deeplink: str,
) -> bytes:
    template_path = settings.templates_dir / template_file
    if not template_path.exists():
        raise FileNotFoundError(f"Шаблон не найден: {template_path}")

    image = Image.open(template_path).convert("RGB")
    if image.size != CANVAS:
        image = image.resize(CANVAS, Image.LANCZOS)

    draw = ImageDraw.Draw(image)

    _draw_field(draw, "name", name.upper())
    _draw_field(draw, "place", PLACE_TEXT.get(place, ""))
    _draw_field(draw, "minutes", f"{minutes} МИНУТ")
    _draw_field(draw, "club", club)
    _draw_field(draw, "date", issued_at)
    _draw_field(draw, "public_id", public_id)

    qr_img = make_qr(deeplink, QR["size"], QR["border"])
    image.paste(qr_img, QR["xy"])

    buffer = BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


async def render(certificate: Certificate) -> bytes:
    """Точка входа. Pillow блокирующий — уводим в отдельный поток."""
    return await asyncio.to_thread(
        _render_sync,
        template_file=certificate.cert_type.template_file,
        name=certificate.user.full_name,
        club=certificate.club.name,
        place=certificate.place,
        minutes=certificate.minutes_total,
        issued_at=certificate.issued_at.strftime("%d.%m.%Y"),
        public_id=certificate.public_id,
        deeplink=settings.certificate_deeplink(certificate.public_id),
    )