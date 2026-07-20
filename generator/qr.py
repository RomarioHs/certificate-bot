import qrcode
from PIL import Image
from qrcode.constants import ERROR_CORRECT_M


def make_qr(url: str, size: int, border: int = 8) -> Image.Image:
    """QR с белой подложкой — иначе не считается с тёмного фона."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_M,
        box_size=10,
        border=1,
    )
    qr.add_data(url)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    img = img.resize((size, size), Image.LANCZOS)

    canvas = Image.new("RGB", (size + border * 2, size + border * 2), "white")
    canvas.paste(img, (border, border))
    return canvas