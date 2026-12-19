import os
import time
import shutil
import logging
import tempfile
import collections
import asyncio
import aiohttp
import discord
from discord.ext import commands, tasks

# A zenebot ideiglenes mappája (ugyanaz, mint a musicplayer.py-ban)
TMP_MUSIC_DIR = os.path.join(tempfile.gettempdir(), 'musicbot')

# 5 MB-os letöltés a sebességméréshez
SPEED_URL = 'https://speed.cloudflare.com/__down?bytes=5000000'


class ErrorBuffer(logging.Handler):
    """Összegyűjti az ERROR szintű naplóbejegyzéseket az utolsó jelentés óta."""

    def __init__(self, maxlen=50):
        super().__init__(level=logging.ERROR)
        self.records = collections.deque(maxlen=maxlen)

    def emit(self, record):
        # A rossz csatornában használt parancs nem igazi hiba, azt kihagyjuk
        if record.exc_info and isinstance(record.exc_info[1], commands.CheckFailure):
            return
        text = record.getMessage().splitlines()[0][:150]
        if record.exc_info and record.exc_info[0]:
            text += f" ({record.exc_info[0].__name__})"
        self.records.append(f"{time.strftime('%H:%M')} [{record.name}] {text}")

    def drain(self):
        items = list(self.records)
        self.records.clear()
        return items


class DebugLog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        channel_id = os.getenv('DEBUG_CHANNEL_ID')
        self.channel_id = int(channel_id) if channel_id else None
        self.errors = ErrorBuffer()
        logging.getLogger().addHandler(self.errors)
        self.started = time.time()

    async def cog_load(self):
        if self.channel_id:
            self.report_task.start()
        else:
            print("DebugLog: DEBUG_CHANNEL_ID nincs beállítva, a jelentés ki van kapcsolva.")

    async def cog_unload(self):
        self.report_task.cancel()
        logging.getLogger().removeHandler(self.errors)

    # ---------- adatgyűjtés ----------

    def disk_info(self):
        usage = shutil.disk_usage(tempfile.gettempdir())
        files = 0
        size = 0
        if os.path.isdir(TMP_MUSIC_DIR):
            for name in os.listdir(TMP_MUSIC_DIR):
                path = os.path.join(TMP_MUSIC_DIR, name)
                if os.path.isfile(path):
                    files += 1
                    size += os.path.getsize(path)
        return {
            'free_mb': usage.free / 1024 / 1024,
            'used_pct': usage.used / usage.total * 100,
            'music_files': files,
            'music_mb': size / 1024 / 1024,
        }

    async def measure_speed(self):
        """Letöltési sebesség Mbit/s-ban, hiba esetén None."""
        try:
            timeout = aiohttp.ClientTimeout(total=30)
            total = 0
            start = time.monotonic()
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(SPEED_URL) as resp:
                    async for chunk in resp.content.iter_chunked(65536):
                        total += len(chunk)
            elapsed = time.monotonic() - start
            return total * 8 / elapsed / 1_000_000
        except Exception:
            return None

    def cpu_temp(self):
        """Raspberry Pi CPU hőmérséklet, máshol None."""
        try:
            with open('/sys/class/thermal/thermal_zone0/temp') as f:
                return int(f.read().strip()) / 1000
        except Exception:
            return None

    # ---------- jelentés ----------

    async def build_embed(self):
        disk = self.disk_info()
        speed = await self.measure_speed()
        temp = self.cpu_temp()
        errors = self.errors.drain()

        embed = discord.Embed(
            title="🩺 Óránkénti állapotjelentés",
            color=discord.Color.red() if errors else discord.Color.green(),
        )

        embed.add_field(
            name="💾 Tmp tárhely",
            value=(
                f"Szabad: **{disk['free_mb']:.0f} MB** ({disk['used_pct']:.0f}% foglalt)\n"
                f"Zenefájlok: **{disk['music_files']}** db, {disk['music_mb']:.1f} MB"
            ),
            inline=False,
        )

        if speed is None:
            net = "❌ A sebességmérés nem sikerült"
        else:
            net = f"Letöltés: **{speed:.1f} Mbit/s**"
        net += f"\nDiscord ping: **{self.bot.latency * 1000:.0f} ms**"
        embed.add_field(name="🌐 Hálózat", value=net, inline=False)

        uptime_h = (time.time() - self.started) / 3600
        system = f"Üzemidő: **{uptime_h:.1f} óra**"
        if temp is not None:
            system += f"\nCPU hőmérséklet: **{temp:.0f} °C**"
        embed.add_field(name="🖥️ Rendszer", value=system, inline=False)

        if errors:
            shown = errors[-5:]
            text = "\n".join(shown)
            if len(errors) > len(shown):
                text = f"*(+{len(errors) - len(shown)} korábbi)*\n" + text
            embed.add_field(name=f"⚠️ Hibák ({len(errors)})", value=f"```{text[:950]}```", inline=False)
        else:
            embed.add_field(name="✅ Hibák", value="Nem volt hiba az elmúlt órában.", inline=False)

        return embed

    async def get_channel(self):
        return self.bot.get_channel(self.channel_id) or await self.bot.fetch_channel(self.channel_id)

    @tasks.loop(hours=1)
    async def report_task(self):
        try:
            channel = await self.get_channel()
            await channel.send(embed=await self.build_embed())
        except Exception as e:
            print(f"DebugLog: a jelentés küldése nem sikerült: {e!r}")

    @report_task.before_loop
    async def before_report_task(self):
        await self.bot.wait_until_ready()

    # Azonnali jelentés kézzel: !debug (csak a bot tulajdonosának)
    @commands.command(name='debug')
    @commands.is_owner()
    async def debug_now(self, ctx):
        await ctx.send(embed=await self.build_embed())

    @commands.command(name='testsound')
    @commands.is_owner()
    async def testsound(self, ctx):
        vc = ctx.voice_client
        if not vc:
            if not ctx.author.voice:
                return await ctx.send("Lépj be egy hangcsatornába.")
            vc = await ctx.author.voice.channel.connect()
            await asyncio.sleep(3)  # hagyunk időt a DAVE-handshake-nek
        src = discord.FFmpegPCMAudio(
            'sine=frequency=440:duration=10',
            before_options='-f lavfi',
            options='-vn',
        )
        vc.play(src, after=lambda e: print("testsound vége, hiba:", e, flush=True))
        await ctx.send("🔊 Teszthang indul (10 mp).")

    @commands.command(name='dave')
    @commands.is_owner()
    async def dave_status(self, ctx):
        vc = ctx.voice_client
        if not vc:
            return await ctx.send("Nem vagyok hangcsatornában.")
        conn = getattr(vc, '_connection', None)
        out = []
        for i in range(10):
            s = getattr(conn, 'dave_session', None)
            out.append(f"{i}s: ready={getattr(s, 'ready', 'n/a')}")
            await asyncio.sleep(1)
        await ctx.send("\n".join(out))
    


async def setup(bot):
    await bot.add_cog(DebugLog(bot))