import discord
from discord.ext import commands
from cogs import db

class RegisterSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.user = {}
        self.name = {}
        self.fund = {}
        self.level_ = {}
        self.exp_ = {}
        
    def check_register(self, user):
        user_info = db.get_user(user)
        if user_info:
            self.user[f'{user}'] = user_info["username"]
            self.name[f'{user}'] = user_info["display_name"]
            self.fund[f'{user}'] = user_info["funds"]
            self.exp_[f'{user}'] = user_info["exp"]
            self.level_[f'{user}'] = user_info["level"]
            return True
        return False

    @commands.command()
    async def login(self, ctx: commands.Context):
        id = ctx.message.author.id
        user = ctx.message.author.name
        name = ctx.message.author.display_name
        
        user_info = db.get_user(id)
        if user_info:
            await ctx.send(f'{name}, 已經註冊過了!')
            return
        
        db.register_user(id, user, name, funds=1000, exp=0, level=0)
        await ctx.send(f'{name}, 註冊成功!')

    @commands.command()
    async def info(self, ctx: commands.Context):
        id = ctx.message.author.id
        user_info = db.get_user(id)
        if user_info:
            name = user_info["display_name"]
            funds = user_info["funds"]
            exp = user_info["exp"]
            lv = user_info["level"]
            await ctx.send(f'<@{id}>\n```名稱:{name}\n目前您有的資金:{funds}元\n經驗值:{exp}\n等級:{lv}```')
            return 
            
        await ctx.send(f' <@{id}>, 您尚未註冊!\n請使用-login註冊')

    @commands.command(name='level_up', aliases=['lvup'])
    async def level_up(self, ctx: commands.Context):
        id = ctx.message.author.id
        
        user_info = db.get_user(id)
        if user_info:
            self.check_register(id)
            exp = user_info["exp"]
            level = user_info["level"]
            
            orig_level = level
            if level <= 10:
                level_up = exp//500
                exp -= level_up * 500
                level += level_up
            elif level <= 50:
                level_up = exp//1000
                exp -= level_up * 1000
                level += level_up
            else:
                level_up = exp//2000
                exp -= level_up * 2000
                level += level_up
            
            db.update_user(id, exp=exp, level=level)
            self.check_register(id)
            
            showdata = await ctx.send(f"```名稱:{user_info['display_name']}\n經驗值剩餘:{exp}\n等級提升:{level - orig_level}```")
        else:
            await ctx.send(f' <@{id}>, 您尚未註冊!\n請使用-login註冊')

async def setup(bot: commands.Bot):
    await bot.add_cog(RegisterSystem(bot))