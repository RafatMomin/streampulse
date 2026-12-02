"""Seed helper verifying Alembic reference data and optionally running baseline traffic."""

import asyncio
import logging

from sqlalchemy import text

from app.db.session import dispose_engine, get_session_factory

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("seed")


async def verify_seed() -> None:
    factory = get_session_factory()
    async with factory() as db:
        ec = (await db.execute(text("SELECT COUNT(*) FROM error_catalog"))).scalar_one()
        ar = (await db.execute(text("SELECT COUNT(*) FROM alert_rules"))).scalar_one()
        logger.info("Verified seed data: error_catalog=%d alert_rules=%d", ec, ar)
    await dispose_engine()


def main() -> None:
    asyncio.run(verify_seed())


if __name__ == "__main__":
    main()
