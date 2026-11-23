from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from delve.core.settings import get_settings


class Base(DeclarativeBase):
    pass


engine = create_engine(
    get_settings().database_url,
    pool_pre_ping=True,
    connect_args={"connect_timeout": 2},
)
SessionLocal = sessionmaker(engine, expire_on_commit=False)
