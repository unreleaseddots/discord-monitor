import aiomysql
import os
import json

_pool = None

async def get_pool():
    global _pool
    if _pool is None:
        _pool = await aiomysql.create_pool(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", 3306)),
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            db=os.getenv("DB_NAME"),
            charset="utf8mb4",
            autocommit=True,
            minsize=1,
            maxsize=5,
        )
    return _pool

async def insert_log(
    guild_id: int,
    event_type: str,
    user_id: int = None,
    user_tag: str = None,
    target_id: int = None,
    target_tag: str = None,
    channel_id: int = None,
    channel_name: str = None,
    content_before: str = None,
    content_after: str = None,
    extra: dict = None,
):
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO logs
                    (guild_id, event_type, user_id, user_tag, target_id, target_tag,
                     channel_id, channel_name, content_before, content_after, extra)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (
                    guild_id, event_type, user_id, user_tag,
                    target_id, target_tag, channel_id, channel_name,
                    content_before, content_after,
                    json.dumps(extra, ensure_ascii=False) if extra else None,
                ),
            )
