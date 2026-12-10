import discord
from discord.ext import commands
import random
import asyncio
from cogs import db

class RussianRoulette(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.games = {}  # guild_id: game_state dict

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

    def deduct_funds(self, user_id, amount):
        user_info = db.get_user(user_id)
        if user_info and user_info["funds"] >= amount:
            db.update_user(user_id, funds=user_info["funds"] - amount)
            return True
        return False

    def refund_funds(self, user_id, amount):
        user_info = db.get_user(user_id)
        if user_info:
            db.update_user(user_id, funds=user_info["funds"] + amount)

    def update_multiple_registers(self, updates):
        # updates is a dict: {user_id_str: (funds_change, exp_change)}
        db_updates = {}
        for uid, (funds_change, exp_change) in updates.items():
            user_info = db.get_user(uid)
            if user_info:
                db_updates[uid] = {
                    "funds": user_info["funds"] + funds_change,
                    "exp": user_info["exp"] + exp_change
                }
        db.update_multiple_users(db_updates)

    @commands.command(name='roulette', aliases=['輪盤', '俄羅斯輪盤'])
    async def roulette(self, ctx: commands.Context, bet: str = ""):
        guild_id = ctx.guild.id
        author_id = ctx.author.id
        name = ctx.author.display_name

        # Check if already active game in guild
        if guild_id in self.games:
            await ctx.send("此伺服器目前已經有正在進行中或報名中的輪盤遊戲！")
            return

        user_data = self.check_register(author_id)
        if not user_data:
            await ctx.send(f' <@{author_id}>, 您尚未註冊!\n請使用-login註冊')
            return

        if bet == "":
            await ctx.send(f' <@{author_id}>, 請輸入下注金額!\n用法: -roulette <金額>')
            return

        if not bet.isdigit():
            await ctx.send(f' <@{author_id}>, 下注金額必須是正整數!')
            return

        bet_amount = int(bet)
        if bet_amount <= 0:
            await ctx.send(f' <@{author_id}>, 下注金額必須大於 0!')
            return

        # Deduct bet to lock it
        if not self.deduct_funds(author_id, bet_amount):
            await ctx.send(f' <@{author_id}>, 您的餘額不足!\n您目前有: {user_data["funds"]} 元')
            return

        # Initialize lobby
        self.games[guild_id] = {
            'status': 'lobby',
            'bet': bet_amount,
            'players': [author_id],
            'player_names': {author_id: name},
            'creator': author_id,
            'turn_index': 0,
            'cylinder': [],
            'channel': ctx.channel,
            'lobby_task': None,
            'turn_task': None
        }

        # Start 60s auto-start timer
        self.games[guild_id]['lobby_task'] = self.bot.loop.create_task(self.lobby_timer(guild_id))

        await ctx.send(
            f"🎰 **{name} 發起了俄羅斯輪盤下注大廳！** 🎰\n"
            f"下注金額: `{bet_amount}` 元\n"
            f"報名時間：60 秒 (或由建立者輸入 `-sr` 提前開始)\n"
            f"輸入 `-jr` / `-join_roulette` 扣款加入遊戲！\n\n"
            f"目前玩家: <@{author_id}>"
        )

    @commands.command(name='join_roulette', aliases=['jr', '輪盤加入'])
    async def join_roulette(self, ctx: commands.Context):
        guild_id = ctx.guild.id
        author_id = ctx.author.id
        name = ctx.author.display_name

        game = self.games.get(guild_id)
        if not game:
            await ctx.send("目前沒有正在報名中的輪盤遊戲。歡迎輸入 `-roulette <金額>` 來發起一局！")
            return

        if game['status'] != 'lobby':
            await ctx.send("遊戲已經開始，無法加入！")
            return

        if author_id in game['players']:
            await ctx.send("你已經在大廳名單中了！")
            return

        if len(game['players']) >= 6:
            await ctx.send("大廳已滿 (上限 6 人)！")
            return

        user_data = self.check_register(author_id)
        if not user_data:
            await ctx.send(f' <@{author_id}>, 您尚未註冊!\n請使用-login註冊')
            return

        # Deduct funds
        if not self.deduct_funds(author_id, game['bet']):
            await ctx.send(f' <@{author_id}>, 您的餘額不足!\n本局需要下注: {game["bet"]} 元，您目前有: {user_data["funds"]} 元')
            return

        # Add player
        game['players'].append(author_id)
        game['player_names'][author_id] = name

        players_str = ", ".join([f"<@{p_id}>" for p_id in game['players']])
        await ctx.send(
            f"✅ <@{author_id}> 成功加入大廳！\n"
            f"目前玩家名單 ({len(game['players'])}/6): {players_str}"
        )

    @commands.command(name='start_roulette', aliases=['sr', '輪盤開始'])
    async def start_roulette(self, ctx: commands.Context):
        guild_id = ctx.guild.id
        game = self.games.get(guild_id)
        if not game:
            await ctx.send("目前沒有正在等待開始的輪盤遊戲。")
            return

        if game['status'] != 'lobby':
            await ctx.send("遊戲已經在進行中！")
            return

        if ctx.author.id != game['creator']:
            await ctx.send("只有建立大廳的玩家才能提前開始遊戲！")
            return

        # Cancel auto-timer
        if game['lobby_task']:
            game['lobby_task'].cancel()
            game['lobby_task'] = None

        await self.start_game_process(guild_id)

    @commands.command(name='cancel_roulette', aliases=['cr', '輪盤取消'])
    async def cancel_roulette(self, ctx: commands.Context):
        guild_id = ctx.guild.id
        game = self.games.get(guild_id)
        if not game:
            await ctx.send("目前沒有正在等待中的輪盤遊戲。")
            return

        if game['status'] != 'lobby':
            await ctx.send("遊戲已經開始，無法取消！")
            return

        if ctx.author.id != game['creator']:
            await ctx.send("只有建立大廳的玩家才能取消遊戲！")
            return

        if game['lobby_task']:
            game['lobby_task'].cancel()

        for p_id in game['players']:
            self.refund_funds(p_id, game['bet'])

        await ctx.send("❌ 遊戲大廳已被建立者取消，已全額退還下注金額。")
        del self.games[guild_id]

    @commands.command(name='shoot', aliases=['開槍', '砰'])
    async def shoot(self, ctx: commands.Context):
        guild_id = ctx.guild.id
        game = self.games.get(guild_id)
        if not game or game['status'] != 'playing':
            await ctx.send("目前沒有正在進行中的輪盤遊戲。")
            return

        current_player_id = game['players'][game['turn_index']]
        if ctx.author.id != current_player_id:
            await ctx.send(f"現在不是你的回合！請等待 <@{current_player_id}> 開槍。")
            return

        # Cancel turn timeout
        if game['turn_task']:
            game['turn_task'].cancel()
            game['turn_task'] = None

        await self.do_shoot(guild_id)

    async def lobby_timer(self, guild_id):
        try:
            await asyncio.sleep(60)
            await self.start_game_process(guild_id)
        except asyncio.CancelledError:
            pass

    async def timeout_handler(self, guild_id, player_id, turn_index):
        try:
            await asyncio.sleep(30)
            game = self.games.get(guild_id)
            if game and game['status'] == 'playing' and game['players'][game['turn_index']] == player_id:
                await game['channel'].send(f"⏰ <@{player_id}> 思考超時！系統自動扣下了扳機...")
                await self.do_shoot(guild_id)
        except asyncio.CancelledError:
            pass

    async def start_game_process(self, guild_id):
        game = self.games.get(guild_id)
        if not game or game['status'] != 'lobby':
            return

        if len(game['players']) < 2:
            await game['channel'].send("😢 報名時間結束，因人數不足 2 人，遊戲自動取消，並退還下注金額。")
            for p_id in game['players']:
                self.refund_funds(p_id, game['bet'])
            del self.games[guild_id]
            return

        # Set game status
        game['status'] = 'playing'
        game['all_players'] = list(game['players'])
        game['initial_count'] = len(game['players'])

        # Randomize players turn order
        random.shuffle(game['players'])

        # Load gun: 6 chambers, 1 bullet
        cylinder = [False] * 6
        cylinder[random.randint(0, 5)] = True
        game['cylinder'] = cylinder
        game['turn_index'] = 0

        player_list_str = " ➔ ".join([f"<@{p_id}>" for p_id in game['players']])
        first_player_id = game['players'][0]

        await game['channel'].send(
            f"🔫 **俄羅斯輪盤正式開始！** 🔫\n"
            f"手槍已裝彈完畢 (6發子彈，其中1發為實彈)！\n"
            f"開槍順序：{player_list_str}\n\n"
            f"首先輪到：<@{first_player_id}>。請輸入 `-shoot` / `-開槍` 進行射擊！(限時 30 秒)"
        )

        # Start timeout task
        game['turn_task'] = self.bot.loop.create_task(self.timeout_handler(guild_id, first_player_id, 0))

    async def do_shoot(self, guild_id):
        game = self.games.get(guild_id)
        if not game or game['status'] != 'playing':
            return

        current_player_id = game['players'][game['turn_index']]
        
        # Pull trigger
        bullet = game['cylinder'].pop(0)

        await game['channel'].send(f"🔫 <@{current_player_id}> 顫抖地舉起左輪手槍指向自己的太陽穴，扣下扳機...")
        await asyncio.sleep(1.5)

        if bullet:
            # Bang!
            await game['channel'].send(f"💥 **砰！！！** (BANG!!!) 伴隨一聲巨響，太陽穴火光閃過！☠️ <@{current_player_id}> 中彈倒地，被淘汰了！")
            game['players'].remove(current_player_id)

            # Check win condition
            if len(game['players']) == 1:
                winner_id = game['players'][0]
                total_pot = game['bet'] * game['initial_count']

                # Update database
                updates = {}
                for p_id in game['all_players']:
                    if p_id == winner_id:
                        updates[str(p_id)] = (total_pot, 150)
                    else:
                        updates[str(p_id)] = (0, 50)

                self.update_multiple_registers(updates)

                embed = discord.Embed(
                    title="🏆 俄羅斯輪盤 - 遊戲結束 🏆",
                    description=f"恭喜唯一的倖存者 <@{winner_id}> 獲得最終勝利！\n\n"
                                f"💵 獨得總獎金：`{total_pot}` 元！(+150 EXP)\n"
                                f"💀 其餘玩家被擊中淘汰，獲得 +50 EXP 以資鼓勵。",
                    color=discord.Color.gold()
                )
                await game['channel'].send(embed=embed)

                # Cleanup
                if game['turn_task']:
                    game['turn_task'].cancel()
                del self.games[guild_id]
                return
            else:
                # Reload gun for remaining players
                game['cylinder'] = [False] * 6
                game['cylinder'][random.randint(0, 5)] = True
                await game['channel'].send("🔄 重新為手槍裝填 1 顆實彈，旋轉並打亂彈夾！")
                
                # Correct turn index index bounds
                game['turn_index'] = game['turn_index'] % len(game['players'])
        else:
            # Safe!
            await game['channel'].send("*喀！* (Click) 手槍發出空響！什麼事都沒發生。呼... 真是命大！😅")
            game['turn_index'] = (game['turn_index'] + 1) % len(game['players'])

        next_player_id = game['players'][game['turn_index']]
        await game['channel'].send(f"下一位輪到：<@{next_player_id}>。請輸入 `-shoot` / `-開槍` 進行射擊！(限時 30 秒)")

        # Start new timeout task
        game['turn_task'] = self.bot.loop.create_task(self.timeout_handler(guild_id, next_player_id, game['turn_index']))

async def setup(bot):
    await bot.add_cog(RussianRoulette(bot))
