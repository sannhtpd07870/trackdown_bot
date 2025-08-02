# helius.py
import aiohttp
import os
import logging
import json
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

HELIUS_API_KEY = os.getenv("HELIUS_API_KEY")
if not HELIUS_API_KEY:
    raise ValueError("HELIUS_API_KEY not found in environment variables")

async def get_webhooks():
    """Lấy danh sách webhook từ Helius API."""
    url = f"https://api.helius.xyz/v0/webhooks?api-key={HELIUS_API_KEY}"
    async with aiohttp.ClientSession() as session:
        try:
            logger.debug(f"Fetching webhooks from {url}")
            async with session.get(url) as response:
                if response.status != 200:
                    body = await response.text()
                    logger.error(f"Failed to get webhooks: {response.status}, body: {body}")
                    response.raise_for_status()
                webhooks = await response.json()
                logger.info(f"Retrieved {len(webhooks)} webhooks")
                return webhooks
        except Exception as e:
            logger.error(f"Error getting webhooks: {e}", exc_info=True)
            raise

async def create_helius_webhook(webhook_url, account_addresses):
    """Tạo webhook mới với Helius API."""
    url = f"https://api.helius.xyz/v0/webhooks?api-key={HELIUS_API_KEY}"
    payload = {
        "webhookURL": webhook_url,
        "transactionTypes": ["TRANSFER"],
        "accountAddresses": account_addresses,
        "webhookType": "enhanced"
    }
    async with aiohttp.ClientSession() as session:
        try:
            logger.debug(f"Creating webhook with payload: {json.dumps(payload, indent=2)}")
            async with session.post(url, json=payload) as response:
                if response.status != 200:
                    body = await response.text()
                    logger.error(f"Failed to create webhook: {response.status}, body: {body}")
                    response.raise_for_status()
                result = await response.json()
                webhook_id = result.get("webhookID")
                logger.info(f"Created webhook with ID: {webhook_id}")
                return webhook_id
        except Exception as e:
            logger.error(f"Error creating webhook: {e}", exc_info=True)
            raise

async def update_webhook(webhook_id, webhook_url, account_addresses):
    """Cập nhật webhook hiện có với danh sách địa chỉ ví mới."""
    url = f"https://api.helius.xyz/v0/webhooks/{webhook_id}?api-key={HELIUS_API_KEY}"
    payload = {
        "webhookURL": webhook_url,
        "transactionTypes": ["TRANSFER"],
        "accountAddresses": account_addresses,
        "webhookType": "enhanced"
    }
    async with aiohttp.ClientSession() as session:
        try:
            logger.debug(f"Updating webhook {webhook_id} with payload: {json.dumps(payload, indent=2)}")
            async with session.put(url, json=payload) as response:
                if response.status != 200:
                    body = await response.text()
                    logger.error(f"Failed to update webhook {webhook_id}: {response.status}, body: {body}")
                    response.raise_for_status()
                logger.info(f"Updated webhook {webhook_id} successfully")
        except Exception as e:
            logger.error(f"Error updating webhook {webhook_id}: {e}", exc_info=True)
            raise