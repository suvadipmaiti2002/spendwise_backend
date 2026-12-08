from alembic import command
from alembic.config import Config
from sqlalchemy.engine import Connection

from src.db.session import engine


def run_upgrade(connection: Connection, config: Config):

    config.attributes["connection"] = connection

    command.upgrade(config, "head")


async def run_migrations():

    config = Config("alembic.ini")

    async with engine.connect() as connection:
        await connection.run_sync(run_upgrade, config)