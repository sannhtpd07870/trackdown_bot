# database.py
import aiosqlite
import os
from datetime import datetime
import logging
from contextlib import asynccontextmanager

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logging.getLogger("aiosqlite").setLevel(logging.DEBUG)  # Debug cho aiosqlite
logger = logging.getLogger(__name__)

async def init_db():
    """Khởi tạo cơ sở dữ liệu SQLite và thực hiện migration."""
    db_path = os.path.join(os.path.dirname(__file__), "transactions.db")
    logger.info(f"Initializing database at {db_path}")
    async with aiosqlite.connect(db_path) as conn:
        async with conn.cursor() as c:
            # Tạo bảng Users với cột chat_id
            await c.execute("""
                CREATE TABLE IF NOT EXISTS Users (
                    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_id TEXT,
                    chat_id TEXT,
                    discord_id TEXT,
                    created_at TEXT
                )
            """)
            
            # Kiểm tra và thêm cột chat_id nếu chưa có
            await c.execute("PRAGMA table_info(Users)")
            columns = [col[1] for col in await c.fetchall()]
            if "chat_id" not in columns:
                logger.info("Adding chat_id column to Users table")
                await c.execute("ALTER TABLE Users ADD COLUMN chat_id TEXT")
            
            # Thêm index
            await c.execute("CREATE INDEX IF NOT EXISTS idx_users_telegram_id ON Users(telegram_id)")
            await c.execute("CREATE INDEX IF NOT EXISTS idx_users_chat_id ON Users(chat_id)")
            
            # Tạo bảng RootWallets
            await c.execute("""
                CREATE TABLE IF NOT EXISTS RootWallets (
                    wallet_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    wallet_address TEXT UNIQUE,
                    soak_time_seconds INTEGER,
                    amount_tolerance REAL,
                    active BOOLEAN,
                    FOREIGN KEY (user_id) REFERENCES Users(user_id)
                )
            """)
            await c.execute("CREATE INDEX IF NOT EXISTS idx_wallets_user_id ON RootWallets(user_id)")
            await c.execute("CREATE INDEX IF NOT EXISTS idx_wallets_address ON RootWallets(wallet_address)")
            
            # Tạo bảng Webhook
            await c.execute("""
                CREATE TABLE IF NOT EXISTS Webhook (
                    webhook_id TEXT PRIMARY KEY,
                    created_at TEXT
                )
            """)
            
            # Tạo bảng Paths
            await c.execute("""
                CREATE TABLE IF NOT EXISTS Paths (
                    path_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    wallet_id INTEGER,
                    signature TEXT,
                    created_at TEXT,
                    FOREIGN KEY (wallet_id) REFERENCES RootWallets(wallet_id)
                )
            """)
            
            # Tạo bảng PathSteps
            await c.execute("""
                CREATE TABLE IF NOT EXISTS PathSteps (
                    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path_id INTEGER,
                    from_address TEXT,
                    to_address TEXT,
                    amount REAL,
                    token TEXT,
                    timestamp TEXT,
                    FOREIGN KEY (path_id) REFERENCES Paths(path_id)
                )
            """)
            
            await conn.commit()
        logger.info("Database initialization complete")

@asynccontextmanager
async def get_db():
    """Tạo và quản lý kết nối database với context manager."""
    db_path = os.path.join(os.path.dirname(__file__), "transactions.db")
    logger.debug(f"Creating new database connection to {db_path}")
    db = await aiosqlite.connect(db_path)
    db.row_factory = aiosqlite.Row
    try:
        yield db
    finally:
        logger.debug(f"Closing database connection to {db_path}")
        await db.close()

async def get_or_create_user(telegram_id=None, chat_id=None, discord_id=None):
    """Lấy hoặc tạo user_id dựa trên telegram_id, chat_id hoặc discord_id."""
    logger.debug(f"get_or_create_user: telegram_id={telegram_id}, chat_id={chat_id}, discord_id={discord_id}")
    async with get_db() as conn:
        async with conn.cursor() as c:
            try:
                if telegram_id:
                    await c.execute("SELECT user_id FROM Users WHERE telegram_id = ?", (telegram_id,))
                    user = await c.fetchone()
                    if user:
                        if chat_id:
                            logger.debug(f"Updating chat_id={chat_id} for user_id={user['user_id']}")
                            await c.execute("UPDATE Users SET chat_id = ? WHERE user_id = ?", (chat_id, user["user_id"]))
                            await conn.commit()
                        return user["user_id"]
                if discord_id:
                    await c.execute("SELECT user_id FROM Users WHERE discord_id = ?", (discord_id,))
                    user = await c.fetchone()
                    if user:
                        return user["user_id"]
                logger.debug("Creating new user")
                await c.execute("INSERT INTO Users (telegram_id, chat_id, discord_id, created_at) VALUES (?, ?, ?, ?)",
                                (telegram_id, chat_id, discord_id, datetime.utcnow().isoformat()))
                await conn.commit()
                await c.execute("SELECT last_insert_rowid()")
                user_id = (await c.fetchone())[0]
                logger.info(f"Created new user with user_id={user_id}")
                return user_id
            except Exception as e:
                logger.error(f"Error in get_or_create_user: {e}", exc_info=True)
                await conn.rollback()
                raise

async def add_wallet(user_id, wallet_address, soak_time_seconds, amount_tolerance):
    """Thêm ví vào cơ sở dữ liệu."""
    logger.debug(f"Adding wallet: user_id={user_id}, address={wallet_address}")
    async with get_db() as conn:
        async with conn.cursor() as c:
            try:
                await c.execute("""
                    INSERT OR REPLACE INTO RootWallets (user_id, wallet_address, soak_time_seconds, amount_tolerance, active)
                    VALUES (?, ?, ?, ?, ?)
                """, (user_id, wallet_address, soak_time_seconds, amount_tolerance, True))
                await conn.commit()
                logger.info(f"Added wallet {wallet_address} for user_id={user_id}")
            except Exception as e:
                logger.error(f"Error in add_wallet: {e}", exc_info=True)
                await conn.rollback()
                raise

async def remove_wallet(user_id, wallet_address):
    """Xóa ví khỏi cơ sở dữ liệu."""
    logger.debug(f"Removing wallet: user_id={user_id}, address={wallet_address}")
    async with get_db() as conn:
        async with conn.cursor() as c:
            try:
                await c.execute("DELETE FROM RootWallets WHERE user_id = ? AND wallet_address = ?", (user_id, wallet_address))
                await conn.commit()
                logger.info(f"Removed wallet {wallet_address} for user_id={user_id}")
                return c.rowcount
            except Exception as e:
                logger.error(f"Error in remove_wallet: {e}", exc_info=True)
                await conn.rollback()
                raise

async def list_wallets(user_id):
    """Liệt kê ví của người dùng."""
    logger.debug(f"Listing wallets for user_id={user_id}")
    async with get_db() as conn:
        async with conn.cursor() as c:
            try:
                await c.execute("SELECT wallet_address, soak_time_seconds, amount_tolerance, active FROM RootWallets WHERE user_id = ?", (user_id,))
                wallets = await c.fetchall()
                logger.info(f"Found {len(wallets)} wallets for user_id={user_id}")
                return wallets
            except Exception as e:
                logger.error(f"Error in list_wallets: {e}", exc_info=True)
                raise

async def update_wallet_params(user_id, wallet_address, soak_time_seconds, amount_tolerance):
    """Cập nhật tham số ví."""
    logger.debug(f"Updating wallet params: user_id={user_id}, address={wallet_address}")
    async with get_db() as conn:
        async with conn.cursor() as c:
            try:
                await c.execute("""
                    UPDATE RootWallets
                    SET soak_time_seconds = ?, amount_tolerance = ?
                    WHERE user_id = ? AND wallet_address = ?
                """, (soak_time_seconds, amount_tolerance, user_id, wallet_address))
                await conn.commit()
                logger.info(f"Updated params for wallet {wallet_address}, user_id={user_id}")
                return c.rowcount
            except Exception as e:
                logger.error(f"Error in update_wallet_params: {e}", exc_info=True)
                await conn.rollback()
                raise

async def get_wallet_params(user_id, wallet_address):
    """Lấy tham số ví."""
    logger.debug(f"Getting wallet params: user_id={user_id}, address={wallet_address}")
    async with get_db() as conn:
        async with conn.cursor() as c:
            try:
                await c.execute("SELECT soak_time_seconds, amount_tolerance FROM RootWallets WHERE user_id = ? AND wallet_address = ?",
                                (user_id, wallet_address))
                params = await c.fetchone()
                logger.info(f"Retrieved params for wallet {wallet_address}, user_id={user_id}")
                return params
            except Exception as e:
                logger.error(f"Error in get_wallet_params: {e}", exc_info=True)
                raise

async def save_webhook_id(webhook_id):
    """Lưu webhook_id vào cơ sở dữ liệu."""
    logger.debug(f"Saving webhook_id={webhook_id}")
    async with get_db() as conn:
        async with conn.cursor() as c:
            try:
                await c.execute("INSERT OR REPLACE INTO Webhook (webhook_id, created_at) VALUES (?, ?)",
                                (webhook_id, datetime.utcnow().isoformat()))
                await conn.commit()
                logger.info(f"Saved webhook_id={webhook_id}")
            except Exception as e:
                logger.error(f"Error in save_webhook_id: {e}", exc_info=True)
                await conn.rollback()
                raise

async def get_webhook_id():
    """Lấy webhook_id từ cơ sở dữ liệu."""
    logger.debug("Getting webhook_id")
    async with get_db() as conn:
        async with conn.cursor() as c:
            try:
                await c.execute("SELECT webhook_id FROM Webhook LIMIT 1")
                result = await c.fetchone()
                webhook_id = result[0] if result else None
                logger.info(f"Retrieved webhook_id={webhook_id}")
                return webhook_id
            except Exception as e:
                logger.error(f"Error in get_webhook_id: {e}", exc_info=True)
                raise
