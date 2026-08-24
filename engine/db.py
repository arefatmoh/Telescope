from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.orm import declarative_base
from sqlalchemy import text

from engine.config import settings

engine = create_async_engine(settings.database_url, echo=False, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
Base = declarative_base()


async def init_db():
    import engine.models  # noqa

    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)
        
        # Add TSVECTOR trigger for messages
        await conn.execute(text("""
            CREATE OR REPLACE FUNCTION messages_tsv_trigger() RETURNS trigger AS $$
            BEGIN
                NEW.tsv := to_tsvector('english', coalesce(NEW.text, ''));
                RETURN NEW;
            END
            $$ LANGUAGE plpgsql;
        """))
        await conn.execute(text("""
            DROP TRIGGER IF EXISTS tsvectorupdate ON messages;
            CREATE TRIGGER tsvectorupdate BEFORE INSERT OR UPDATE
            ON messages FOR EACH ROW EXECUTE FUNCTION
            messages_tsv_trigger();
        """))
        