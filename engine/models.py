from sqlalchemy import (
    Column,
    BigInteger,
    Integer,
    Text,
    DateTime,
    Float,
    Boolean,
    ForeignKey,
    Index,
    func,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from pgvector.sqlalchemy import Vector
from sqlalchemy.orm import relationship

from engine.db import Base
from engine.config import settings


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False)
    chat_id = Column(BigInteger, unique=True)
    created_at = Column(DateTime, server_default=func.now())

    subscriptions = relationship("Subscription", back_populates="user")


class Channel(Base):
    __tablename__ = "channels"

    id = Column(Integer, primary_key=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False)
    title = Column(Text)
    username = Column(Text, unique=True)
    access_hash = Column(BigInteger, nullable=True)
    private = Column(Boolean, default=False)
    last_sync_at = Column(DateTime)

    messages = relationship("Message", back_populates="channel")


class Subscription(Base):
    __tablename__ = "subscriptions"

    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    channel_id = Column(Integer, ForeignKey("channels.id"), primary_key=True)
    created_at = Column(DateTime, server_default=func.now())

    user = relationship("User", back_populates="subscriptions")
    channel = relationship("Channel")

    __table_args__ = (
        Index("ix_subscriptions_user_id", "user_id"),
    )


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    channel_id = Column(Integer, ForeignKey("channels.id"), nullable=False)
    telegram_msg_id = Column(BigInteger, nullable=False)
    sent_at = Column(DateTime, nullable=False)
    captured_at = Column(DateTime, server_default=func.now())
    text = Column(Text)
    media_type = Column(Text)
    link = Column(Text)
    views = Column(Integer, default=0)
    score = Column(Float, default=0.0)
    tsv = Column(TSVECTOR)

    channel = relationship("Channel", back_populates="messages")
    vectors = relationship(
        "ContentVector", back_populates="message", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_messages_channel_time", "channel_id", "sent_at"),
        Index("ix_messages_tsv", "tsv", postgresql_using="gin"),
    )


class ContentVector(Base):
    __tablename__ = "content_vectors"

    id = Column(Integer, primary_key=True, autoincrement=True)
    message_id = Column(
        Integer, ForeignKey("messages.id", ondelete="CASCADE"), nullable=False
    )
    text_chunk = Column(Text)
    embedding = Column(Vector(settings.embedding_dim), nullable=False)

    message = relationship("Message", back_populates="vectors")

    __table_args__ = (
        Index("ix_content_vectors_message_id", "message_id"),
        Index("ix_content_vectors_embedding", "embedding", postgresql_using="hnsw", postgresql_with={"m": 16, "ef_construction": 64}, postgresql_ops={"embedding": "vector_cosine_ops"}),
    )


class SavedMessage(Base):
    __tablename__ = "saved_messages"

    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    message_id = Column(Integer, ForeignKey("messages.id"), primary_key=True)
    created_at = Column(DateTime, server_default=func.now())


class SearchHistory(Base):
    __tablename__ = "searches"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    query = Column(Text, nullable=False)
    result_count = Column(Integer, default=0)
    searched_at = Column(DateTime, server_default=func.now())
    