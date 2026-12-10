import discord
from discord.ext import commands
import os
import time
import random
from cogs import db

class Economy(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def check_register(self, user_id):
        user_info = db.get_user(user_id)
        if user_info:
            info_list = [
                user_info["username"],
                user_info["display_name"],
                str(user_info["funds"]),
                str(user_info["exp"]),
                str(user_info["level"])
            ]
            return True, None, info_list, None
        return False, None, None, None

    def update_user_data(self, lines, idx, user_id, user_info, new_funds, new_exp):
        db.update_user(user_id, funds=new_funds, exp=new_exp)

    def get_work_cooldown(self, user_id):
        user_info = db.get_user(user_id)
        if user_info:
            return user_info.get("work_cooldown", 0.0)
        return 0.0

    def set_work_cooldown(self, user_id, timestamp):
        db.update_user(user_id, work_cooldown=timestamp)

    def get_debt(self, user_id):
        user_info = db.get_user(user_id)
        if user_info:
            return user_info.get("debt", 0)
        return 0

    def set_debt(self, user_id, debt_amount):
        db.update_user(user_id, debt=debt_amount)

    @commands.command(name='work', aliases=['工作', 'w'])
    async def work(self, ctx: commands.Context):
        id = ctx.message.author.id
        registered, idx, user_info, lines = self.check_register(id)
        if not registered:
            await ctx.send(f"❌ <@{id}>，您尚未註冊！\n請使用 `-login` 註冊後再進行打工。")
            return

        current_time = time.time()
        last_work = self.get_work_cooldown(id)
        cooldown_period = 3600  # 1 小時

        if current_time - last_work < cooldown_period:
            remaining = int(cooldown_period - (current_time - last_work))
            minutes = remaining // 60
            seconds = remaining % 60
            await ctx.send(f"⏳ <@{id}>，您工作太累了！需要休息。請等待 `{minutes}` 分 `{seconds}` 秒後再繼續打工。")
            return

        # 隨機打工獎勵
        earned_funds = random.randint(500, 2000)
        earned_exp = random.randint(50, 150)

        # 趣味工作描述
        jobs = [
            f"你幫街坊鄰居抓走失的小貓，主人非常感激地塞給你 {earned_funds} 元！",
            f"你在便利商店值大夜班，雖然睏得要命，但拿到了薪水 {earned_funds} 元！",
            f"你幫 YoruAkisame 寫 Discord 機器人程式，寫到頭髮掉光，獲得了工資 {earned_funds} 元！",
            f"你跑外送遇到大雨但送了滿載，獲得了外送費與小費共 {earned_funds} 元！",
            f"你在街頭賣藝彈吉他，歌聲動人，路人打賞了 {earned_funds} 元！",
            f"你到附近的工地搬磚打零工，揮灑汗水後領到了現金 {earned_funds} 元！",
            f"你當了一天的電競教練，帶領學員打出精彩操作，賺到了指導費 {earned_funds} 元！",
            f"你協助實驗室進行睡眠測試，在床上睡了 8 小時，起床拿到補貼 {earned_funds} 元！"
        ]
        job_desc = random.choice(jobs)

        # 更新玩家狀態
        current_funds = int(float(user_info[2]))
        current_exp = int(user_info[3])
        new_funds = current_funds + earned_funds
        new_exp = current_exp + earned_exp

        self.update_user_data(lines, idx, id, user_info, new_funds, new_exp)
        self.set_work_cooldown(id, current_time)

        # 發送精美 Embed
        embed = discord.Embed(
            title="👷 打工成果 👷",
            description=f"**玩家**: <@{id}>\n\n"
                        f"🔹 **工作內容**: {job_desc}\n\n"
                        f"💰 **獲得資金**: `+{earned_funds}` 元\n"
                        f"✨ **獲得經驗**: `+{earned_exp}` EXP\n"
                        f"💼 **目前總資產**: `{new_funds}` 元\n\n"
                        f"*💡 溫馨提示：別忘了使用 `-level_up` 來檢查是否可以升級喔！*",
            color=discord.Color.green()
        )
        await ctx.send(embed=embed)

    @commands.group(name='bank', aliases=['銀行'], invoke_without_command=True)
    async def bank(self, ctx: commands.Context):
        # 預設呼叫 bank status
        await ctx.invoke(self.bank_status)

    @bank.command(name='status', aliases=['狀態', 'info'])
    async def bank_status(self, ctx: commands.Context):
        id = ctx.message.author.id
        registered, idx, user_info, lines = self.check_register(id)
        if not registered:
            await ctx.send(f"❌ <@{id}>，您尚未註冊！\n請使用 `-login` 註冊後再查詢。")
            return

        level = int(user_info[4])
        funds = int(float(user_info[2]))
        debt = self.get_debt(id)
        max_borrow_limit = 3000000 + (level * 300000)
        remaining_credit = max(0, max_borrow_limit - debt)

        embed = discord.Embed(
            title="🏦 鵝鵝大銀行 - 信用帳戶 🏦",
            description=f"**客戶**: <@{id}>\n"
                        f"**客戶等級**: `Lv.{level}`\n\n"
                        f"💵 **手頭現金**: `{funds}` 元\n"
                        f"⚠️ **當前債務**: `{debt}` 元\n"
                        f"💳 **最大貸款額度**: `{max_borrow_limit}` 元\n"
                        f"📈 **剩餘可貸額度**: `{remaining_credit}` 元\n\n"
                        f"*💡 使用 `-bank borrow <金額>` 借款，`-bank repay <金額>` 還款。*",
            color=discord.Color.blue()
        )
        await ctx.send(embed=embed)

    @bank.command(name='borrow', aliases=['借款', '借錢'])
    async def bank_borrow(self, ctx: commands.Context, amount: int = 0):
        id = ctx.message.author.id
        registered, idx, user_info, lines = self.check_register(id)
        if not registered:
            await ctx.send(f"❌ <@{id}>，您尚未註冊！\n請使用 `-login` 註冊後再借款。")
            return

        if amount <= 0:
            await ctx.send(f"💡 請指定要借款的金額。例如：`-bank borrow 1000`")
            return

        funds = int(float(user_info[2]))
        
        # 借款資格檢查：現金必須小於 1,500,000 元 (5000 * 300)
        if funds >= 1500000:
            await ctx.send(f"❌ <@{id}>，您手頭上還有 `{funds}` 元，不符合借款資格！\n鵝鵝大銀行僅為資產低於 `1,500,000` 元的客戶提供借貸服務。請先去花完吧！")
            return

        level = int(user_info[4])
        debt = self.get_debt(id)
        max_borrow_limit = 3000000 + (level * 300000)
        
        if debt + amount > max_borrow_limit:
            remaining = max(0, max_borrow_limit - debt)
            await ctx.send(f"❌ <@{id}>，借款失敗！\n您申請的金額使得總債務超過了您的最大信用額度 `Lv.{level}: {max_borrow_limit}` 元。\n您目前最多只能再借 `{remaining}` 元。")
            return

        # 計息機制：10% 利息
        interest = int(amount * 0.1)
        added_debt = amount + interest
        new_debt = debt + added_debt
        new_funds = funds + amount

        # 更新資料
        self.update_user_data(lines, idx, id, user_info, new_funds, int(user_info[3]))
        self.set_debt(id, new_debt)

        embed = discord.Embed(
            title="🏦 銀行借貸成功 🏦",
            description=f"**客戶**: <@{id}>\n\n"
                        f"💰 **借入金額**: `{amount}` 元\n"
                        f"📈 **單次手續費與利息**: `{interest}` 元 (計 10%)\n"
                        f"⚠️ **新增債務**: `{added_debt}` 元\n\n"
                        f"💵 **目前手頭現金**: `{new_funds}` 元\n"
                        f"🏦 **當前總債務**: `{new_debt}` 元",
            color=discord.Color.gold()
        )
        await ctx.send(embed=embed)

    @bank.command(name='repay', aliases=['還款', '還錢'])
    async def bank_repay(self, ctx: commands.Context, amount_str: str = ""):
        id = ctx.message.author.id
        registered, idx, user_info, lines = self.check_register(id)
        if not registered:
            await ctx.send(f"❌ <@{id}>，您尚未註冊！\n請使用 `-login` 註冊後再還款。")
            return

        if not amount_str:
            await ctx.send(f"💡 請指定還款金額。例如：`-bank repay 1000` 或 `-bank repay all` 償還所有債務。")
            return

        debt = self.get_debt(id)
        if debt <= 0:
            await ctx.send(f"🏦 <@{id}>，您目前沒有任何欠款，不需要還錢！")
            return

        funds = int(float(user_info[2]))
        if funds <= 0:
            await ctx.send(f"❌ <@{id}>，您身無分文，無法償還債務！請先 `-work` 賺錢或進行遊戲。")
            return

        # 解析還款金額
        if amount_str.lower() in ['all', 'payall', '全部', '全部還清']:
            repay_amount = min(debt, funds)
        else:
            try:
                repay_amount = int(amount_str)
            except ValueError:
                await ctx.send(f"❌ 輸入格式錯誤！請輸入數字或 `all`。例如：`-bank repay 1000`")
                return

            if repay_amount <= 0:
                await ctx.send(f"❌ 還款金額必須大於 0 元。")
                return
            
            if repay_amount > funds:
                await ctx.send(f"❌ 還款失敗！您沒有足夠的現金。您手頭上只有 `{funds}` 元。")
                return

            # 如果還款大於債務，只收取債務金額
            repay_amount = min(repay_amount, debt)

        new_funds = funds - repay_amount
        new_debt = debt - repay_amount

        # 更新資料
        self.update_user_data(lines, idx, id, user_info, new_funds, int(user_info[3]))
        self.set_debt(id, new_debt)

        embed = discord.Embed(
            title="🏦 銀行還款成功 🏦",
            description=f"**客戶**: <@{id}>\n\n"
                        f"📉 **償還金額**: `{repay_amount}` 元\n"
                        f"💵 **扣除後手頭現金**: `{new_funds}` 元\n"
                        f"🏦 **剩餘總債務**: `{new_debt}` 元",
            color=discord.Color.green()
        )
        await ctx.send(embed=embed)

async def setup(bot: commands.Bot):
    await bot.add_cog(Economy(bot))
