# telegram_bot.py
import logging
import os
import asyncio
from telegram import Update, BotCommand
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)
from database import get_or_create_user, add_wallet, remove_wallet, list_wallets, update_wallet_params, get_wallet_params
from webhook_manager import register_wallet_with_helius, unregister_wallet_from_helius
from config import SOAK_TIME_SECONDS, AMOUNT_TOLERANCE
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

# Trạng thái cho ConversationHandler
WALLET_ADDRESS, SOAK_TIME, AMOUNT_TOLERANCE_STATE = range(3)

# Global application instance
telegram_application = None
telegram_app_lock = asyncio.Lock()

def is_valid_solana_address(wallet_address: str) -> bool:
    """Kiểm tra địa chỉ Solana hợp lệ."""
    if not isinstance(wallet_address, str):
        return False
    if len(wallet_address) < 32 or len(wallet_address) > 44:
        return False
    import string
    allowed_chars = string.ascii_letters + string.digits
    return all(c in allowed_chars for c in wallet_address)

async def send_message_with_retry(update: Update, text: str, parse_mode: str = None, max_retries: int = 3):
    """Gửi tin nhắn với retry nếu thất bại."""
    for attempt in range(max_retries):
        try:
            await update.message.reply_text(text, parse_mode=parse_mode)
            return
        except Exception as e:
            logger.warning(f"Failed to send message (attempt {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                await asyncio.sleep(1 * (2 ** attempt))
    logger.error(f"Failed to send message after {max_retries} attempts: {text}")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Xử lý lệnh /start."""
    logger.info(f"Received /start from user {update.effective_user.id}, chat {update.effective_chat.id}")
    try:
        user_id = await get_or_create_user(
            telegram_id=str(update.effective_user.id),
            chat_id=str(update.effective_chat.id)
        )
        logger.info(f"User {update.effective_user.id} registered with user_id {user_id}")
        await send_message_with_retry(
            update,
            "🚀 Chào mừng bạn đến với TrackdownBot!\n\n"
            "📋 Các lệnh khả dụng:\n"
            "• /addwallet - Thêm ví Solana\n"
            "• /removewallet - Xóa ví Solana\n"
            "• /listwallets - Liệt kê ví\n"
            "• /setparams - Cấu hình tham số ví\n"
            "• /getparams - Xem tham số ví\n"
            "• /cancel - Hủy thao tác hiện tại"
        )
    except Exception as e:
        logger.error(f"Error in /start command: {e}", exc_info=True)
        await send_message_with_retry(update, f"❌ Lỗi khi khởi động bot: {str(e)}")

async def add_wallet_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Xử lý lệnh /addwallet."""
    try:
        await get_or_create_user(
            telegram_id=str(update.effective_user.id),
            chat_id=str(update.effective_chat.id)
        )
        context.user_data['action'] = 'add_wallet'
        await send_message_with_retry(update, "📝 Vui lòng nhập địa chỉ ví Solana:")
        return WALLET_ADDRESS
    except Exception as e:
        logger.error(f"Error in add_wallet_command: {e}", exc_info=True)
        await send_message_with_retry(update, f"❌ Lỗi: {str(e)}")
        return ConversationHandler.END

async def remove_wallet_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Xử lý lệnh /removewallet."""
    try:
        await get_or_create_user(
            telegram_id=str(update.effective_user.id),
            chat_id=str(update.effective_chat.id)
        )
        context.user_data['action'] = 'remove_wallet'
        await send_message_with_retry(update, "🗑️ Vui lòng nhập địa chỉ ví Solana để xóa:")
        return WALLET_ADDRESS
    except Exception as e:
        logger.error(f"Error in remove_wallet_command: {e}", exc_info=True)
        await send_message_with_retry(update, f"❌ Lỗi: {str(e)}")
        return ConversationHandler.END

async def set_params_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Bắt đầu cấu hình tham số ví."""
    try:
        await get_or_create_user(
            telegram_id=str(update.effective_user.id),
            chat_id=str(update.effective_chat.id)
        )
        context.user_data['action'] = 'set_params'
        await send_message_with_retry(update, "⚙️ Vui lòng nhập địa chỉ ví để cấu hình:")
        return WALLET_ADDRESS
    except Exception as e:
        logger.error(f"Error in set_params_command: {e}", exc_info=True)
        await send_message_with_retry(update, f"❌ Lỗi: {str(e)}")
        return ConversationHandler.END

async def get_params_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Xem tham số ví."""
    try:
        await get_or_create_user(
            telegram_id=str(update.effective_user.id),
            chat_id=str(update.effective_chat.id)
        )
        context.user_data['action'] = 'get_params'
        await send_message_with_retry(update, "📊 Vui lòng nhập địa chỉ ví để xem tham số:")
        return WALLET_ADDRESS
    except Exception as e:
        logger.error(f"Error in get_params_command: {e}", exc_info=True)
        await send_message_with_retry(update, f"❌ Lỗi: {str(e)}")
        return ConversationHandler.END

async def handle_wallet_address(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Xử lý địa chỉ ví dựa trên action."""
    wallet_address = update.message.text.strip()
    
    if not is_valid_solana_address(wallet_address):
        await send_message_with_retry(update, "❌ Địa chỉ ví Solana không hợp lệ. Vui lòng nhập lại:")
        return WALLET_ADDRESS
    
    action = context.user_data.get('action')
    user_id = await get_or_create_user(
        telegram_id=str(update.effective_user.id),
        chat_id=str(update.effective_chat.id)
    )
    
    try:
        if action == 'add_wallet':
            await add_wallet(user_id, wallet_address, SOAK_TIME_SECONDS, AMOUNT_TOLERANCE)
            await register_wallet_with_helius(wallet_address)
            await send_message_with_retry(update, f"✅ Đã thêm ví: `{wallet_address}`", parse_mode='Markdown')
            return ConversationHandler.END
        elif action == 'remove_wallet':
            count = await remove_wallet(user_id, wallet_address)
            if count:
                await unregister_wallet_from_helius(wallet_address)
                await send_message_with_retry(update, f"✅ Đã xóa ví: `{wallet_address}`", parse_mode='Markdown')
            else:
                await send_message_with_retry(update, f"❌ Không tìm thấy ví: `{wallet_address}`", parse_mode='Markdown')
            return ConversationHandler.END
        elif action == 'set_params':
            context.user_data["wallet_address"] = wallet_address
            await send_message_with_retry(update, "⏱️ Nhập thời gian ngâm (giây, tối thiểu 20):")
            return SOAK_TIME
        elif action == 'get_params':
            params = await get_wallet_params(user_id, wallet_address)
            if params:
                soak_time, amount_tolerance = params
                await send_message_with_retry(
                    update,
                    f"📊 Tham số ví `{wallet_address}`:\n"
                    f"• Soak Time: {soak_time}s\n"
                    f"• Amount Tolerance: {amount_tolerance*100:.1f}%",
                    parse_mode='Markdown'
                )
            else:
                await send_message_with_retry(update, f"❌ Không tìm thấy ví: `{wallet_address}`", parse_mode='Markdown')
            return ConversationHandler.END
    except Exception as e:
        logger.error(f"Error handling wallet address for action {action}: {e}", exc_info=True)
        await send_message_with_retry(update, f"❌ Lỗi khi xử lý ví: {str(e)}")
        return ConversationHandler.END

async def receive_soak_time(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Nhận soak_time và yêu cầu amount_tolerance."""
    try:
        soak_time = int(update.message.text)
        if soak_time < 20:
            await send_message_with_retry(update, "❌ Thời gian ngâm phải tối thiểu 20 giây. Vui lòng nhập lại:")
            return SOAK_TIME
        context.user_data["soak_time"] = soak_time
        await send_message_with_retry(update, "📊 Nhập sai số số tiền (%, từ 0-100):")
        return AMOUNT_TOLERANCE_STATE
    except ValueError:
        await send_message_with_retry(update, "❌ Vui lòng nhập số hợp lệ cho thời gian ngâm:")
        return SOAK_TIME
    except Exception as e:
        logger.error(f"Error in receive_soak_time: {e}", exc_info=True)
        await send_message_with_retry(update, f"❌ Lỗi: {str(e)}")
        return ConversationHandler.END

async def receive_amount_tolerance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Nhận amount_tolerance và cập nhật tham số ví."""
    try:
        amount_tolerance_percent = float(update.message.text)
        if not 0 <= amount_tolerance_percent <= 100:
            await send_message_with_retry(update, "❌ Sai số số tiền phải từ 0% đến 100%. Vui lòng nhập lại:")
            return AMOUNT_TOLERANCE_STATE
        amount_tolerance = amount_tolerance_percent / 100
        user_id = await get_or_create_user(
            telegram_id=str(update.effective_user.id),
            chat_id=str(update.effective_chat.id)
        )
        wallet_address = context.user_data["wallet_address"]
        soak_time = context.user_data["soak_time"]
        count = await update_wallet_params(user_id, wallet_address, soak_time, amount_tolerance)
        if count:
            await send_message_with_retry(
                update,
                f"✅ Đã cập nhật tham số cho ví `{wallet_address}`:\n"
                f"• Soak Time: {soak_time}s\n"
                f"• Amount Tolerance: {amount_tolerance_percent}%",
                parse_mode='Markdown'
            )
        else:
            await send_message_with_retry(update, f"❌ Không tìm thấy ví: `{wallet_address}`", parse_mode='Markdown')
        return ConversationHandler.END
    except ValueError:
        await send_message_with_retry(update, "❌ Vui lòng nhập số hợp lệ cho sai số số tiền:")
        return AMOUNT_TOLERANCE_STATE
    except Exception as e:
        logger.error(f"Error updating wallet parameters: {e}", exc_info=True)
        await send_message_with_retry(update, f"❌ Lỗi khi cập nhật tham số: {str(e)}")
        return ConversationHandler.END

async def list_wallets_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Liệt kê ví của người dùng."""
    try:
        user_id = await get_or_create_user(
            telegram_id=str(update.effective_user.id),
            chat_id=str(update.effective_chat.id)
        )
        wallets = await list_wallets(user_id)
        if not wallets:
            await send_message_with_retry(update, "📭 Bạn chưa có ví gốc nào.")
            return
        response = "📋 **Danh sách ví gốc:**\n\n"
        for i, wallet in enumerate(wallets, 1):
            address, soak_time, amount_tolerance, active = wallet
            status_icon = "🟢" if active else "🔴"
            response += (
                f"{i}. {status_icon} `{address}`\n"
                f"   • Soak Time: {soak_time}s\n"
                f"   • Tolerance: {amount_tolerance*100:.1f}%\n\n"
            )
        await send_message_with_retry(update, response, parse_mode='Markdown')
    except Exception as e:
        logger.error(f"Error listing wallets: {e}", exc_info=True)
        await send_message_with_retry(update, f"❌ Lỗi khi liệt kê ví: {str(e)}")

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Hủy bỏ ConversationHandler."""
    context.user_data.clear()
    await send_message_with_retry(update, "🚫 Thao tác đã bị hủy.")
    return ConversationHandler.END

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    """Xử lý lỗi của bot."""
    logger.error(f"Exception while handling an update: {context.error}", exc_info=True)
    if update and (update.message or update.callback_query):
        try:
            if update.callback_query:
                await update.callback_query.message.reply_text("❌ Đã xảy ra lỗi hệ thống...")
            else:
                await update.effective_message.reply_text("❌ Đã xảy ra lỗi hệ thống...")
        except Exception as e:
            logger.error(f"Failed to send error message: {e}")

def setup_conversation_handler():
    """Thiết lập ConversationHandler."""
    return ConversationHandler(
        entry_points=[
            CommandHandler("addwallet", add_wallet_command),
            CommandHandler("removewallet", remove_wallet_command),
            CommandHandler("setparams", set_params_command),
            CommandHandler("getparams", get_params_command),
        ],
        states={
            WALLET_ADDRESS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_wallet_address),
            ],
            SOAK_TIME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_soak_time),
            ],
            AMOUNT_TOLERANCE_STATE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_amount_tolerance),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        per_message=False,
    )

async def get_telegram_application():
    """Lấy hoặc tạo telegram application instance."""
    global telegram_application
    async with telegram_app_lock:
        if telegram_application is None:
            token = os.getenv("TELEGRAM_BOT_TOKEN")
            if not token:
                raise ValueError("TELEGRAM_BOT_TOKEN not found in environment variables")
            telegram_application = Application.builder().token(token).build()
            # Thiết lập commands
            commands = [
                BotCommand("start", "Khởi động bot"),
                BotCommand("addwallet", "Thêm ví gốc"),
                BotCommand("removewallet", "Xóa ví gốc"),
                BotCommand("listwallets", "Liệt kê ví gốc"),
                BotCommand("setparams", "Cấu hình tham số ví"),
                BotCommand("getparams", "Xem tham số ví"),
                BotCommand("cancel", "Hủy thao tác hiện tại")
            ]
            # Thêm handlers
            telegram_application.add_handler(setup_conversation_handler())
            telegram_application.add_handler(CommandHandler("start", start))
            telegram_application.add_handler(CommandHandler("listwallets", list_wallets_command))
            telegram_application.add_error_handler(error_handler)
            # Khởi tạo application
            await telegram_application.initialize()
            await telegram_application.bot.set_my_commands(commands)
            logger.info("✅ Telegram application initialized")
        return telegram_application

async def start_bot():
    """Khởi động Telegram bot với polling."""
    global telegram_application
    app = None
    try:
        app = await get_telegram_application()
        # Xóa webhook nếu có
        await app.bot.delete_webhook(drop_pending_updates=True)
        logger.info("🗑️ Webhook deleted, starting with polling...")
        # Khởi động application
        await app.start()
        logger.info("✅ Telegram bot started successfully")
        # Bắt đầu polling
        await app.updater.start_polling(
            poll_interval=2.0,  # Tăng để ổn định
            timeout=20,
            drop_pending_updates=True,
            bootstrap_retries=3,
            allowed_updates=["message", "callback_query"]
        )
        # Chờ cho đến khi bị hủy
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            logger.info("🛑 Telegram bot received cancellation signal")
            raise
    except asyncio.CancelledError:
        logger.info("🛑 Telegram bot polling cancelled")
        raise
    except Exception as e:
        logger.error(f"❌ Failed to start Telegram bot: {e}", exc_info=True)
        async with telegram_app_lock:
            telegram_application = None  # Reset để retry
        raise
    finally:
        if app:
            try:
                logger.info("🧹 Cleaning up Telegram bot...")
                async with asyncio.timeout(5.0):
                    if app.updater and app.updater.running:
                        await app.updater.stop()
                        logger.info("✅ Updater stopped")
                    if app.running:
                        await app.stop()
                        logger.info("✅ Application stopped")
                    await app.shutdown()
                    logger.info("✅ Application shutdown complete")
            except asyncio.TimeoutError:
                logger.error("⚠️ Telegram cleanup timed out")
            except Exception as e:
                logger.error(f"❌ Error during Telegram bot cleanup: {e}")
            async with telegram_app_lock:
                telegram_application = None  # Reset sau cleanup
        logger.info("🔚 Telegram bot stopped gracefully")