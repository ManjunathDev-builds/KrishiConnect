from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect

from app.core.config import get_settings


def test_alembic_single_head_and_clean_upgrade(tmp_path, monkeypatch):
    backend_dir = Path(__file__).resolve().parents[1]
    ini_path = backend_dir / "alembic.ini"
    cfg = Config(str(ini_path))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))

    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert len(heads) == 1, f"Expected single Alembic head, got {heads}"

    db_file = tmp_path / "isolated_migration_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    get_settings.cache_clear()
    cfg.set_main_option("sqlalchemy.url", db_url)

    try:
        command.upgrade(cfg, "head")
    finally:
        get_settings.cache_clear()

    engine = create_engine(db_url)
    tables = set(inspect(engine).get_table_names())
    engine.dispose()

    expected_tables = {
        "users",
        "farmer_listings",
        "orders",
        "farmer_suborders",
        "financial_ledger_entries",
        "business_subscriptions",
        "product_images",
        "user_consents",
        "account_deletion_requests",
        "notification_preferences",
        "device_push_tokens",
        "order_messages",
    }
    missing = expected_tables - tables
    assert not missing, f"Missing tables after migration: {missing}"
