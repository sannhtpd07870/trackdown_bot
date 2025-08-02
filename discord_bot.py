# discord_bot.py
import discord
from discord.ext import commands
import os
import logging
from dotenv import load_dotenv
from database import get_or_create_user, add_wallet, remove_wallet, list_wallets, update_wallet_params, get_wallet_params
from webhook_manager import register_wallet_with_helius, unregister_wallet_from_helius
from config import SOAK_TIME_SECONDS, AMOUNT_TOLERANCE
from asyncio import TimeoutError
import asyncio

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix='/', intents=intents)

def is_valid_solana_address(wallet_address: str) -> bool:
    """Kiểm tra địa chỉ Solana hợp lệ."""
    if not isinstance(wallet_address, str):
        return False
    if len(wallet_address) < 32 or len(wallet_address) > 44:
        return False
    import string
    allowed_chars = string.ascii_letters + string.digits
    return all(c in allowed_chars for c in wallet_address)

@bot.event
async def on_ready():
    logger.info(f"Discord bot logged in as {bot.user}")
    try:
        synced = await bot.tree.sync()
        logger.info(f"Synced {len(synced)} command(s)")
    except Exception as e:
        logger.error(f"Error syncing commands: {e}")

@bot.command()
async def start(ctx):
    """Xử lý lệnh /start."""
    logger.info(f"Received /start from user {ctx.author.id}")
    try:
        user_id = await get_or_create_user(discord_id=str(ctx.author.id))
        logger.info(f"User {ctx.author.id} registered with user_id {user_id}")
        await ctx.send(
            "🚀 Welcome to TrackdownBot!\n\n"
            "📋 Available commands:\n"
            "• /addwallet - Add a Solana wallet\n"
            "• /removewallet - Remove a Solana wallet\n"
            "• /listwallets - List wallets\n"
            "• /setparams - Configure wallet parameters\n"
            "• /getparams - View wallet parameters\n"
        )
    except Exception as e:
        logger.error(f"Error in /start command: {e}", exc_info=True)
        await ctx.send(f"❌ Error starting bot: {str(e)}")

@bot.command()
async def addwallet(ctx):
    """Xử lý lệnh /addwallet."""
    try:
        user_id = await get_or_create_user(discord_id=str(ctx.author.id))
        def check(m):
            return m.author.id == ctx.author.id and m.channel.id == ctx.channel.id
        await ctx.send("📝 Please enter the Solana wallet address:")
        msg = await bot.wait_for('message', check=check, timeout=60)
        wallet_address = msg.content.strip()
        if not is_valid_solana_address(wallet_address):
            await ctx.send("❌ Invalid Solana wallet address.")
            return
        await add_wallet(user_id, wallet_address, SOAK_TIME_SECONDS, AMOUNT_TOLERANCE)
        await register_wallet_with_helius(wallet_address)
        await ctx.send(f"✅ Added wallet: `{wallet_address}`")
    except Exception as e:
        logger.error(f"Error in /addwallet command: {e}", exc_info=True)
        await ctx.send(f"❌ Error: {str(e)}")

@bot.command()
async def removewallet(ctx):
    """Xử lý lệnh /removewallet."""
    try:
        user_id = await get_or_create_user(discord_id=str(ctx.author.id))
        def check(m):
            return m.author.id == ctx.author.id and m.channel.id == ctx.channel.id
        await ctx.send("🗑️ Please enter the Solana wallet address to remove:")
        msg = await bot.wait_for('message', check=check, timeout=60)
        wallet_address = msg.content.strip()
        if not is_valid_solana_address(wallet_address):
            await ctx.send("❌ Invalid Solana wallet address.")
            return
        count = await remove_wallet(user_id, wallet_address)
        if count:
            await unregister_wallet_from_helius(wallet_address)
            await ctx.send(f"✅ Removed wallet: `{wallet_address}`")
        else:
            await ctx.send(f"❌ Wallet not found: `{wallet_address}`")
    except Exception as e:
        logger.error(f"Error in /removewallet command: {e}", exc_info=True)
        await ctx.send(f"❌ Error: {str(e)}")

@bot.command()
async def listwallets(ctx):
    """Liệt kê ví của người dùng."""
    try:
        user_id = await get_or_create_user(discord_id=str(ctx.author.id))
        wallets = await list_wallets(user_id)
        if not wallets:
            await ctx.send("📭 You have no root wallets.")
            return
        response = "📋 **Root Wallets:**\n\n"
        for i, wallet in enumerate(wallets, 1):
            address, soak_time, amount_tolerance, active = wallet
            status_icon = "🟢" if active else "🔴"
            response += (
                f"{i}. {status_icon} `{address}`\n"
                f"   • Soak Time: {soak_time}s\n"
                f"   • Tolerance: {amount_tolerance*100:.1f}%\n\n"
            )
        await ctx.send(response)
    except Exception as e:
        logger.error(f"Error in /listwallets command: {e}", exc_info=True)
        await ctx.send(f"❌ Error listing wallets: {str(e)}")

@bot.command()
async def setparams(ctx):
    """Cấu hình tham số ví."""
    try:
        user_id = await get_or_create_user(discord_id=str(ctx.author.id))
        def check(m):
            return m.author.id == ctx.author.id and m.channel.id == ctx.channel.id
        await ctx.send("⚙️ Please enter the wallet address to configure:")
        msg = await bot.wait_for('message', check=check, timeout=60)
        wallet_address = msg.content.strip()
        if not is_valid_solana_address(wallet_address):
            await ctx.send("❌ Invalid Solana wallet address.")
            return
        await ctx.send("⏱️ Enter soak time (seconds, minimum 20):")
        msg = await bot.wait_for('message', check=check, timeout=60)
        try:
            soak_time = int(msg.content)
            if soak_time < 20:
                await ctx.send("❌ Soak time must be at least 20 seconds.")
                return
        except ValueError:
            await ctx.send("❌ Please enter a valid number for soak time.")
            return
        await ctx.send("📊 Enter amount tolerance (%, 0-100):")
        msg = await bot.wait_for('message', check=check, timeout=60)
        try:
            amount_tolerance_percent = float(msg.content)
            if not 0 <= amount_tolerance_percent <= 100:
                await ctx.send("❌ Amount tolerance must be between 0% and 100%.")
                return
            amount_tolerance = amount_tolerance_percent / 100
        except ValueError:
            await ctx.send("❌ Please enter a valid number for amount tolerance.")
            return
        count = await update_wallet_params(amount_tolerance)
        if count:
            await ctx.send(
                f"✅ Updated parameters for wallet `{wallet_address}`:\n"
                f"\n• Soak Time: {amount_tolerance_percent}s"
            )
        else:
                await f"❌ Wallet Not found: `{wallet_address}`"
                return
    except Exception as e:
        logger.error(f"Error in /setparams command: {e}", exc_info=True)
        await ctx.send(f"❌ Error updating parameters: {str(e)}")

@bot.command
async def getparams(ctx):
    """Xem tham số ví."""
    try:
        user_id = await get_or_create_user(discord_id=str(ctx.author_id.id))
        def check(m):
            return m.author.id == ctx.author.id and m.channel.id == ctx.channel_id
        await ctx.send("📊 Please enter the wallet address to view parameters:")
        msg = await bot.wait_for('message', check=check, timeout=60)
        wallet_address = msg.content.strip()
        if not is_valid_solana_address(wallet_address):
            await ctx.send("❌ Invalid wallet Solana wallet address.")
            return
        params = await get_wallet_params(user_id, wallet_address)
        if params:
            soak_time, amount_tolerance = params
            await ctx.send(
                f"📋 Parameters for wallet `{wallet_address}`:\n"
                f"• Soak Time: {soak_time}s\n"
                f"• Amount Tolerance: {amount_tolerance*100:.1f}%"
            )
        else:
            await ctx.send(f"❌ Wallet not found: `{wallet_address}`")
    except Exception as e:
        logger.error(f"Error in /getparams command: {e}", exc_info=True)
        await ctx.send(f"❌ Error: {str(e)}")

async def start_bot():
    """Khởi động Discord bot."""
    token = None
    try:
        token = os.getenv("DISCORD_BOT_TOKEN")
        if not token:
            raise ValueError("DISCORD_BOT_TOKEN not found in environment variables")
        await bot.start(token)
    except asyncio.CancelledError:
        logger.info("🛑 Discord bot shutdown initiated")
        raise
    except Exception as e:
        logger.error(f"❌ Failed to start Discord bot: {e}", exc_info=True)
        raise
    finally:
        if bot.is_ready():
            try:
                logger.info("🧹 Closing Discord bot...")
                async with asyncio.timeout(5):
                    await bot.close()
                logger.info("✅ Discord bot closed successfully")
            except asyncio.TimeoutError:
                logger.error("⚠️ Discord bot close timed out")
            except Exception as e:
                logger.error(f"❌ Error closing Discord bot: {e}")
        logger.info("🔚 Discord bot stopped gracefully")