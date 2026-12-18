# Discord Voice Stream Watcher

A Python-based Discord self-bot (`discord.py-self`) designed to automatically join a designated voice channel and watch every active or newly started livestream (Screen Share / Go Live).

> **Disclaimer:** Using self-bots violates Discord's Terms of Service (ToS) and can result in account restrictions or permanent suspension. Use this strictly on an alternate account for testing purposes, and never share your account token with anyone.

## Key Features

* **Multi-Stream Auto-Watch:** Detects and watches multiple livestreams simultaneously within the same voice channel.
* **Initial Scan & Real-Time Detection:** Immediately watches ongoing streams upon joining, and automatically joins whenever another user starts a Go Live session.
* **Keep-Alive Stream Ping:** Sends periodic gateway pings to maintain viewer status and prevent automatic disconnection from Discord servers.
* **Anti-AFK & Auto-Rejoin:** Automatically returns to the target voice channel if disconnected or moved to an AFK channel.
* **Manual Chat Commands:** Supports switching voice channels or disconnecting on demand via text commands.

## Prerequisites

* **Python 3.8 – 3.12** (ensure *Add Python to PATH* is enabled during installation on Windows).
* **Git** (optional, for cloning the repository).

## Installation & Usage

1. **Clone the Repository**
   ```bash
   git clone [https://github.com/memor1ess/autowatch-stream-discord.git](https://github.com/memor1ess/autowatch-stream-discord.git)
   cd autowatch-stream-discord
   ```

2. **Install Dependencies**
   ```bash
   python -m pip install --upgrade pip
   python -m pip install -r requirements.txt
   ```
   *(If `requirements.txt` is not present, run: `python -m pip install -U "discord.py-self[voice]" python-dotenv`)*

3. **Configure Environment Variables (`.env`)**
   Copy `.env.example` to a new file named `.env`:
   ```bash
   cp .env.example .env
   ```
   Open `.env` and fill in your credentials:
   ```env
   DISCORD_TOKEN=your_discord_account_token_here
   TARGET_CHANNEL_ID=your_voice_id_here
   ALLOWED_USER_ID=your_user_id
   ALLOWED_ROLE_ID=your_role_id
   ```
   *Note: Set `TARGET_CHANNEL_ID` to `0` or leave it blank if you only want to control the bot manually via commands.*

4. **Run the Bot**
   ```bash
   python main.py
   ```

## Commands

| Command | Description |
| :--- | :--- |
| `!join` | Joins the voice channel you are currently in (in a server). If you are not in a voice channel or send it via DM, displays a numbered list of accessible voice channels to choose from. |
| `!leave` | Stops watching all active livestreams, disables auto-rejoin, and disconnects the bot from the voice channel. |

### How Commands Work

* **`!join`:**
  * **When run inside a server while you are in a voice channel:** The bot immediately connects to your current voice channel (self-muted and self-deafened), updates it's target channel for auto-rejoin, and starts watching any active or newly started Go Live streams. No reply message is sent.
* **`!leave`:** The bot disconnects from voice. No reply message is sent.

### Command Permissions (DM vs Server)

Access control is configured in your `.env` file:

* **`ALLOWED_USER_ID` (Works in DMs and Servers):** Discord User ID listed here can run `!join` and `!leave` both in **Direct Messages (DMs)** with the bot account and inside **server text channels**. Using DMs is recommended to keep commands private and reduce visibility in servers.
* **`ALLOWED_ROLE_ID` (Works in Servers Only):** Discord Role ID listed here allow any member holding those roles to run `!join` and `!leave` inside **server text channels**. Role-based checks **can't** apply in DMs because Discord DMs do not have server roles.