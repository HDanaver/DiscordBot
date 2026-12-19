import os
import asyncio
import discord
from discord.ext import commands
from dotenv import load_dotenv
import logging

logging.basicConfig(level=logging.INFO)
logging.getLogger('discord.voice_state').setLevel(logging.DEBUG)
logging.getLogger('discord.player').setLevel(logging.DEBUG)
logging.getLogger('discord.gateway').setLevel(logging.DEBUG)
logging.getLogger('discord.voice_client').setLevel(logging.DEBUG)

load_dotenv()
TOKEN = os.getenv('DISCORD_TOKEN')
GUILD_ID = os.getenv('GUILD_ID')

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

if not discord.opus.is_loaded():
    for name in ('libopus.so.0', '/lib/aarch64-linux-gnu/libopus.so.0', '/usr/lib/arm-linux-gnueabihf/libopus.so.0'):
        try:
            discord.opus.load_opus(name)
            break
        except OSError:
            continue
print("Opus betöltve:", discord.opus.is_loaded())


class MyBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix='!', intents=intents)

    async def setup_hook(self):
        # Load every cog, and report failures instead of silently skipping them
        for filename in os.listdir('./cogs'):
            if filename.endswith('.py') and not filename.startswith('__'):
                try:
                    await self.load_extension(f'cogs.{filename[:-3]}')
                    print(f"Loaded cog: {filename}")
                except Exception as e:
                    print(f"Failed to load cog {filename}: {e!r}")

        print(f"Commands registered in tree: {[c.name for c in self.tree.get_commands()]}")

        # Optional auto-sync on startup (set SYNC_COMMANDS=1 in .env)
        if os.getenv('SYNC_COMMANDS', '0') == '1':
            if GUILD_ID:
                guild = discord.Object(id=int(GUILD_ID))
                self.tree.copy_global_to(guild=guild)
                synced = await self.tree.sync(guild=guild)
                print(f"Synced {len(synced)} commands to guild {GUILD_ID}")
            else:
                synced = await self.tree.sync()
                print(f"Synced {len(synced)} commands globally")


bot = MyBot()


@bot.event
async def on_ready():
    print(f'{bot.user.name} has connected to Discord!')


@bot.command(name='sync')
@commands.is_owner()
async def sync_commands(ctx: commands.Context, scope: str = 'guild'):
    """!sync -> this guild (instant) | !sync global -> everywhere (up to ~1h) | !sync clear -> remove guild copies"""
    if scope == 'global':
        synced = await bot.tree.sync()
        await ctx.send(f"Synced {len(synced)} commands globally.", delete_after=5)
    elif scope == 'clear':
        if ctx.guild is None:
            return await ctx.send("Use this in a server.", delete_after=5)
        bot.tree.clear_commands(guild=ctx.guild)
        await bot.tree.sync(guild=ctx.guild)
        await ctx.send("Cleared guild commands.", delete_after=5)
    elif scope == 'clearglobal':
        bot.tree.clear_commands(guild=None)
        await bot.tree.sync()
        await ctx.send("Globális parancsok törölve.", delete_after=5)
    else:
        if ctx.guild is None:
            return await ctx.send("Use this in a server.", delete_after=5)
        bot.tree.copy_global_to(guild=ctx.guild)
        synced = await bot.tree.sync(guild=ctx.guild)
        await ctx.send(f"Synced {len(synced)} commands to this guild.", delete_after=5)


async def main():
    if TOKEN is None:
        raise RuntimeError("DISCORD_TOKEN is not set in the environment variables.")
    async with bot:
        await bot.start(TOKEN)


if __name__ == '__main__':
    asyncio.run(main())