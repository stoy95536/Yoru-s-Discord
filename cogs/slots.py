import discord
from discord.ext import commands
import random
import asyncio
from cogs import db

class Slots(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # Emojis and their weights (probabilistic distribution)
        self.symbols = ['7️⃣', '💎', '🍇', '🍋', '🍊', '🍒']
        self.weights = [5, 10, 15, 20, 25, 25]

    def check_register(self, user_id):
        user_info = db.get_user(user_id)
        if user_info:
            return {
                'idx': None,
                'user': user_info["username"],
                'name': user_info["display_name"],
                'funds': user_info["funds"],
                'exp': user_info["exp"],
                'lv': user_info["level"],
                'raw_data': None
            }
        return None

    def update_register(self, data, user_id, new_funds, exp_gain):
        new_exp = data['exp'] + exp_gain
        db.update_user(user_id, funds=new_funds, exp=new_exp)

    @commands.command(name='slots', aliases=['slot', '拉霸', '老虎機'])
    async def slots(self, ctx: commands.Context, bet: str = ""):
        id = ctx.message.author.id
        name = ctx.message.author.display_name

        user_data = self.check_register(id)
        if not user_data:
            await ctx.send(f' <@{id}>, 您尚未註冊!\n請使用-login註冊')
            return

        if bet == "":
            await ctx.send(f' <@{id}>, 請輸入下注金額!\n用法: -slots <金額>')
            return

        if not bet.isdigit():
            await ctx.send(f' <@{id}>, 下注金額必須是正整數!\n用法: -slots <金額>')
            return

        bet_amount = int(bet)
        if bet_amount <= 0:
            await ctx.send(f' <@{id}>, 下注金額必須大於 0!')
            return

        current_funds = user_data['funds']
        if bet_amount > current_funds:
            await ctx.send(f' <@{id}>, 您的餘額不足!\n您目前有: {current_funds} 元')
            return

        # Deduct bet money first
        current_funds -= bet_amount

        # Send initial spin message
        msg = await ctx.send(f"🎰 **{name} 的老虎機開跑囉！** 🎰\n[ 🔄 | 🔄 | 🔄 ]\n下注金額: `{bet_amount}` 元")
        await asyncio.sleep(1.5)

        # Spin result (weighted choice)
        results = random.choices(self.symbols, weights=self.weights, k=3)

        # Calculate result
        counts = {}
        for r in results:
            counts[r] = counts.get(r, 0) + 1

        payout_multiplier = 0
        winnings = 0
        exp_gain = 30 # default exp gain for playing

        # Check for 3 matches
        if len(counts) == 1:
            match_symbol = results[0]
            multipliers = {
                '7️⃣': 50,
                '💎': 20,
                '🍇': 8,
                '🍋': 5,
                '🍊': 4,
                '🍒': 3
            }
            payout_multiplier = multipliers.get(match_symbol, 2)
            winnings = bet_amount * payout_multiplier
            exp_gain = 100
            result_str = f"🎉 **大獎來了！3 個 {match_symbol}**！獲得 {payout_multiplier} 倍獎金！"
        elif len(counts) == 2:
            # 2 of a kind
            match_symbol = None
            for sym, count in counts.items():
                if count == 2:
                    match_symbol = sym
                    break
            
            if match_symbol in ['7️⃣', '💎']:
                payout_multiplier = 3 if match_symbol == '7️⃣' else 2
                winnings = bet_amount * payout_multiplier
                exp_gain = 100
                result_str = f"✨ **中獎了！2 個 {match_symbol}**！獲得 {payout_multiplier} 倍獎金！"
            else:
                payout_multiplier = 1.5
                winnings = int(bet_amount * payout_multiplier)
                exp_gain = 100
                result_str = f"👍 **中獎！2 個 {match_symbol}**！獲得 1.5 倍獎金！"
        else:
            result_str = "😢 殘念！沒有中獎，再接再厲！"

        # Update balance
        final_funds = current_funds + winnings
        self.update_register(user_data, id, final_funds, exp_gain)

        # Edit original message
        result_icon = " | ".join(results)
        emoji_payout = f" ➔ 獲得 `{winnings}` 元！" if winnings > 0 else " ➔ 扣除下注金"
        
        embed = discord.Embed(
            title="🎰 老虎機 (Slot Machine) 🎰",
            description=f"玩家: <@{id}>\n\n"
                        f"**[ {result_icon} ]**\n\n"
                        f"{result_str}\n"
                        f"下注: `{bet_amount}` 元 {emoji_payout}\n"
                        f"餘額: `{final_funds}` 元 (+{exp_gain} EXP)",
            color=discord.Color.gold() if winnings > 0 else discord.Color.red()
        )

        await msg.delete()
        await ctx.send(embed=embed)

async def setup(bot):
    await bot.add_cog(Slots(bot))
