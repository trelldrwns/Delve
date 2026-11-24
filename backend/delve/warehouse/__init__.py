"""Warehouse (F9): Postgres -> silver Parquet -> DuckDB gold star schema."""

from sqlalchemy.orm import Session

from delve.ingest.bronze import Store
from delve.warehouse import build_gold, export_silver


def run(db: Session, store: Store) -> dict:
    """The nightly `warehouse` job: export silver, then rebuild gold from it."""
    exported = export_silver.export(db, store)
    return build_gold.build(store, meta=exported)
