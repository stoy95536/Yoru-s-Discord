import discord
from discord.ext import commands
from tabulate import tabulate
from cogs import db


class NewFeature(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name='新功能')
    async def new_feature(self, ctx):
        await ctx.send('這是新加載的功能！')
    
    @commands.command(name='table')
    async def table(self,ctx):
        表格資料 = [
            ["名稱", "年齡", "職業"],
            ["小明", "25", "工程師"],
            ["小華", "30", "設計師"],
            ["小美", "22", "學生"]
        ]

        # 計算每欄的最大寬度
        col_widths = [max(len(str(item)) for item in col) for col in zip(*表格資料)]

        # 格式化表格
        表格訊息 = ""
        for row in 表格資料:
            formatted_row = " | ".join(f"{item:<{col_widths[idx]}}" for idx, item in enumerate(row))
            表格訊息 += formatted_row + "\n"
            if row == 表格資料[0]:  # 添加表頭分隔線
                表格訊息 += "-+-".join("-" * width for width in col_widths) + "\n"

        # 創建 embed
        embed = discord.Embed(title="資料表格", description=f"```\n{表格訊息}\n```", color=discord.Color.blue())
        await ctx.send(embed=embed)
    
        # tablemsg = "```\n" + tabulate(tabledata, headers="firstrow", tablefmt="grid") + "\n```"
    
        # await ctx.send(tablemsg)
    @commands.command(name='mentions')
    async def 讀取(self,ctx):
        if ctx.message.mentions:
            mentioned_users = [user.mention for user in ctx.message.mentions]
            
            # showid = await ctx.send(f'{mentioned_users[0][2:-1]}{type(mentioned_users[0])}')
            # response = "你提到的使用者: " + ", ".join(mentioned_users)
        else:
            response = "你沒有提到任何使用者。"
        
        await ctx.send(response)
    @commands.command(name='add_funds',aliases=['add-f','增加資金'])
    @commands.is_owner()  
    async def add_funds(self, ctx):
        if ctx.message.mentions:
            mentioned_users = [user.mention for user in ctx.message.mentions]
            
            def check(m):
                return m.author == ctx.author and m.channel == ctx.channel and m.content.isdigit()

            await ctx.send(f'請輸入要加多少錢')
            money = await self.bot.wait_for('message', check=check)
            add_amount = int(money.content)
            
            updates = {}
            for mention in mentioned_users:
                user_id = mention[2:-1]
                user_info = db.get_user(user_id)
                if user_info:
                    updates[user_id] = {
                        "funds": user_info["funds"] + add_amount
                    }
            
            if updates:
                db.update_multiple_users(updates)
            
            await ctx.send(f'已完成加值')
    
    @commands.command(name='Transfer',aliases=['轉帳'])
    async def transfer(self,ctx:commands.Context):
        if ctx.message.mentions:
            id = ctx.message.author.id 
            mentioned_users = [user.mention for user in ctx.message.mentions]
            
            def check(m):
                return m.author == ctx.author and m.channel == ctx.channel and m.content.isdigit()

            await ctx.send(f'請問要轉多少錢')
            money = await self.bot.wait_for('message', check=check)
            amount_per_person = int(money.content)
            total_pay = amount_per_person * len(mentioned_users)
        
            sender_info = db.get_user(id)
            if not sender_info:
                await ctx.send("您尚未註冊，無法進行轉帳。")
                return
                
            if total_pay > sender_info["funds"]:
                await ctx.send(f'您的餘額不足，您的餘額還剩{sender_info["funds"]}')
                return
            
            db.update_user(id, funds=sender_info["funds"] - total_pay)
            
            updates = {}
            for mention in mentioned_users:
                recipient_id = mention[2:-1]
                recipient_info = db.get_user(recipient_id)
                if recipient_info:
                    updates[recipient_id] = {
                        "funds": recipient_info["funds"] + amount_per_person
                    }
            if updates:
                db.update_multiple_users(updates)
            
            await ctx.send(f'已完成轉帳')
    
    
            
    
    

async def setup(bot):
    await bot.add_cog(NewFeature(bot))