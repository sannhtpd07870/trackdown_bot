# webhook.py
import os
import logging
from fastapi import FastAPI, Request, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import telegram
import discord
from discord.ext import commands
from database import init_db, get_or_create_user
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from dotenv import load_dotenv

logger = logging.getLogger(__name__)
load_dotenv()

# Khởi tạo Telegram bot
telegram_bot = telegram.Bot(token=os.getenv("TELEGRAM_BOT_TOKEN"))

# Khởi tạo Discord bot
discord_intents = discord.Intents.default()
discord_bot = commands.Bot(command_prefix='/', intents=discord_intents)

class AccountData(BaseModel):
    account: str
    nativeBalanceChange: int
    tokenBalanceChanges: List[dict]

class NativeTransfer(BaseModel):
    amount: int
    fromUserAccount: str
    toUserAccount: str

class Instruction(BaseModel):
    accounts: List[str]
    data: str
    innerInstructions: List[dict]
    programId: str

class WebhookData(BaseModel):
    accountData: List[AccountData]
    description: Optional[str] = None
    fee: int
    feePayer: str
    instructions: List[Instruction]
    nativeTransfers: List[NativeTransfer]
    signature: str
    slot: int
    source: str
    timestamp: int
    tokenTransfers: List[dict]
    transactionError: Optional[dict] = None
    type: str

def init_webhook_routes(app: FastAPI):
    """Khởi tạo route webhook."""
    
    @app.post("/webhook")
    async def webhook(request: Request, data: List[WebhookData]):
        """Xử lý webhook từ Helius."""
        # api_key = request.headers.get("x-api-key")  
        # logger.debug(f"📌 API key received: {api_key}")
        # logger.debug(f"🔐 Expected API key: {os.getenv('HELIUS_API_KEY')}")

        # if api_key != os.getenv("HELIUS_API_KEY"):
        #     logger.error("Invalid API key")
        #     raise HTTPException(status_code=401, detail="Invalid API key")
        
        conn = init_db()
        for transaction in data:
            try:
                # Tìm wallet address từ accountData hoặc feePayer
                wallet_address = transaction.feePayer
                if not wallet_address:
                    wallet_address = transaction.accountData[0].account if transaction.accountData else None
                if not wallet_address:
                    logger.debug(f"No wallet address found in transaction {transaction.signature}")
                    continue
                
                # Lấy user_id từ wallet_address
                c = conn.cursor()
                c.execute("SELECT user_id FROM RootWallets WHERE wallet_address = ?", (wallet_address,))
                user = c.fetchone()
                if not user:
                    logger.debug(f"No user found for wallet {wallet_address}")
                    continue
                user_id = user[0]
                
                # Lấy telegram_id và discord_id
                c.execute("SELECT telegram_id FROM Users WHERE user_id = ?", (user_id,))
                telegram_id = c.fetchone()[0]
                
                # Tạo thông báo
                amount = sum(transfer.amount for transfer in transaction.nativeTransfers) / 1_000_000_000  # Convert lamports to SOL
                from_account = transaction.feePayer
                to_accounts = ", ".join(transfer.toUserAccount for transfer in transaction.nativeTransfers)
                token = "SOL"  # Default to SOL for native transfers
                
                message = (
                    f"**Giao dịch mới**\n"
                    f"Ví: {wallet_address}\n"
                    f"Loại: {transaction.type}\n"
                    f"Số tiền: {amount:.9f} {token}\n"
                    f"Từ: {from_account}\n"
                    f"Đến: {to_accounts}\n"
                    f"Thời gian: <t:{transaction.timestamp}:R>\n"
                    f"Signature: {transaction.signature}"
                )
                
                # Gửi đến Telegram
                try:
                    keyboard = [[InlineKeyboardButton("Xem lộ trình", callback_data=f"view_path:{transaction.signature}")]]
                    markup = InlineKeyboardMarkup(keyboard)
                    await telegram_bot.send_message(
                        chat_id=telegram_id,
                        text=message,
                        parse_mode="HTML",
                        reply_markup=markup
                    )
                    logger.debug(f"Sent Telegram notification for transaction {transaction.signature}")
                except Exception as e:
                    logger.error(f"Failed to send Telegram notification: {str(e)}")
                
                # Gửi đến Discord
                try:
                    discord_user = await discord_bot.fetch_user(int(telegram_id))  # Giả sử telegram_id cũng là discord_id
                    embed = discord.Embed(
                        title="Giao dịch mới",
                        description=message,
                        color=discord.Color.blue()
                    )
                    view = discord.ui.View()
                    view.add_item(discord.ui.Button(label="Xem lộ trình", style=discord.ButtonStyle.primary, custom_id=f"view_path:{transaction.signature}"))
                    await discord_user.send(embed=embed, view=view)
                    logger.debug(f"Sent Discord notification for transaction {transaction.signature}")
                except Exception as e:
                    logger.error(f"Failed to send Discord notification: {str(e)}")
            
            except Exception as e:
                logger.error(f"Error processing transaction {transaction.signature}: {str(e)}")
                continue
        
        return {"status": "success"}