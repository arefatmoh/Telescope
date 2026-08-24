import math
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def main_menu() -> InlineKeyboardMarkup:
    kb = [
        [InlineKeyboardButton(text="🔍 Search", switch_inline_query_current_chat="")],
        [InlineKeyboardButton(text="📥 Add channel", callback_data="add_channel")],
        [InlineKeyboardButton(text="🔖 Saved", callback_data="saved_list")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)


def pagination_keyboard(msg_ids, page=0, per_page=5):
    total = len(msg_ids)
    total_pages = math.ceil(total / per_page) if total else 1
    prev = "noop" if page == 0 else "page:prev"
    nxt = "noop" if page >= total_pages - 1 else "page:next"
    buttons = [
        InlineKeyboardButton("⬅️", callback_data=prev),
        InlineKeyboardButton(f"{page+1}/{total_pages}", callback_data="noop"),
        InlineKeyboardButton("➡️", callback_data=nxt),
    ]

    current_id = None
    if page < len(msg_ids):
        current_id = msg_ids[page]

    save_btn = []
    if current_id:
        save_btn = [
            InlineKeyboardButton("💾 Save", callback_data=f"save:{current_id}"),
            InlineKeyboardButton("↔️ Related", callback_data=f"related:{current_id}"),
        ]

    keyboard = [buttons]
    if save_btn:
        keyboard.append(save_btn)

    return InlineKeyboardMarkup(inline_keyboard=keyboard)