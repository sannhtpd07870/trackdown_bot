# main.py
import asyncio
import logging
import os
import signal
from fastapi import FastAPI
from discord_bot import start_bot as start_discord_bot
from telegram_bot import start_bot as start_telegram_bot
from webhook import init_webhook_routes
from api import router

# Thiết lập chính sách event loop cho Windows
if os.name == "nt":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(), logging.FileHandler('app.log')]
)
logger = logging.getLogger(__name__)

app = FastAPI()
init_webhook_routes(app)
app.include_router(router)

class UvicornServer:
    def __init__(self, app, host="0.0.0.0", port=8888):
        self.config = None
        self.server = None
        self.app = app
        self.host = host
        self.port = port

    async def start(self):
        import uvicorn
        self.config = uvicorn.Config(self.app, host=self.host, port=self.port, log_level="info", loop="asyncio")
        self.server = uvicorn.Server(self.config)
        logger.info(f"✅ Starting FastAPI at http://{self.host}:{self.port}")
        await self.server.serve()

    async def stop(self):
        if self.server:
            self.server.should_exit = True
            logger.info("🛑 Stopping FastAPI server...")
            deadline = asyncio.get_event_loop().time() + 10.0
            while self.server.started and asyncio.get_event_loop().time() < deadline:
                await asyncio.sleep(0.1)
            if self.server.started:
                logger.warning("⚠️ FastAPI server did not stop in time, forcing shutdown")
                self.server.force_exit = True

async def run_with_retry(task_func, task_name, max_retries=3, delay=5):
    """Chạy task với retry."""
    for attempt in range(max_retries):
        try:
            await task_func()
            return
        except Exception as e:
            logger.error(f"❌ {task_name} failed (attempt {attempt + 1}/{max_retries}): {e}", exc_info=True)
            if attempt < max_retries - 1:
                await asyncio.sleep(delay * (2 ** attempt))
            else:
                logger.error(f"❌ {task_name} failed after {max_retries} attempts")
                raise

async def main():
    server = UvicornServer(app)
    shutdown_event = asyncio.Event()

    def signal_handler():
        logger.info("🛑 Received shutdown signal (Ctrl+C or SIGTERM)")
        shutdown_event.set()

    loop = asyncio.get_running_loop()
    try:
        if os.name != "nt":
            for sig in (signal.SIGINT, signal.SIGTERM):
                loop.add_signal_handler(sig, signal_handler)
        else:
            import win32api
            def win32_handler(dwCtrlType):
                if dwCtrlType in (0, 2):  # CTRL_C_EVENT, CTRL_CLOSE_EVENT
                    signal_handler()
                    return True
                return False
            win32api.SetConsoleCtrlHandler(win32_handler, True)
    except Exception as e:
        logger.warning(f"Failed to set signal handlers: {e}")

    tasks = [
        asyncio.create_task(run_with_retry(start_telegram_bot, "telegram_bot"), name="telegram_bot"),
        asyncio.create_task(run_with_retry(start_discord_bot, "discord_bot"), name="discord_bot"),
         asyncio.create_task(server.start(), name="fastapi")
    ]

    try:
        await shutdown_event.wait()
    except Exception as e:
        logger.exception(f"❌ Exception in main loop: {e}")
    finally:
        logger.info("🔻 Starting graceful shutdown...")
        
        await server.stop()
        
        for task in tasks:
            if not task.done():
                task.cancel()
        
        try:
            async with asyncio.timeout(10.0):
                results = await asyncio.gather(*tasks, return_exceptions=True)
                for task, result in zip(tasks, results):
                    if isinstance(result, Exception):
                        logger.error(f"Task {task.get_name()} failed: {result}")
        except asyncio.TimeoutError:
            logger.warning("⚠️ Shutdown tasks timed out")
        
        remaining_tasks = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
        for task in remaining_tasks:
            task.cancel()
        
        try:
            async with asyncio.timeout(5.0):
                results = await asyncio.gather(*remaining_tasks, return_exceptions=True)
                for task, result in zip(remaining_tasks, results):
                    if isinstance(result, Exception):
                        logger.error(f"Remaining task {task.get_name()} failed during shutdown: {result}")
        except asyncio.TimeoutError:
            logger.warning("⚠️ Remaining tasks timed out during shutdown")
        
        await loop.shutdown_asyncgens()
        try:
            await loop.shutdown_default_executor()
        except Exception as e:
            logger.error(f"Error shutting down executor: {e}")
        logger.info("✅ Shutdown complete.")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("🛑 KeyboardInterrupt received, exiting...")