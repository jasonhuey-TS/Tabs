"""
Creates all DB tables if they don't already exist.
Safe to run on every deploy - won't drop or modify existing tables.
"""
import asyncio
from sqlalchemy import text
from app.db.session import engine, Base
import app.models  # noqa: F401
import app.models.connector_config  # noqa: F401  (Integration Library table)
import app.models.reclamation  # noqa: F401  (License reclamation tables)
import app.models.user_profile  # noqa: F401  (Okta profile fields: cost center, division, ...)
import app.models.app_extras  # noqa: F401  (app settings, history, payments, documents, sentiment, roster, active days)

# create_all never alters an existing table, so columns added after a table first shipped go here.
# Every statement is idempotent and safe to run on each deploy.
MIGRATIONS = [
    "ALTER TABLE reclamation_workflows ADD COLUMN IF NOT EXISTS ask_users_slack BOOLEAN DEFAULT FALSE",
    "ALTER TABLE reclamation_workflows ADD COLUMN IF NOT EXISTS ask_users_per_run INTEGER DEFAULT 25",
    "ALTER TABLE reclamation_items ADD COLUMN IF NOT EXISTS asked_at TIMESTAMP WITH TIME ZONE",
    "ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS okta_id VARCHAR(255)",
    "ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS okta_status VARCHAR(50)",
    "ALTER TABLE app_settings ADD COLUMN IF NOT EXISTS certifications JSON",
    "ALTER TABLE app_settings ADD COLUMN IF NOT EXISTS app_function VARCHAR(120)",
    "ALTER TABLE app_settings ADD COLUMN IF NOT EXISTS app_subcategory VARCHAR(120)",
    "ALTER TABLE app_settings ADD COLUMN IF NOT EXISTS app_functions JSON",
    "ALTER TABLE app_settings ADD COLUMN IF NOT EXISTS zylo_category VARCHAR(120)",
    "UPDATE app_settings SET app_functions = json_build_array(app_function) WHERE app_function IS NOT NULL AND app_function <> '' AND app_functions IS NULL",
    "ALTER TABLE reclamation_workflows ADD COLUMN IF NOT EXISTS user_emails JSON",
    "ALTER TABLE app_payments ADD COLUMN IF NOT EXISTS payment_type VARCHAR(16) DEFAULT 'ap'",
    "ALTER TABLE app_payments ADD COLUMN IF NOT EXISTS source VARCHAR(32) DEFAULT 'manual'",
    "ALTER TABLE app_payments ADD COLUMN IF NOT EXISTS external_id VARCHAR(255)",
    "ALTER TABLE app_payments ADD COLUMN IF NOT EXISTS import_batch VARCHAR(64)",
    "CREATE UNIQUE INDEX IF NOT EXISTS ux_app_payments_external ON app_payments (source, external_id) WHERE external_id IS NOT NULL",
    "CREATE INDEX IF NOT EXISTS ix_app_payments_paid_on ON app_payments (paid_on)",
]


async def main():
    print("Creating database tables (if not exists)...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all, checkfirst=True)
        for statement in MIGRATIONS:
            await conn.execute(text(statement))
    print("Done.")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
