import os
import asyncio
import discord
from discord.ext import tasks
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
raw_channel_id = os.getenv("TARGET_CHANNEL_ID")
TARGET_VOICE_CHANNEL_ID = int(raw_channel_id) if raw_channel_id and raw_channel_id.isdigit() else None

class StreamWatcherBot(discord.Client):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.active_streams = set()
        self.target_channel_id = TARGET_VOICE_CHANNEL_ID

    async def on_ready(self):
        print(f"[READY] Login sebagai {self.user} (ID: {self.user.id})")
        if not self.stream_ping_loop.is_running():
            self.stream_ping_loop.start()

        if self.target_channel_id:
            channel = self.get_channel(self.target_channel_id)
            if isinstance(channel, discord.VoiceChannel):
                await self.join_and_scan(channel)

    async def watch_stream(self, guild_id: int, channel_id: int, streamer_id: int):
        stream_key = f"guild:{guild_id}:{channel_id}:{streamer_id}"
        if stream_key in self.active_streams or not self.ws:
            return

        await self.ws.send_as_json({
            "op": 20,
            "d": {"stream_key": stream_key}
        })

        await self.ws.send_as_json({
            "op": 22,
            "d": {"stream_key": stream_key, "paused": False}
        })

        self.active_streams.add(stream_key)
        print(f"[STREAM] Mulai menonton livestream {streamer_id}")

    async def stop_watching(self, guild_id: int, channel_id: int, streamer_id: int):
        stream_key = f"guild:{guild_id}:{channel_id}:{streamer_id}"
        if stream_key not in self.active_streams:
            return

        if self.ws:
            await self.ws.send_as_json({
                "op": 19,
                "d": {"stream_key": stream_key}
            })

        self.active_streams.discard(stream_key)
        print(f"[STREAM] Berhenti menonton livestream {streamer_id}")

    async def join_and_scan(self, channel: discord.VoiceChannel):
        if self.voice_clients:
            for vc in self.voice_clients:
                await vc.disconnect(force=True)
            self.active_streams.clear()

        await channel.connect(self_deaf=True, self_mute=True)
        print(f"[VOICE] Terhubung ke {channel.name} ({channel.guild.name})")
        await asyncio.sleep(1)

        for member in channel.members:
            if member.id != self.user.id and member.voice and member.voice.self_stream:
                await self.watch_stream(channel.guild.id, channel.id, member.id)

    @tasks.loop(seconds=20)
    async def stream_ping_loop(self):
        if not self.ws:
            return

        if self.target_channel_id:
            target = self.get_channel(self.target_channel_id)
            current_vc = self.voice_clients[0].channel if self.voice_clients else None
            if isinstance(target, discord.VoiceChannel) and current_vc != target:
                print("[VOICE] Mengembalikan posisi ke voice channel target...")
                await self.join_and_scan(target)
                return

        for stream_key in list(self.active_streams):
            await self.ws.send_as_json({
                "op": 21,
                "d": {"stream_key": stream_key}
            })

    async def on_voice_state_update(self, member, before, after):
        if member.id == self.user.id or not self.voice_clients:
            return

        current_vc = self.voice_clients[0].channel

        if after.channel == current_vc and after.self_stream and not before.self_stream:
            await self.watch_stream(current_vc.guild.id, current_vc.id, member.id)

        elif before.channel == current_vc and before.self_stream and (
            not after.self_stream or after.channel != current_vc
        ):
            await self.stop_watching(current_vc.guild.id, current_vc.id, member.id)

    async def on_message(self, message):
        if message.author != self.user:
            return

        if message.content.startswith("!watch"):
            parts = message.content.split()
            if len(parts) == 2 and parts[1].isdigit():
                channel = self.get_channel(int(parts[1]))
                if isinstance(channel, discord.VoiceChannel):
                    self.target_channel_id = channel.id
                    await self.join_and_scan(channel)

        elif message.content == "!leave":
            self.target_channel_id = None
            self.active_streams.clear()
            for vc in self.voice_clients:
                await vc.disconnect(force=True)
            print("[VOICE] Keluar dari voice channel")


client = StreamWatcherBot()
client.run(TOKEN)