import asyncio

from db.engine import init_db, session_factory
from db.models import Club, CertificateType

CLUBS = ["Балашиха"]

TYPES = [
    ("playstation", "Игры в PlayStation", "playstation.png"),
]


async def main() -> None:
    # схема создаётся через: alembic upgrade head

    async with session_factory() as session:
        for name in CLUBS:
            session.add(Club(name=name))
        for code, title, template in TYPES:
            session.add(CertificateType(code=code, title=title, template_file=template))
        await session.commit()
    print("Готово")


if __name__ == "__main__":
    asyncio.run(main())
