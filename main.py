import os
import json
import time
import asyncio
from typing import Optional
import discord
from discord.ext import tasks
from dotenv import load_dotenv

load_dotenv()


def parse_id_set(raw_value: Optional[str]) -> set:
    if not raw_value:
        return set()
    return {
        int(item.strip())
        for item in raw_value.split(",")
        if item.strip().isdigit()
    }


TOKEN = os.getenv("DISCORD_TOKEN")
raw_channel_id = os.getenv("TARGET_CHANNEL_ID")
TARGET_VOICE_CHANNEL_ID = int(raw_channel_id) if raw_channel_id and raw_channel_id.isdigit() else None

ALLOWED_USER_ID = parse_id_set(os.getenv("ALLOWED_USER_ID"))
ALLOWED_ROLE_ID = parse_id_set(os.getenv("ALLOWED_ROLE_ID"))

COMMAND_PREFIX = "!"

STREAM_REFRESH_INTERVAL = 1800


class StreamWatcherBot(discord.Client):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.active_streams: dict[str, float] = {}
        self.target_channel_id = TARGET_VOICE_CHANNEL_ID
        self.voice_down_count = 0

    def is_authorized(self, message: discord.Message) -> bool:
        if message.author.id == self.user.id:
            return True

        if message.author.id in ALLOWED_USER_ID:
            return True

        if ALLOWED_ROLE_ID and isinstance(message.author, discord.Member):
            if any(role.id in ALLOWED_ROLE_ID for role in message.author.roles):
                return True

        return False

    async def on_ready(self):
        print(f"[READY] Login sebagai {self.user} (ID: {self.user.id})")
        self.active_streams.clear()
        self.voice_down_count = 0

        if not self.stream_ping_loop.is_running():
            self.stream_ping_loop.start()

        if self.target_channel_id:
            channel = self.get_channel(self.target_channel_id)
            if isinstance(channel, discord.VoiceChannel):
                await self.join_and_scan(channel)
            else:
                print(f"[ERROR] Voice channel dengan ID {self.target_channel_id} tidak ditemukan.")
        else:
            print("[INFO] TARGET_CHANNEL_ID kosong, menunggu perintah !join.")

    async def on_resumed(self):
        print("[GATEWAY] Koneksi tersambung ulang (resumed), menyinkronkan ulang stream...")
        self.active_streams.clear()
        if (
            self.voice_clients
            and self.voice_clients[0].is_connected()
            and isinstance(self.voice_clients[0].channel, discord.VoiceChannel)
        ):
            await asyncio.sleep(1)
            await self.resync_streams(self.voice_clients[0].channel)

    async def on_socket_raw_receive(self, msg):
        if not isinstance(msg, str) or "STREAM_DELETE" not in msg:
            return

        try:
            payload = json.loads(msg)
            if payload.get("t") == "STREAM_DELETE":
                stream_key = payload.get("d", {}).get("stream_key")
                if stream_key and stream_key in self.active_streams:
                    self.active_streams.pop(stream_key, None)
                    asyncio.create_task(self.recover_stream(stream_key))
        except Exception:
            pass

    async def recover_stream(self, stream_key: str):
        await asyncio.sleep(2)
        if not self.voice_clients or not self.voice_clients[0].is_connected():
            return

        parts = stream_key.split(":")
        if len(parts) != 4:
            return

        guild_id, channel_id, streamer_id = int(parts[1]), int(parts[2]), int(parts[3])
        current_vc = self.voice_clients[0].channel

        if not current_vc or current_vc.id != channel_id:
            return

        member = current_vc.guild.get_member(streamer_id)
        if member and member.voice and member.voice.channel == current_vc and member.voice.self_stream:
            print(f"[STREAM] Memulihkan sesi menonton livestream {streamer_id}...")
            await self.watch_stream(guild_id, channel_id, streamer_id, force=True)

    async def watch_stream(self, guild_id: int, channel_id: int, streamer_id: int, force: bool = False):
        stream_key = f"guild:{guild_id}:{channel_id}:{streamer_id}"
        if not self.ws:
            return
        if not force and stream_key in self.active_streams:
            return

        await self.ws.send_as_json({
            "op": 20,
            "d": {"stream_key": stream_key}
        })

        await self.ws.send_as_json({
            "op": 22,
            "d": {"stream_key": stream_key, "paused": False}
        })

        self.active_streams[stream_key] = time.time()
        label = "Memperbarui sesi" if force else "Mulai menonton"
        print(f"[STREAM] {label} livestream {streamer_id}")

    async def stop_watching(self, guild_id: int, channel_id: int, streamer_id: int):
        stream_key = f"guild:{guild_id}:{channel_id}:{streamer_id}"
        if stream_key not in self.active_streams:
            return

        if self.ws:
            await self.ws.send_as_json({
                "op": 19,
                "d": {"stream_key": stream_key}
            })

        self.active_streams.pop(stream_key, None)
        print(f"[STREAM] Berhenti menonton livestream {streamer_id}")

    async def resync_streams(self, channel: discord.VoiceChannel):
        now = time.time()
        valid_keys = set()

        for member in channel.members:
            if member.id != self.user.id and member.voice and member.voice.self_stream:
                stream_key = f"guild:{channel.guild.id}:{channel.id}:{member.id}"
                valid_keys.add(stream_key)

                last_watched = self.active_streams.get(stream_key)
                if last_watched is None:
                    await self.watch_stream(channel.guild.id, channel.id, member.id)
                    await asyncio.sleep(0.5)
                elif now - last_watched >= STREAM_REFRESH_INTERVAL:
                    await self.watch_stream(channel.guild.id, channel.id, member.id, force=True)
                    await asyncio.sleep(0.5)

        for stale_key in list(self.active_streams.keys()):
            if stale_key not in valid_keys:
                self.active_streams.pop(stale_key, None)

    async def join_and_scan(self, channel: discord.VoiceChannel):
        if self.voice_clients:
            current_vc = self.voice_clients[0]
            if current_vc.is_connected() and current_vc.channel == channel:
                print(f"[VOICE] Sudah berada di {channel.name}, menyinkronkan ulang stream...")
                await self.resync_streams(channel)
                return

            if self.ws:
                for stream_key in list(self.active_streams.keys()):
                    await self.ws.send_as_json({
                        "op": 19,
                        "d": {"stream_key": stream_key}
                    })

            for vc in list(self.voice_clients):
                await vc.disconnect(force=True)

        self.active_streams.clear()

        await channel.connect(self_deaf=True, self_mute=True)
        print(f"[VOICE] Terhubung ke {channel.name} ({channel.guild.name})")
        await asyncio.sleep(1)

        await self.resync_streams(channel)

    @tasks.loop(seconds=20)
    async def stream_ping_loop(self):
        if not self.ws:
            return

        vc = self.voice_clients[0] if self.voice_clients else None

        if self.target_channel_id:
            target = self.get_channel(self.target_channel_id)
            if isinstance(target, discord.VoiceChannel):
                if not vc or vc.channel != target:
                    self.voice_down_count = 0
                    print("[VOICE] Mengembalikan posisi ke voice channel target...")
                    await self.join_and_scan(target)
                    return

                if not vc.is_connected():
                    self.voice_down_count += 1
                    if self.voice_down_count >= 3:
                        self.voice_down_count = 0
                        print("[VOICE] Koneksi voice tidak pulih, melakukan rejoin...")
                        await self.join_and_scan(target)
                    return

                self.voice_down_count = 0

        if vc and vc.is_connected() and isinstance(vc.channel, discord.VoiceChannel):
            await self.resync_streams(vc.channel)

        for stream_key in list(self.active_streams.keys()):
            await self.ws.send_as_json({
                "op": 21,
                "d": {"stream_key": stream_key}
            })

    async def on_voice_state_update(self, member, before, after):
        if member.id == self.user.id or not self.voice_clients:
            return

        current_vc = self.voice_clients[0].channel
        if not current_vc:
            return

        if after.channel == current_vc and after.self_stream and not before.self_stream:
            await self.watch_stream(current_vc.guild.id, current_vc.id, member.id)

        elif before.channel == current_vc and before.self_stream and (
            not after.self_stream or after.channel != current_vc
        ):
            await self.stop_watching(current_vc.guild.id, current_vc.id, member.id)

    async def on_message(self, message: discord.Message):
        if not message.content or message.author.bot or not message.content.startswith(COMMAND_PREFIX):
            return

        if not self.is_authorized(message):
            return

        parts = message.content.strip().split()
        if not parts:
            return

        cmd = parts[0].lower()

        if cmd == f"{COMMAND_PREFIX}join":
            target_channel = None

            if (
                len(parts) == 1
                and isinstance(message.author, discord.Member)
                and message.author.voice
                and isinstance(message.author.voice.channel, discord.VoiceChannel)
            ):
                target_channel = message.author.voice.channel

            if isinstance(target_channel, discord.VoiceChannel):
                self.target_channel_id = target_channel.id
                self.voice_down_count = 0
                print(f"[CMD] !join oleh {message.author} -> {target_channel.name}")
                await self.join_and_scan(target_channel)
            else:
                print(f"[CMD] !join gagal oleh {message.author}: voice channel tidak ditemukan.")

        elif cmd == f"{COMMAND_PREFIX}leave" and len(parts) == 1:
            self.target_channel_id = None
            self.voice_down_count = 0

            if self.ws:
                for stream_key in list(self.active_streams.keys()):
                    await self.ws.send_as_json({
                        "op": 19,
                        "d": {"stream_key": stream_key}
                    })
            self.active_streams.clear()

            for vc in list(self.voice_clients):
                await vc.disconnect(force=True)
            print(f"[CMD] !leave oleh {message.author}: keluar dari voice channel.")


if not TOKEN:
    raise ValueError("DISCORD_TOKEN tidak ditemukan di file .env")

client = StreamWatcherBot()
client.run(TOKEN)