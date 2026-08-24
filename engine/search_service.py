import asyncio
import math

from sqlalchemy import select, text

from engine.db import SessionLocal
from engine.embeddings import embed_query
from engine.models import (
    Message,
    ContentVector,
    Channel,
    Subscription,
    User,
)
from engine.query_parser import QueryParser


class SearchService:
    """
    Hybrid search: semantic vector search + PostgreSQL full-text search.
    Fusion by Reciprocal Rank Fusion. Returns a ranked list of Message objects.
    """

    def __init__(self):
        self.top_k = 200

    async def _semantic_search(
        self, user_id: int, query: str, filters: QueryParser
    ) -> list[tuple[Message, float]]:
        query_emb = embed_query(query)

        async with SessionLocal() as db:
            stmt = (
                select(Message, ContentVector.embedding.cosine_distance(query_emb).label("dist"))
                .join(ContentVector, ContentVector.message_id == Message.id)
                .join(Channel, Channel.id == Message.channel_id)
                .join(Subscription, Subscription.channel_id == Channel.id)
                .where(Subscription.user_id == user_id)
                .order_by("dist")
                .limit(self.top_k)
            )

            if filters.channels:
                stmt = stmt.where(Channel.username.in_(filters.channels))
            if filters.after:
                stmt = stmt.where(Message.sent_at >= filters.after)
            if filters.before:
                stmt = stmt.where(Message.sent_at <= filters.before)
            if filters.has_media:
                stmt = stmt.where(Message.media_type == filters.has_media)

            rows = (await db.execute(stmt)).all()
            return [(msg, dist) for msg, dist in rows]

    async def _bm25_search(
        self, user_id: int, query: str, filters: QueryParser
    ) -> list[tuple[int, float]]:
        """Returns (msg_id, rank) pairs using PostgreSQL FTS."""

        if not query.strip():
            return []

        ts_query = query.strip()[:200]

        async with SessionLocal() as db:
            sql = """
                SELECT m.id, ts_rank(m.tsv, plainto_tsquery('english', :query)) AS rank
                FROM messages m
                JOIN channels c ON c.id = m.channel_id
                JOIN subscriptions s ON s.channel_id = c.id
                WHERE s.user_id = :user_id
                  AND m.tsv @@ plainto_tsquery('english', :query)
            """
            params = {"query": ts_query, "user_id": user_id}

            if filters.channels:
                sql += " AND c.username = ANY(:channels)"
                params["channels"] = filters.channels
            if filters.after:
                sql += " AND m.sent_at >= :after"
                params["after"] = filters.after
            if filters.before:
                sql += " AND m.sent_at <= :before"
                params["before"] = filters.before
            if filters.has_media:
                sql += " AND m.media_type = :media"
                params["media"] = filters.has_media

            sql += " ORDER BY rank DESC LIMIT :lim"
            params["lim"] = self.top_k

            rows = (await db.execute(text(sql), params)).all()
            return [(mid, float(rank)) for mid, rank in rows]

    async def search(
        self, user_id: int, query: str, filters: QueryParser
    ) -> list[Message]:
        sem_results, bm25_results = await asyncio.gather(
            self._semantic_search(user_id, query, filters),
            self._bm25_search(user_id, query, filters),
        )

        scores: dict[int, float] = {}

        # Reciprocal Rank Fusion
        for rank, (_, _) in enumerate(sem_results):
            mid = sem_results[rank][0].id
            scores[mid] = scores.get(mid, 0.0) + 1.0 / (60 + rank + 1)

        for rank, (mid, _) in enumerate(bm25_results):
            scores[mid] = scores.get(mid, 0.0) + 1.0 / (60 + rank + 1)

        msg_ids = sorted(scores, key=scores.get, reverse=True)[: self.top_k]

        if not msg_ids:
            return []

        async with SessionLocal() as db:
            msgs = (await db.execute(select(Message).where(Message.id.in_(msg_ids)))).scalars().all()

        return sorted(msgs, key=lambda m: scores[m.id], reverse=True)[: self.top_k]
    
    async def related(self, user_id, message_id, limit=10):
        async with SessionLocal() as db:
            msg = await db.get(Message, message_id)
            if not msg:
                return []
            query_text = msg.text or ""
            # simple: use text of original message as query
            filters = QueryParser("")
            return await self.search(user_id, query_text, filters) 