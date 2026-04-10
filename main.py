import asyncio
import os
import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

intents = discord.Intents.default()
intents.message_content = True
intents.members         = True
intents.guilds          = True
intents.voice_states    = True
intents.moderation      = True
intents.invites         = True

bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    print(f"[LOG BOT] Conectado como {bot.user} ({bot.user.id})")
    try:
        synced = await bot.tree.sync()
        print(f"[LOG BOT] {len(synced)} slash commands sincronizados.")
    except Exception as e:
        print(f"[LOG BOT] Erro ao sincronizar: {e}")

async def main():
    async with bot:
        await bot.load_extension("cogs.logger_cog")
        print("[LOG BOT] logger_cog carregado.")
        await bot.start(os.getenv("BOT_TOKEN"))

if __name__ == "__main__":
    asyncio.run(main())
