import asyncio
import discord
from discord.ext import commands

class Main(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # 前綴指令
    @commands.command(name='hello')
    async def Hello(self, ctx: commands.Context):
        await ctx.send(f"你好 <@{ctx.message.author.id}>,我是這個伺服器的機器人")
    
    @commands.command()
    async def join(self, ctx: commands.Context):
        # 使用者沒有進語音頻道
        if ctx.author.voice is None or ctx.author.voice.channel is None:
            await ctx.send("You are not connected to any voice channel")
            return

        target_channel = ctx.author.voice.channel
        voice_client = ctx.guild.voice_client

        # Bot 尚未連線任何語音頻道
        if voice_client is None:
            try:
                await target_channel.connect(timeout=20.0, reconnect=True)
                await ctx.send(f"Connected to {target_channel.name}")
            except discord.ClientException as e:
                await ctx.send(f"Failed to connect: {e}")
            except asyncio.TimeoutError:
                await ctx.send("Voice connection timed out. Please try again.")
            return

        # Bot 已經在同一個語音頻道
        if voice_client.channel == target_channel:
            await ctx.send("Already connected to this voice channel")
            return

        # Bot 已經在其他語音頻道，移動過去
        try:
            await voice_client.move_to(target_channel)
            await ctx.send(f"Moved to {target_channel.name}")
        except Exception as e:
            await ctx.send(f"Failed to move voice channel: {e}")

    @commands.command()   
    async def leave(self,ctx):
        #離開call他那個伺服器的所在頻道
        voice = discord.utils.get(self.bot.voice_clients, guild=ctx.guild)
        if voice == None:
            await ctx.send("The Bot is not connected to a voice channel")
        else:
            await voice.disconnect()

    @commands.command()
    async def ping(self, ctx: commands.Context):
        await ctx.send(self.bot.latency)

    @commands.command()
    async def purge(self, ctx: commands.Context, num=1):
        deleted = await ctx.channel.purge(limit=num+1)
        await ctx.send(f'{len(deleted)} messages deleted!')

    @commands.command(name='隨機', aliases=['random', 'choose', '選'])
    async def random_choice(self, ctx: commands.Context, *options: str):
        """隨機從多個選項中選取一個並 @ 使用者"""
        if len(options) == 0:
            await ctx.send(f"💡 請在指令後方輸入選項（用空格隔開）！例如：`-隨機 麥當勞 肯德基 7-11`")
            return
        
        import random
        chosen = random.choice(options)
        await ctx.send(f"🎲 <@{ctx.author.id}>，我幫你選了：**{chosen}**！")

    @commands.Cog.listener()
    async def on_command_error(self, ctx, err):
            await ctx.send(err)

async def setup(bot: commands.Bot):
    await bot.add_cog(Main(bot))