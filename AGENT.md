# AGENT.md - Crypto Bot Project Configuration

## Commands
- **Run application**: `python main.py` - Starts all bots and FastAPI server
- **Test**: `python -m unittest discover -s . -p "*test*.py"` - Run Python unit tests  
- **Database init**: Called automatically on startup via `database.init_db()`

## Architecture
- **Main entry**: `main.py` - Orchestrates Telegram bot, Discord bot, and FastAPI server
- **Database**: SQLite via `database.py` - Tables: Users, RootWallets, Webhook, Paths, PathSteps
- **Bot interfaces**: `telegram_bot.py`, `discord_bot.py` - User command handlers
- **API layer**: `api.py` - REST endpoints for wallet management
- **Webhooks**: `webhook.py`, `webhook_manager.py` - Helius webhook integration
- **External APIs**: `helius.py` - Solana blockchain data via Helius API

## Code Style & Conventions
- **Imports**: Standard library, third-party, local modules (separated by blank lines)
- **Logging**: Use module-level logger: `logger = logging.getLogger(__name__)`
- **Error handling**: Try-catch with proper logging and rollback for database operations
- **Async**: Preferred for I/O operations, use `async with get_db()` for database
- **Types**: Pydantic models for API requests/responses
- **Naming**: snake_case for functions/variables, PascalCase for classes
- **Comments**: Vietnamese comments for business logic and for technical details
