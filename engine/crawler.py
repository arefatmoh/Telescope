import asyncio
from datetime import datetime
from sqlalchemy import insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from telethon import TelegramClient
from engine.db import SessionLocal
from engine.models import Channel, Message, ContentVector
from engine.embeddings import embed_texts
from engine.config import settings


class ChannelCrawler:
    def __init__(self):
        self.client = TelegramClient("telescope_session", settings.api_id, settings.api_hash)

    async def index_channel(self, username: str, limit: int = 5000) -> int:
        await self.client.start()
        channel = await self.client.get_entity(username)

        async with SessionLocal() as db:
            # Upsert channel
            stmt = pg_insert(Channel).values(
                telegram_id=channel.id,
                title=channel.title,
                username=channel.username,
                access_hash=getattr(channel, "access_hash", None),
                private=bool(getattr(channel, "is_private", False)),
                last_sync_at=datetime.now(),
            )
            stmt = stmt.on_conflict_do_update(
                index_elements=[Channel.id],
                set_={"title": channel.title, "last_sync_at": datetime.now()},
            )
            await db.execute(stmt)

            channel_id = (await db.execute(select(Channel.id).where(Channel.username == username))).scalar()
            if channel_id is None:
                raise RuntimeError("Failed to create channel row")

            count = 0
            async for msg in self.client.iter_messages(channel, limit=limit):
                if not msg.text:
                    continue

                m_type = None
                if getattr(msg, 'photo', None): m_type = "photo"
                elif getattr(msg, 'video', None): m_type = "video"
                elif getattr(msg, 'audio', None): m_type = "audio"
                elif getattr(msg, 'web_preview', None): m_type = "link"
                elif getattr(msg, 'document', None): m_type = "document"

                link = f"https://t.me/{username}/{msg.id}"
                result = await db.execute(
                    insert(Message)
                    .values(
                        channel_id=channel_id,
                        telegram_msg_id=msg.id,
                        sent_at=msg.date,
                        text=msg.text,
                        media_type=m_type,
                        link=link,
                        views=getattr(msg, "views", 0),
                    )
                    .returning(Message.id)
                )
                message_id = result.scalar()

                vec = await embed_texts([msg.text[:500]])
                await db.execute(
                    insert(ContentVector).values(
                        message_id=message_id, text_chunk=msg.text[:500], embedding=vec[0].tolist()
                    )
                )

                count += 1
                if count % 100 == 0:
                    await db.commit()

            await db.commit()
            return count