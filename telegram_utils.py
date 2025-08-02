# telegram.py
import os
from telegram import Bot
import logging
import asyncio

logger = logging.getLogger(__name__)

async def send_telegram_message(message, bot_token, chat_id, reply_markup=None):
    """Gửi thông báo Telegram với tùy chọn reply_markup."""
    try:
        bot = Bot(token=bot_token)
        if reply_markup:
            await bot.send_message(chat_id=chat_id, text=message, reply_markup=reply_markup)
        else:
            await bot.send_message(chat_id=chat_id, text=message)
        logger.info("Sent Telegram message: %s", message)
    except Exception as e:
        logger.error("Failed to send Telegram message: %s", str(e))