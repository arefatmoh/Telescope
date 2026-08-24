import asyncio
import math

from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import select, delete

from engine.db import SessionLocal
from engine.models import User, Channel, Subscription, Message, SavedMessage, SearchHistory
from engine.crawler import ChannelCrawler
from engine.query_parser import QueryParser
from engine.search_service import SearchService
from engine.llm import answer_question
from bot.keyboards import main_menu, pagination_keyboard as result_keyboard

router = Router()

# Cache for active search sessions: {user_id: {"query": str, "results": [msg_ids]}}
SEARCH_SESSIONS = {}

def _cleanup_sessions():
    if len(SEARCH_SESSIONS) > 1000:
        # Simple cleanup to prevent unbounded memory leak
        keys = list(SEARCH_SESSIONS.keys())
        for k in keys[:500]:
            SEARCH_SESSIONS.pop(k, None)


@router.message(CommandStart())
async def cmd_start(message: Message):
    async with SessionLocal() as db:
        existing = (await db.execute(select(User).where(User.telegram_id == message.from_user.id))).scalar()
        if existing is None:
            db.add(User(telegram_id=message.from_user.id, chat_id=message.chat.id))
            await db.commit()
    await message.answer(
        "🔭 **Telescope** — your personal search engine for Telegram channels.\n\n"
        "Commands:\n"
        "`/add @channel` — index a channel\n"
        "`/search <query>` — smart search (without exact keywords? works too)\n"
        "`/ask <question>` — get an AI answer from your channels\n"
        "`/saved` — show saved posts\n"
        "`/remove @channel` — remove channel\n"
        "`/list` — show your channels",
        parse_mode="Markdown",
        reply_markup=main_menu(),
    )


@router.message(Command("list"))
async def cmd_list(message: Message):
    async with SessionLocal() as db:
        rows = (
            await db.execute(
                select(Channel)
                .join(Subscription, Subscription.channel_id == Channel.id)
                .where(Subscription.user_id == message.from_user.id)
            )
        ).scalars().all()
    if not rows:
        await message.answer("You have no channels. Add with /add @channel")
        return
    lines = [f"– @{c.username}" for c in rows]
    await message.answer(f"Your channels:\n" + "\n".join(lines))


@router.message(Command("add"))
async def cmd_add(message: Message):
    args = message.text.strip().split()
    if len(args) < 2:
        await message.answer("Usage: `/add @channel_name`", parse_mode="Markdown")
        return
    username = args[1].lstrip("@")
    status = await message.answer(f"📡 Indexing @{username} ... this can take a few minutes.")
    asyncio.create_task(add_channel_background(message, username, status))


async def add_channel_background(message: Message, username: str, status_msg: Message):
    crawler = ChannelCrawler()
    try:
        count = await crawler.index_channel(username, limit=5000)

        async with SessionLocal() as db:
            channel = (
                await db.execute(select(Channel).where(Channel.username == username))
            ).scalar()
            if channel:
                db.add(Subscription(user_id=message.from_user.id, channel_id=channel.id))
                await db.commit()

        await message.bot.edit_message_text(
            chat_id=status_msg.chat.id,
            message_id=status_msg.message_id,
            text=f"✅ Indexed **{count}** messages from {username}",
            parse_mode="Markdown",
        )
    except Exception as e:
        await message.bot.edit_message_text(
            chat_id=status_msg.chat.id,
            message_id=status_msg.message_id,
            text=f"❌ Failed: {e}",
        )


@router.message(Command("search"))
async def cmd_search(message: Message):
    query = message.text.replace("/search", "").strip()
    if not query:
        await message.answer("Provide a query, e.g. `/search transformer training`")
        return

    parser = QueryParser(query)
    service = SearchService()

    try:
        results = await service.search(message.from_user.id, parser.keywords, parser)
    except Exception as e:
        await message.answer(f"Search error: {e}")
        return

    if not results:
        await message.answer("No results found 😕")
        return

    ids = [r.id for r in results]
    _cleanup_sessions()
    SEARCH_SESSIONS[message.from_user.id] = ids

    # Store query history
    async with SessionLocal() as db:
        db.add(SearchHistory(user_id=message.from_user.id, query=query, result_count=len(ids)))
        await db.commit()

    await show_search_page(message, page=0)


async def show_search_page(message: Message | CallbackQuery, page: int):
    user_id = message.from_user.id if isinstance(message, Message) else message.message.chat.id
    ids = SEARCH_SESSIONS.get(user_id, [])
    if not ids:
        if isinstance(message, CallbackQuery):
            await message.answer("Session expired, run /search again")
        else:
            await message.answer("No active search session. Run /search")
        return

    per_page = 5
    total = len(ids)
    total_pages = math.ceil(total / per_page) if total else 1

    async with SessionLocal() as db:
        msgs = (
            await db.execute(
                select(Message, Channel)
                .join(Channel, Channel.id == Message.channel_id)
                .where(Message.id.in_(ids[page * per_page : (page + 1) * per_page]))
            )
        ).all()

    lines = [f"🔎 Results (page {page+1}/{total_pages}):"]
    for m, ch in msgs:
        snippet = (m.text or "").replace("\n", " ")[:200]
        lines.append(
            f"\n💡 @{ch.username} · {m.sent_at.strftime('%b %d')}\n"
            f"{snippet}\n"
            f"🔗 [Open]({m.link})"
        )

    text = "\n".join(lines)
    kb = result_keyboard(ids, page, per_page)

    if isinstance(message, CallbackQuery):
        await message.message.edit_text(text, parse_mode="Markdown", disable_web_page_preview=True, reply_markup=kb)
    else:
        await message.answer(text, parse_mode="Markdown", disable_web_page_preview=True, reply_markup=kb)


@router.callback_query(F.data.startswith("page:"))
async def page_callback(cb: CallbackQuery):
    action = cb.data.split(":")[1]
    user_id = cb.message.chat.id
    ids = SEARCH_SESSIONS.get(user_id, [])
    if not ids:
        await cb.answer("No session", show_alert=True)
        return

    current_page = next(
        (i for i, v in enumerate(SEARCH_SESSIONS.get(user_id + ":page", [0]))), 0
    )
    # Better: we store page in user id key
    page_map = SEARCH_SESSIONS.setdefault(user_id + ":page", 0)
    if action == "prev":
        page_map = max(0, page_map - 1)
    else:
        page_map = min(math.ceil(len(ids)/5)-1, page_map + 1)
    SEARCH_SESSIONS[user_id + ":page"] = page_map
    await show_search_page(cb, page_map)


@router.callback_query(F.data.startswith("save:"))
async def save_callback(cb: CallbackQuery):
    msg_id = int(cb.data.split(":")[1])
    async with SessionLocal() as db:
        db.add(SavedMessage(user_id=cb.from_user.id, message_id=msg_id))
        await db.commit()
    await cb.answer("Saved ✅", show_alert=True)


@router.callback_query(F.data.startswith("related:"))
async def related_callback(cb: CallbackQuery):
    msg_id = int(cb.data.split(":")[1])

    service = SearchService()
    related = await service.related(cb.from_user.id, msg_id, limit=5)

    if not related:
        await cb.answer("No related found", show_alert=True)
        return

    ids = [r.id for r in related]
    SEARCH_SESSIONS[cb.from_user.id] = ids
    await show_search_page(cb, 0)
@router.callback_query(F.data == "saved_list")
async def saved_list_cb(cb: CallbackQuery):
    async with SessionLocal() as db:
        rows = (
            await db.execute(
                select(Message, Channel)
                .join(SavedMessage, SavedMessage.message_id == Message.id)
                .join(Channel, Channel.id == Message.channel_id)
                .where(SavedMessage.user_id == cb.from_user.id)
                .limit(20)
            )
        ).all()
    if not rows:
        await cb.message.answer("No saved messages yet.")
        return
    
    lines = ["🔖 **Saved Messages:**\n"]
    for m, ch in rows:
        snippet = (m.text or "").replace("\n", " ")[:100]
        lines.append(f"• @{ch.username}: [{snippet}...]({m.link})")
    
    await cb.message.answer("\n".join(lines), parse_mode="Markdown", disable_web_page_preview=True)

@router.message(Command("ask"))
async def cmd_ask(message: Message):
    query = message.text.replace("/ask", "").strip()
    if not query:
        await message.answer("Provide a question, e.g. `/ask What is the latest on GPT-4?`")
        return
    
    parser = QueryParser(query)
    service = SearchService()
    
    results = await service.search(message.from_user.id, parser.keywords, parser)
    if not results:
        await message.answer("No relevant context found to answer your question.")
        return
        
    answer = await answer_question(query, results)
    await message.answer(answer)