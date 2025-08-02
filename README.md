# Trackdown Bot

## Overview
Trackdown Bot is a multi-platform bot designed to manage and monitor Solana wallets. It integrates with Telegram, Discord, and Helius Webhooks to provide real-time transaction tracking and wallet management.

## Features
- **Telegram Bot**: Add, remove, and configure Solana wallets. View wallet parameters and transaction details.
- **Discord Bot**: Manage wallets and receive transaction notifications.
- **Helius Webhook Integration**: Real-time transaction monitoring for Solana wallets.
- **Database Management**: SQLite database for storing user and wallet information.

## Project Structure
```
trackdownbot/
├── api.py                # API endpoints for wallet management
├── config.py             # Configuration constants
├── config.yml            # Cloudflared configuration
├── database.py           # SQLite database operations
├── discord_bot.py        # Discord bot implementation
├── helius.py             # Helius webhook integration
├── main.py               # Entry point for the application
├── telegram_bot.py       # Telegram bot implementation
├── telegram_utils.py     # Utility functions for Telegram
├── webhook.py            # Webhook handler for Helius
├── webhook_manager.py    # Webhook management logic
├── transactions.db       # SQLite database file
├── .env                  # Environment variables
├── .gitignore            # Git ignore rules
└── README.md             # Project documentation
```

## Prerequisites
- Python 3.9+
- SQLite
- Telegram Bot Token
- Discord Bot Token
- Helius API Key

## Installation
1. Clone the repository:
   ```bash
   git clone https://github.com/sannhtpd07870/trackdown_bot.git
   cd trackdown_bot
   ```
2. Create a virtual environment and activate it:
   ```bash
   python -m venv env
   source env/bin/activate   # On Windows: env\Scripts\activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Set up environment variables in a `.env` file:
   ```env
   TELEGRAM_BOT_TOKEN=<your-telegram-bot-token>
   DISCORD_BOT_TOKEN=<your-discord-bot-token>
   HELIUS_API_KEY=<your-helius-api-key>
   ```

## Usage
1. Start the application:
   ```bash
   python main.py
   ```
2. Interact with the bot on Telegram or Discord.

## Configuration
- Update `config.py` for default soak time and amount tolerance.
- Modify `config.yml` for Cloudflared tunnel settings.

## License
This project is licensed under the MIT License. See the LICENSE file for details.

## Contributing
Contributions are welcome! Please open an issue or submit a pull request for any improvements or bug fixes.

## Contact
For any inquiries, please contact the repository owner at [GitHub Profile](https://github.com/sannhtpd07870).
