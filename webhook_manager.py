# webhook_manager.py
import logging
from helius import create_helius_webhook, get_webhooks, update_webhook
from database import get_webhook_id, save_webhook_id
from config import WEBHOOK_URL

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

async def register_wallet_with_helius(wallet_address):
    """Đăng ký ví với Helius webhook, tránh xóa ví cũ."""
    try:
        # Lấy webhook_id từ database
        webhook_id = await get_webhook_id()
        logger.debug(f"Retrieved webhook_id from database: {webhook_id}")

        # Lấy danh sách webhook hiện có
        webhooks = await get_webhooks()
        existing_webhook = None
        existing_addresses = []

        # Tìm webhook khớp với WEBHOOK_URL
        for webhook in webhooks:
            if webhook.get("webhookURL") == WEBHOOK_URL:
                existing_webhook = webhook
                webhook_id = webhook.get("webhookID")
                existing_addresses = webhook.get("accountAddresses", [])
                logger.info(f"Found existing webhook {webhook_id} with addresses: {existing_addresses}")
                break

        # Kiểm tra xem ví đã tồn tại trong webhook chưa
        if wallet_address in existing_addresses:
            logger.info(f"Wallet {wallet_address} already registered in webhook {webhook_id}")
            return webhook_id

        # Thêm ví mới vào danh sách
        updated_addresses = existing_addresses + [wallet_address]
        logger.debug(f"Updated addresses: {updated_addresses}")

        if existing_webhook:
            # Cập nhật webhook hiện có
            await update_webhook(webhook_id, WEBHOOK_URL, updated_addresses)
            logger.info(f"Added wallet {wallet_address} to existing webhook {webhook_id}")
        else:
            # Tạo webhook mới
            webhook_id = await create_helius_webhook(WEBHOOK_URL, updated_addresses)
            await save_webhook_id(webhook_id)
            logger.info(f"Created new webhook {webhook_id} with wallet {wallet_address}")

        return webhook_id
    except Exception as e:
        logger.error(f"Failed to register wallet {wallet_address}: {e}", exc_info=True)
        raise

async def unregister_wallet_from_helius(wallet_address):
    """Hủy đăng ký ví khỏi Helius webhook."""
    try:
        webhook_id = await get_webhook_id()
        if not webhook_id:
            logger.warning(f"No webhook_id found for unregistering wallet {wallet_address}")
            return

        webhooks = await get_webhooks()
        existing_webhook = None
        existing_addresses = []

        for webhook in webhooks:
            if webhook.get("webhookID") == webhook_id:
                existing_webhook = webhook
                existing_addresses = webhook.get("accountAddresses", [])
                break

        if not existing_webhook:
            logger.warning(f"Webhook {webhook_id} not found for unregistering wallet {wallet_address}")
            return

        if wallet_address not in existing_addresses:
            logger.info(f"Wallet {wallet_address} not found in webhook {webhook_id}")
            return

        updated_addresses = [addr for addr in existing_addresses if addr != wallet_address]
        logger.debug(f"Updated addresses after removal: {updated_addresses}")

        await update_webhook(webhook_id, WEBHOOK_URL, updated_addresses)
        logger.info(f"Removed wallet {wallet_address} from webhook {webhook_id}")
    except Exception as e:
        logger.error(f"Failed to unregister wallet {wallet_address}: {e}", exc_info=True)
        raise