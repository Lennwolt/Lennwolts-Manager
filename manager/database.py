from pathlib import Path
import aiosqlite

DB_PATH = Path("data/manager.sqlite3")

SCHEMA = '''
CREATE TABLE IF NOT EXISTS guild_settings (
    guild_id INTEGER PRIMARY KEY,
    log_channel_id INTEGER,
    welcome_channel_id INTEGER,
    welcome_message TEXT DEFAULT 'Willkommen {mention} auf **{server}**!',
    leave_message TEXT DEFAULT '{user} hat den Server verlassen.',
    verified_role_id INTEGER,
    unverified_role_id INTEGER,
    autorole_id INTEGER,
    ticket_category_id INTEGER,
    ticket_support_role_id INTEGER
);
CREATE TABLE IF NOT EXISTS warnings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    moderator_id INTEGER NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    actor_id INTEGER,
    target_id INTEGER,
    event_type TEXT NOT NULL,
    details TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS ticket_panels (\n    guild_id INTEGER PRIMARY KEY,\n    ticket_category_id INTEGER NOT NULL,\n    support_role_id INTEGER NOT NULL,\n    panel_channel_id INTEGER NOT NULL,\n    panel_message TEXT NOT NULL,\n    categories_json TEXT NOT NULL\n);\nCREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    channel_id INTEGER NOT NULL UNIQUE,
    opener_id INTEGER NOT NULL,
    claimed_by INTEGER,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    closed_at TEXT
);
'''


async def initialize() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        await db.commit()


async def execute(query: str, params: tuple = ()) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(query, params)
        await db.commit()


async def fetchone(query: str, params: tuple = ()):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(query, params) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def fetchall(query: str, params: tuple = ()):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(query, params) as cur:
            return [dict(row) for row in await cur.fetchall()]


async def ensure_guild(guild_id: int) -> None:
    await execute(
        "INSERT OR IGNORE INTO guild_settings (guild_id) VALUES (?)",
        (guild_id,),
    )


async def setting(guild_id: int):
    await ensure_guild(guild_id)
    return await fetchone(
        "SELECT * FROM guild_settings WHERE guild_id = ?",
        (guild_id,),
    )
