import discord
from discord.ext import commands
from datetime import datetime
from cogs import db

class DailyCheck(commands.Cog):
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
        
    def check_sign_in(self, username):
        user_info = db.get_user(username)
        if user_info:
            funds = 1000000 + user_info["funds"]
            exp = 200 + user_info["exp"]
            db.update_user(username, funds=funds, exp=exp, daily_cooldown=str(datetime.now().date()))

    @commands.command(name='daily', aliases=['check-in', 'chk-in', 'signin'])
    async def daily(self, ctx: commands.Context):
        id = ctx.message.author.id
        flag = self.check_register(id)
        
        if flag == True:
            user_info = db.get_user(id)
            today_str = str(datetime.now().date())
            last_sign_in = user_info.get("daily_cooldown", "")
            
            if last_sign_in == today_str:
                await ctx.send("你已經簽到過了")
            else:
                self.check_sign_in(id)
                self.check_register(id)
                await ctx.send(f"成功簽到 {today_str} \n增加 100000 元資金與 200 EXP")
        else:
            await ctx.send(f' <@{id}>, 您尚未註冊!\n請使用-login註冊')
            return  

async def setup(bot: commands.Bot):
    await bot.add_cog(DailyCheck(bot))