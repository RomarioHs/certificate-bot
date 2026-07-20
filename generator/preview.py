# preview.py
import asyncio
from datetime import datetime
from types import SimpleNamespace

from generator.renderer import _render_sync

png = _render_sync(
    template_file="playstation.png",
    name="Иван Петров",
    club="SMP Центр",
    place=1,
    minutes=60,
    issued_at=datetime.now().strftime("%d.%m.%Y"),
    public_id="AbCdEf123456",
    deeplink="https://t.me/test_bot?start=cert_AbCdEf123456",
)
open("preview.png", "wb").write(png)
print("Смотри preview.png")