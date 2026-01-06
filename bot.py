import os
from pyrogram import Client, filters, idle
from pyrogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    CallbackQuery,
    WebAppInfo
)
from pyrogram.enums import ParseMode
from pyrogram.handlers import MessageHandler
from config import API_ID, API_HASH, BOT_TOKEN, ADMIN_ID, WEBAPP_BASE_URL, LOG_CHANNEL_ID
import aiohttp
import json
import re
from urllib.parse import quote, quote_plus, urlparse
import base64
import time
import random
import string
import asyncio
from datetime import datetime, timedelta
from flask import Flask
import threading
from waitress import serve
from pyrogram.errors import FloodWait
import socket
import secrets
import hashlib
import logging
import psutil
import platform
from typing import Optional, Dict, Any
from functools import wraps

# ==============================================================================
# LOGGING & HELPER FUNCTIONS
# ==============================================================================

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('bot.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("ITsGOLU_PROTECT_LiNK_BOT")

class CommandLogger:
    def __init__(self):
        self.log_file = "command_logs.json"
        self.logs: Dict[str, list] = self._load_logs()

    def _load_logs(self) -> Dict[str, list]:
        try:
            if os.path.exists(self.log_file):
                with open(self.log_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except Exception as e:
            logger.error(f"Error loading logs: {e}")
        return {"commands": [], "callbacks": []}

    def _save_logs(self):
        try:
            with open(self.log_file, 'w', encoding='utf-8') as f:
                json.dump(self.logs, f, indent=4, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Error saving logs: {e}")

    def log_command(self, user_id: int, username: Optional[str], command: str, args: Optional[str] = None):
        log_entry = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "user_id": user_id,
            "username": username,
            "command": command,
            "args": args
        }
        self.logs["commands"].append(log_entry)
        self._save_logs()
        logger.info(f"Command used: {command} by user {user_id} ({username})")

    def log_callback(self, user_id: int, username: Optional[str], callback_data: str):
        log_entry = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "user_id": user_id,
            "username": username,
            "callback_data": callback_data
        }
        self.logs["callbacks"].append(log_entry)
        self._save_logs()
        logger.info(f"Callback used: {callback_data} by user {user_id} ({username})")

cmd_logger = CommandLogger()

def log_command(func):
    @wraps(func)
    async def wrapper(client, message, *args, **kwargs):
        try:
            user_id = message.from_user.id if message.from_user else "Unknown"
            username = message.from_user.username if message.from_user else "Unknown"
            command = message.command[0] if message.command else "unknown"
            
            logger.info(f"Command used: {command} by user {user_id} (@{username})")
            
            try:
                with open('command_logs.json', 'r') as f:
                    logs = json.load(f)
            except (FileNotFoundError, json.JSONDecodeError):
                logs = {"commands": []}
            
            logs["commands"].append({
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "command": command,
                "user_id": str(user_id),
                "username": username
            })
            
            with open('command_logs.json', 'w') as f:
                json.dump(logs, f, indent=4)
            
            return await func(client, message, *args, **kwargs)
            
        except Exception as e:
            logger.error(f"Error in command {getattr(message, 'command', ['unknown'])[0]}: {str(e)}")
            return await func(client, message, *args, **kwargs)
    
    return wrapper

def log_callback(func):
    @wraps(func)
    async def wrapper(client, callback_query, *args, **kwargs):
        try:
            user_id = callback_query.from_user.id if callback_query.from_user else "Unknown"
            username = callback_query.from_user.username if callback_query.from_user else "Unknown"
            data = callback_query.data if callback_query.data else "unknown"
            
            logger.info(f"Callback used: {data} by user {user_id} (@{username})")
            
            try:
                with open('callback_logs.json', 'r') as f:
                    logs = json.load(f)
            except (FileNotFoundError, json.JSONDecodeError):
                logs = {"callbacks": []}
            
            logs["callbacks"].append({
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "callback_data": data,
                "user_id": str(user_id),
                "username": username
            })
            
            with open('callback_logs.json', 'w') as f:
                json.dump(logs, f, indent=4)
            
            return await func(client, callback_query, *args, **kwargs)
            
        except Exception as e:
            logger.error(f"Error in callback {getattr(callback_query, 'data', 'unknown')}: {str(e)}")
            return await func(client, callback_query, *args, **kwargs)
    
    return wrapper

def setup_command_handlers(app: Client):
    logger.info("Command logging system initialized")

# ==============================================================================
# IP CHECKER CLASS
# ==============================================================================

class IPChecker:
    def __init__(self):
        self.banned_users_file = 'userBAN.json'
        self.verified_users_file = 'userIP.json'
        self.banned_users: set[int] = self._load_banned_users()
        self.verified_users: set[int] = self._load_verified_users()
        self.user_cache: Dict[int, Dict] = {}
        
    def _load_banned_users(self) -> set[int]:
        try:
            with open(self.banned_users_file, 'r') as f:
                data = json.load(f)
                return set(data.get('userban', []))
        except (FileNotFoundError, json.JSONDecodeError):
            return set()
    
    def _load_verified_users(self) -> set[int]:
        try:
            with open(self.verified_users_file, 'r') as f:
                data = json.load(f)
                return set(data.get('verified_users', []))
        except (FileNotFoundError, json.JSONDecodeError):
            return set()
    
    def _save_banned_users(self):
        with open(self.banned_users_file, 'w') as f:
            json.dump({'userban': list(self.banned_users)}, f, indent=4)
    
    def _save_verified_users(self):
        with open(self.verified_users_file, 'w') as f:
            json.dump({'verified_users': list(self.verified_users)}, f, indent=4)
    
    async def get_ip_info(self, ip: str) -> Dict:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f'http://ip-api.com/json/{ip}') as response:
                    data = await response.json()
                    if data.get('status') == 'success':
                        return {
                            'country': data.get('country', 'Unknown'),
                            'region': data.get('regionName', 'Unknown'),
                            'city': data.get('city', 'Unknown'),
                            'isp': data.get('isp', 'Unknown'),
                            'timezone': data.get('timezone', 'Unknown'),
                            'ip': ip
                        }
        except Exception as e:
            logger.error(f"Error getting IP info for {ip}: {str(e)}")
        return {
            'country': 'Unknown', 'region': 'Unknown', 'city': 'Unknown',
            'isp': 'Unknown', 'timezone': 'Unknown', 'ip': ip
        }
    
    async def check_ip(self, ip: str) -> tuple[bool, str]:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f'http://ip-api.com/json/{ip}') as response:
                    data = await response.json()
                    if data.get('status') == 'success':
                        country = data.get('country', 'Unknown')
                        is_indian = country.lower() == 'india'
                        return is_indian, country
        except Exception as e:
            logger.error(f"Error checking IP {ip}: {str(e)}")
        return False, 'Unknown'
    
    def is_user_banned(self, user_id: int) -> bool:
        return user_id in self.banned_users
    
    def is_verified(self, user_id: int) -> bool:
        return user_id in self.verified_users
    
    def add_verified_user(self, user_id: int):
        self.verified_users.add(user_id)
        self._save_verified_users()
    
    async def verify_user(self, user_id: int, ip: str) -> tuple[bool, Optional[str]]:
        if self.is_user_banned(user_id):
            return False, "🚫 You are banned from using this bot."
        
        if user_id in self.user_cache:
            if self.user_cache[user_id].get('is_indian', False):
                return True, None
            return False, "🚫 This bot is only available for users from India."
        
        is_indian, country = await self.check_ip(ip)
        
        self.user_cache[user_id] = {
            'ip': ip, 'country': country, 'is_indian': is_indian,
            'checked_at': datetime.now().isoformat()
        }
        
        if not is_indian:
            self.banned_users.add(user_id)
            self._save_banned_users()
            logger.warning(f"Banned user {user_id} from {country} (IP: {ip})")
            return False, f"🚫 This bot is only available for users from India.\nYour country: {country}"
        
        return True, None

# ==============================================================================
# MAIN BOT LOGIC (JSON ONLY)
# ==============================================================================

flask_app = Flask(__name__)

@flask_app.route('/')
def home():
    return "Hello from 𝐈𝐓'𝐬𝐆𝐎𝐋𝐔"

@flask_app.route('/health')
def health():
    try:
        cpu_percent = psutil.cpu_percent(interval=1)
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage('/')
        uptime = datetime.now() - START_TIME
        days, remainder = divmod(uptime.seconds, 3600)
        hours, minutes = divmod(remainder, 60)
        uptime_str = f"{uptime.days}d {hours}h {minutes}m"
        
        health_data = {
            "status": "operational", "owner": "𝐈𝐓'𝐬𝐆𝐎𝐋𝐔",
            "bot_info": {
                "username": BOT_USERNAME, "uptime": uptime_str,
                "start_time": START_TIME.strftime("%Y-%m-%d %H:%M:%S"),
                "total_users": len(USERS), "banned_users": len(ip_checker.banned_users),
            },
            "system_info": {
                "platform": platform.system(), "cpu": {"usage_percent": round(cpu_percent, 2)},
                "memory": {"total": f"{memory.total / (1024**3):.2f} GB", "percent": memory.percent},
                "disk": {"total": f"{disk.total / (1024**3):.2f} GB", "percent": disk.percent},
            },
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        return flask_app.response_class(response=json.dumps(health_data, indent=2), status=200, mimetype='application/json')
    except Exception as e:
        return flask_app.response_class(response=json.dumps({"status": "error", "error": str(e)}, indent=2), status=500, mimetype='application/json')

def run_flask():
    try:
        port = int(os.environ.get("PORT", 8080))
        logger.info(f"Starting Flask server on port {port}")
        serve(flask_app, host='0.0.0.0', port=port, threads=4)
    except Exception as e:
        logger.error(f"Flask server error: {e}", exc_info=True)

app = Client("LinkProtectorXv2", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

BOT_USERNAME = ""
START_TIME = datetime.now()
PING_COUNT = 0
user_states = {}
USERS_FILE = 'users.json'
TOKENS_FILE = 'verification_tokens.json'

channels = {
    "official": {
        "name": "𝐈𝐓'𝐬𝐆𝐎𝐋𝐔 Official",
        "link": "https://t.me/ITSGOLU_OFFICIAL",
        "description": "🚀 Welcome to the official channel!\n"
                      "• Latest updates and news\n"
                      "• Exclusive content\n"
                      "• Community discussions",
        "short_url": None
    }
}

def load_users() -> set[int]:
    try: return set(json.load(open(USERS_FILE, 'r')).get('users', []))
    except: return set()

def save_users(users: set[int]):
    with open(USERS_FILE, 'w') as f: json.dump({'users': list(users)}, f)

USERS = load_users()
ip_checker = IPChecker()

def generate_verification_token(user_id: int) -> Optional[str]:
    try:
        tokens = json.load(open(TOKENS_FILE, 'r')) if os.path.exists(TOKENS_FILE) else {}
        random_bytes = secrets.token_bytes(16)
        token_data = f"{user_id}:{int(time.time())}:{random_bytes.hex()}"
        token = hashlib.sha256(token_data.encode()).hexdigest()[:32]
        tokens[token] = {"user_id": user_id, "expires": int(time.time()) + 600}
        with open(TOKENS_FILE, 'w') as f: json.dump(tokens, f)
        return token
    except Exception as e:
        logger.error(f"Token generation error: {e}")
        return None

def verify_token(token: str, user_id: int) -> bool:
    try:
        tokens = json.load(open(TOKENS_FILE, 'r'))
        if token not in tokens or tokens[token]["user_id"] != user_id or int(time.time()) > tokens[token]["expires"]:
            return False
        del tokens[token]
        with open(TOKENS_FILE, 'w') as f: json.dump(tokens, f)
        return True
    except: return False

def generate_token() -> Optional[str]:
    try:
        timestamp = int(time.time())
        expiry = timestamp + (365 * 24 * 60 * 60)
        random_str = ''.join(random.choices(string.ascii_letters + string.digits, k=8))
        token_data = f"{timestamp}-{expiry}-{random_str}"
        return f"v2-{base64.urlsafe_b64encode(token_data.encode()).decode()}"
    except Exception as e:
        logger.error(f"Token generation error: {e}")
        return None

def save_link(token: str, link: str):
    try: data = json.load(open('links.json', 'r'))
    except: data = {"links": {}}
    
    data["links"][token] = {"link": link, "created_at": int(time.time()), "expires_at": int(time.time()) + (365 * 24 * 60 * 60)}
    with open('links.json', 'w') as f: json.dump(data, f, indent=4)

def get_link_data(token: str) -> Optional[Dict]:
    try:
        data = json.load(open('links.json', 'r'))["links"]
        if token not in data or int(time.time()) > data[token].get("expires_at", 0): return None
        return data[token]
    except: return None

async def get_user_ip(message: Message) -> str:
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get('https://api.ipify.org?format=json') as response:
                return (await response.json()).get('ip', '0.0.0.0')
    except: return "0.0.0.0"

async def send_welcome_message(client, message):
    try:
        welcome_text = (
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"🎊 Welcome **{message.from_user.first_name}**!\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n\n"
            f"🤖 I am a **Channel Link Protection Bot**\n"
            f"__ɪ ᴄᴀɴ ʜᴇʟᴘ ʏᴏᴜ ᴘʀᴏᴛᴇᴄᴛ ʏᴏᴜʀ ᴄʜᴀɴɴᴇʟ ʟɪɴᴋꜱ.__\n\n"
            f"**🛠 Commands:**\n"
            f"• /start - Start the bot\n"
            f"• /protect - Generate protected link\n\n"
            f"**🌟 Features:**\n"
            f"• 🔒 Advanced Link Protection\n"
            f"• 🚀 Instant Link Generation"
        )
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("👨‍💻 DEVELOPER", url="https://t.me/ITSGOLU_OFFICIAL"),
            InlineKeyboardButton("🔔 UPDATES", url="https://t.me/ITSGOLU_OFFICIAL")
        ]])
        await message.reply(welcome_text, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN, disable_web_page_preview=True)
    except Exception as e: logger.error(f"Welcome message error: {e}")

# ==============================================================================
# HANDLERS
# ==============================================================================

@app.on_message(filters.command("start"))
async def start_command(client, message: Message):
    try:
        bot_info = await client.get_me()
        bot_username = bot_info.username

        user_id = message.from_user.id
        
        # Add user to local JSON file
        if user_id not in USERS:
            USERS.add(user_id)
            save_users(USERS)
        
        if ip_checker.is_user_banned(user_id):
            return await message.reply("🚫 You are banned.", parse_mode=ParseMode.MARKDOWN)

        if len(message.command) > 1:
            token = message.command[1]
            if token.startswith('v2-'):
                if not ip_checker.is_verified(user_id):
                    if not hasattr(app, 'pending_links'): app.pending_links = {}
                    app.pending_links[user_id] = token
                    verification_token = generate_verification_token(user_id)
                    if not verification_token: return await message.reply("⚠️ Error. Try again.")
                    
                    verify_url = f"{WEBAPP_BASE_URL}/verify.html?user_id={user_id}&token={verification_token}&bot={bot_username}"
                    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🔐 VERIFY MY LOCATION", web_app=WebAppInfo(url=verify_url))]])
                    return await message.reply("🔒 **Verification Required**\n\nPlease verify to access the link.", reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN)
                
                link_data = get_link_data(token)
                if link_data and link_data.get('link'):
                    link = link_data['link']
                    webapp_url = f"{WEBAPP_BASE_URL}/redirect.html?url={quote(link)}" if 't.me/' in link.lower() else link
                    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🔓 UNLOCK & ACCESS NOW", web_app=WebAppInfo(url=webapp_url))]])
                    return await message.reply("🔐 **This is a Protected Link**\n\nClick the button below to proceed.", reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN)
                else:
                    return await message.reply("❌ This link has expired or is invalid.", parse_mode=ParseMode.MARKDOWN)

            if verify_token(token, user_id):
                ip_checker.add_verified_user(user_id)
                await message.reply("✅ **Verified Successfully**\n__Owner: 𝐈𝐓'𝐬𝐆𝐎𝐋𝐔__", parse_mode=ParseMode.MARKDOWN)
                return await send_welcome_message(client, message)
            else:
                return await message.reply("❌ Invalid or expired verification.", parse_mode=ParseMode.MARKDOWN)

        if ip_checker.is_verified(user_id): return await send_welcome_message(client, message)
        
        verification_token = generate_verification_token(user_id)
        if not verification_token: return await message.reply("⚠️ Error. Try again.")
        verify_url = f"{WEBAPP_BASE_URL}/verify.html?user_id={user_id}&token={verification_token}&bot={bot_username}"
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🔐 VERIFY MY LOCATION", web_app=WebAppInfo(url=verify_url))]])
        await message.reply("🔒 **Human Verification Required**\n\nClick the button to verify.", reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        logger.error(f"Start command error: {e}")
        await message.reply("⚠️ Something went wrong. Please try again.", parse_mode=ParseMode.MARKDOWN)

@app.on_message(filters.command("protect"))
@log_command
async def protect_command(client, message: Message):
    try:
        bot_info = await client.get_me()
        bot_username = bot_info.username

        user_id = message.from_user.id
        if ip_checker.is_user_banned(user_id): return await message.reply("🚫 You are banned.", parse_mode=ParseMode.MARKDOWN)
        if not ip_checker.is_verified(user_id): return await message.reply("❌ Please verify first. Use /start.", parse_mode=ParseMode.MARKDOWN)
        
        if len(message.command) > 1:
            url = message.command[1]
            if not url.startswith(('http://', 'https://')): url = 'https://' + url
            if len(url) < 4: raise ValueError("Invalid URL")
            
            token = generate_token()
            if not token: return await message.reply("⚠️ Error generating link. Try again.")
            
            save_link(token, url)
            share_link = f"https://telegram.dog/{bot_username}?start={token}"
            
            # Log to the channel with clickable user tag and ID
            try:
                if message.from_user.username:
                    user_tag = f"[{message.from_user.first_name}](https://t.me/{message.from_user.username})"
                else:
                    user_tag = f"[{message.from_user.first_name}](tg://user?id={user_id})"
                
                log_message = (
                    f"🔗 **New Protected Link Generated**\n\n"
                    f"👤 **By:** {user_tag}\n"
                    f"🆔 **User ID:** `{user_id}`\n\n"
                    f"🔗 **Protected URL:** `{share_link}`\n"
                    f"🔓 **Original URL:** {url}"
                )
                await client.send_message(LOG_CHANNEL_ID, log_message, parse_mode=ParseMode.MARKDOWN)
            except Exception as e:
                logger.error(f"Failed to log to channel: {e}")

            keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("📤 COPY & SHARE PROTECTED LINK", url=f"https://t.me/share/url?url={quote(share_link)}")]])
            await message.reply("✅ **Premium Link Generated!**\n\n" f"🔗 Your Protected Link:\n`{share_link}`\n\n" "• Valid for 1 year\n" "• Original link is hidden for privacy.\n" "📤 Use the button to share.", reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN)
        else:
            await message.reply("❌ **Provide a URL to protect**\n\n" "Example: `/protect https://t.me/ITSGOLU_OFFICIAL`", parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        logger.error(f"Error in gdv command: {str(e)}")
        await message.reply("❌ **Invalid URL Format**\n\n" "Example: `/protect https://t.me/ITSGOLU_OFFICIAL`", parseMode=ParseMode.MARKDOWN)

@app.on_callback_query(filters.regex("^verify_success_(.+)$"))
async def verify_success(client, callback_query: CallbackQuery):
    try:
        user_id = int(callback_query.data.split('_')[2])
        ip_checker.add_verified_user(user_id)
        await callback_query.message.edit_text("✅ **Verified Successfully**\n__Owner: 𝐈𝐓'𝐬𝐆𝐎𝐋𝐔__", parse_mode=ParseMode.MARKDOWN)
        
        if hasattr(app, 'pending_links') and user_id in app.pending_links:
            token = app.pending_links[user_id]; del app.pending_links[user_id]
            link_data = get_link_data(token)
            if link_data and link_data.get('link'):
                link = link_data['link']
                webapp_url = f"{WEBAPP_BASE_URL}/redirect.html?url={quote(link)}" if 't.me/' in link.lower() else link
                keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🔓 UNLOCK & ACCESS NOW", web_app=WebAppInfo(url=webapp_url))]])
                await callback_query.message.reply("🔐 **This is a Protected Link**\n\nClick the button below to proceed.", reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN)
        else:
            await send_welcome_message(client, callback_query.message)
    except Exception as e: logger.error(f"Verification success error: {str(e)}"); await callback_query.message.edit_text("⚠️ Verification failed. Try again.")

@app.on_callback_query(filters.regex("^verify_fail_(.+)$"))
async def verify_fail(client, callback_query: CallbackQuery):
    try:
        user_id = int(callback_query.data.split('_')[2])
        ip_checker.banned_users.add(user_id); ip_checker._save_banned_users()
        await callback_query.message.edit_text("❌ Verification Failed!\n\nThis bot is only for Indian users.\nContact @ITsGOLU_OFFICIAL if this is a mistake.")
    except Exception as e: logger.error(f"Verification fail error: {str(e)}"); await callback_query.message.edit_text("⚠️ Verification failed. Contact support.")

@app.on_message(filters.command(["broadcast", "broadcat"]) & filters.user(ADMIN_ID))
async def broadcast_command(client, message: Message):
    try:
        if not message.reply_to_message: return await message.reply("❌ Reply to a message to broadcast.")
        msg = message.reply_to_message; status = await message.reply("🚀 **Starting broadcast...**")
        success, failed = 0, 0
        for user_id in USERS:
            try: await msg.copy(user_id); success += 1
            except FloodWait as e: await asyncio.sleep(e.value)
            except: failed += 1
            await asyncio.sleep(0.05)
        await status.edit_text(f"✅ **Broadcast Completed!**\n\n📊 **Statistics:**\n• Total: {len(USERS)}\n• Success: {success}\n• Failed: {failed}")
    except Exception as e: logger.error(f"Broadcast error: {e}"); await message.reply("⚠️ Something went wrong.")

# ==============================================================================
# MAIN STARTUP BLOCK
# ==============================================================================

if __name__ == "__main__":
    logger.info("Starting Flask server thread...")
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()
    
    logger.info("Starting Pyrogram client...")
    app.run()
