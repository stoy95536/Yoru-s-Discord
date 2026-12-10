import discord
from discord.ext import commands
import random
import asyncio
from cogs import db

WORD_DATABASE = [
    ("蘋果", "梨子"),
    ("馬鈴薯", "地瓜"),
    ("台積電", "聯電"),
    ("麥當勞", "肯德基"),
    ("自行車", "摩托車"),
    ("眉毛", "睫毛"),
    ("牛奶", "豆漿"),
    ("可口可樂", "百事可樂"),
    ("微信", "支付寶"),
    ("吉他", "琵琶"),
    ("鋼琴", "風琴"),
    ("火車", "高鐵"),
    ("地鐵", "輕軌"),
    ("蝴蝶", "蜜蜂"),
    ("玫瑰", "康乃馨"),
    ("醫生", "護士"),
    ("警察", "保安"),
    ("老師", "教授"),
    ("手機", "平板"),
    ("雨傘", "雨衣"),
    ("香蕉", "芭樂"),
    ("西瓜", "哈密瓜"),
    ("牛肉麵", "拉麵"),
    ("火鍋", "麻辣燙"),
    ("漢堡", "三明治"),
    ("咖啡", "奶茶"),
    ("火柴", "打火機"),
    ("原子筆", "鉛筆"),
    ("筆記本", "日記本"),
]

class SpyGame:
    def __init__(self, guild_id, host_id):
        self.guild_id = guild_id
        self.host_id = host_id
        self.players = []  # 玩家 ID 列表
        self.player_names = {}  # ID -> 暱稱
        self.roles = {}  # ID -> "平民" 或 "臥底"
        self.words = {}  # ID -> 分配詞語
        self.is_alive = {}  # ID -> 是否存活 (bool)
        self.state = "JOINING"  # JOINING, DESCRIBING, VOTING, ENDED
        
        self.desc_order = []  # 發言順序玩家 ID 列表
        self.current_desc_idx = 0  # 目前發言順序指標
        self.votes = {}  # voter_id -> target_id 或 "skip"
        self.word_pair = None
        self.civilian_word = None
        self.spy_word = None


class SpyLobbyView(discord.ui.View):
    def __init__(self, ctx, game, cog):
        super().__init__(timeout=300.0)
        self.ctx = ctx
        self.game = game
        self.cog = cog
        self.message = None

    @discord.ui.button(label="➕ 加入遊戲", style=discord.ButtonStyle.success, custom_id="spy_lobby_join")
    async def join_game(self, interaction: discord.Interaction, button: discord.ui.Button):
        p_id = interaction.user.id
        
        user_info = db.get_user(p_id)
        if not user_info:
            await interaction.response.send_message("❌ 您尚未註冊！請在頻道使用 `-login` 註冊後再加入遊戲。", ephemeral=True)
            return

        if p_id in self.game.players:
            await interaction.response.send_message("⚠️ 您已經加入遊戲了！", ephemeral=True)
            return

        if len(self.game.players) >= 10:
            await interaction.response.send_message("❌ 遊戲人數已滿（上限 10 人）！", ephemeral=True)
            return

        self.game.players.append(p_id)
        self.game.player_names[p_id] = interaction.user.display_name
        
        await interaction.response.send_message("✅ 成功加入誰是臥底遊戲！", ephemeral=True)
        await self.cog.update_lobby_message(self.ctx, self.game, self.message, self)

    @discord.ui.button(label="➖ 退出遊戲", style=discord.ButtonStyle.danger, custom_id="spy_lobby_leave")
    async def leave_game(self, interaction: discord.Interaction, button: discord.ui.Button):
        p_id = interaction.user.id
        if p_id not in self.game.players:
            await interaction.response.send_message("⚠️ 您不在遊戲名單中！", ephemeral=True)
            return

        if p_id == self.game.host_id:
            await interaction.response.send_message("⚠️ 您是遊戲發起者，若要取消遊戲請使用強制結束按鈕。", ephemeral=True)
            return

        self.game.players.remove(p_id)
        if p_id in self.game.player_names:
            del self.game.player_names[p_id]

        await interaction.response.send_message("✅ 已退出遊戲！", ephemeral=True)
        await self.cog.update_lobby_message(self.ctx, self.game, self.message, self)

    @discord.ui.button(label="🏁 開始遊戲", style=discord.ButtonStyle.primary, custom_id="spy_lobby_start")
    async def start_game(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.game.host_id:
            await interaction.response.send_message("⚠️ 只有遊戲發起者（Host）才能點擊開始！", ephemeral=True)
            return

        if len(self.game.players) < 3:
            await interaction.response.send_message("❌ 人數不足，至少需要 3 位玩家才能開始！", ephemeral=True)
            return

        self.stop()
        
        for item in self.children:
            item.disabled = True
        try:
            await interaction.response.edit_message(view=self)
        except Exception:
            pass

        await self.cog.start_spy_game_session(self.ctx, self.game)

    @discord.ui.button(label="❌ 終止大廳", style=discord.ButtonStyle.secondary, custom_id="spy_lobby_cancel")
    async def cancel_lobby(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.game.host_id:
            await interaction.response.send_message("⚠️ 只有遊戲發起者才能關閉大廳！", ephemeral=True)
            return

        self.stop()
        for item in self.children:
            item.disabled = True
        
        if self.ctx.guild.id in self.cog.active_games:
            del self.cog.active_games[self.ctx.guild.id]

        await interaction.response.edit_message(content="❌ 遊戲大廳已被主辦者關閉。", embed=None, view=self)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        
        if self.ctx.guild.id in self.cog.active_games:
            del self.cog.active_games[self.ctx.guild.id]

        try:
            await self.message.edit(content="⏳ 招募大廳已逾時，自動關閉大廳。", embed=None, view=self)
        except Exception:
            pass


class SpyGamePlayView(discord.ui.View):
    def __init__(self, ctx, game, cog):
        super().__init__(timeout=300.0)
        self.ctx = ctx
        self.game = game
        self.cog = cog
        self.message = None

    @discord.ui.button(label="🔎 查詢我的詞語", style=discord.ButtonStyle.success, custom_id="spy_query_word")
    async def query_word(self, interaction: discord.Interaction, button: discord.ui.Button):
        p_id = interaction.user.id
        if p_id not in self.game.players:
            await interaction.response.send_message("⚠️ 你不在這場遊戲中！", ephemeral=True)
            return
        
        user_word = self.game.words.get(p_id, "未知")
        await interaction.response.send_message(
            content=f"🔎 你的詞語是：**{user_word}**\n身份：**{self.game.roles[p_id]}**\n\n⚠️ 注意：請不要洩漏你的詞語或私密畫面！",
            ephemeral=True
        )

    @discord.ui.button(label="▶️ 描述完成，換下一位", style=discord.ButtonStyle.primary, custom_id="spy_next_desc")
    async def next_description(self, interaction: discord.Interaction, button: discord.ui.Button):
        p_id = interaction.user.id
        
        # 僅允許當前發言玩家或 Host 推進發言
        current_speaker_id = self.game.desc_order[self.game.current_desc_idx]
        if p_id != current_speaker_id and p_id != self.game.host_id:
            await interaction.response.send_message("⚠️ 只有當前輪到發言的玩家或 Host 才能點擊推進！", ephemeral=True)
            return

        self.game.current_desc_idx += 1
        
        if self.game.current_desc_idx < len(self.game.desc_order):
            # 繼續下一位
            next_speaker = self.game.desc_order[self.game.current_desc_idx]
            await interaction.response.send_message(f"📢 描述完畢！換下一位：<@{next_speaker}> 描述他的詞語。")
            await self.cog.update_play_message(self.ctx, self.game, self.message, self)
        else:
            # 發言全部結束，進入白天的投票放逐
            self.stop()
            for item in self.children:
                item.disabled = True
            try:
                await interaction.response.edit_message(view=self)
            except Exception:
                pass
            
            await self.ctx.send("🗳️ 所有玩家已描述完畢！請大家開始討論並投票選出心目中的臥底。")
            await self.cog.start_day_vote(self.ctx, self.game)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        try:
            await self.message.edit(content="⏳ 遊戲發言逾時，大廳強制結束。", view=self)
        except Exception:
            pass


class SpyVoteSelect(discord.ui.Select):
    def __init__(self, game, living_players):
        options = [
            discord.SelectOption(label=game.player_names[p_id], value=str(p_id))
            for p_id in living_players
        ]
        options.append(discord.SelectOption(label="💤 棄票", value="skip"))
        super().__init__(placeholder="選擇你懷疑的臥底...", options=options)
        self.game = game

    async def callback(self, interaction: discord.Interaction):
        voter_id = interaction.user.id
        if voter_id not in self.game.players:
            await interaction.response.send_message("⚠️ 你不是此局遊戲的玩家！", ephemeral=True)
            return
        if not self.game.is_alive[voter_id]:
            await interaction.response.send_message("❌ 你已經死亡，無法投票！", ephemeral=True)
            return

        val = self.values[0]
        if val == "skip":
            self.game.votes[voter_id] = "skip"
            await interaction.response.send_message("💤 你投了棄票。", ephemeral=True)
        else:
            target_id = int(val)
            self.game.votes[voter_id] = target_id
            await interaction.response.send_message(f"🗳️ 你投票給：**{self.game.player_names[target_id]}**。", ephemeral=True)


class SpyResolveVoteButton(discord.ui.Button):
    def __init__(self, game, cog):
        super().__init__(label="🗳️ 結算投票", style=discord.ButtonStyle.success)
        self.game = game
        self.cog = cog

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.game.host_id:
            await interaction.response.send_message("⚠️ 只有遊戲發起者（Host）才能結算投票！", ephemeral=True)
            return

        self.view.stop()
        
        for item in self.view.children:
            item.disabled = True
        try:
            await interaction.response.edit_message(view=self.view)
        except Exception:
            pass

        await self.cog.resolve_day_vote(self.view.ctx, self.game)


class SpyVoteView(discord.ui.View):
    def __init__(self, ctx, game, cog):
        super().__init__(timeout=180.0)
        self.ctx = ctx
        self.game = game
        self.cog = cog
        self.message = None

        living_players = [p for p in game.players if game.is_alive[p]]
        self.add_item(SpyVoteSelect(game, living_players))
        self.add_item(SpyResolveVoteButton(game, cog))

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        try:
            await self.message.edit(content="⏳ 投票放逐已逾時，遊戲強制終止。", view=self)
        except Exception:
            pass


class Spy(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.active_games = {}  # guild_id -> SpyGame

    @commands.command(name='spy', aliases=['undercover', '誰是臥底'])
    async def spy_cmd(self, ctx: commands.Context):
        guild_id = ctx.guild.id
        
        user_info = db.get_user(ctx.author.id)
        if not user_info:
            await ctx.send(f"❌ <@{ctx.author.id}>，您尚未註冊！\n請使用 `-login` 註冊後再發起遊戲。")
            return

        if guild_id in self.active_games:
            active_game = self.active_games[guild_id]
            if active_game.state != "ENDED":
                await ctx.send("⚠️ 此伺服器已經有一個正在進行中的誰是臥底遊戲！")
                return
        
        game = SpyGame(guild_id, ctx.author.id)
        game.players.append(ctx.author.id)
        game.player_names[ctx.author.id] = ctx.author.display_name
        self.active_games[guild_id] = game

        embed = discord.Embed(
            title="🕵️ 誰是臥底 (Who is the Spy) 遊戲大廳",
            description=f"主辦人：<@{ctx.author.id}>\n請點擊下方按鈕加入或退出大廳，並由主辦人開始遊戲。\n最低要求 3 人，上限 10 人。",
            color=0x9B59B6
        )
        embed.add_field(
            name=f"👥 目前加入名單 (1/10)",
            value=f"1. <@{ctx.author.id}> ({ctx.author.display_name})",
            inline=False
        )

        view = SpyLobbyView(ctx, game, self)
        msg = await ctx.send(embed=embed, view=view)
        view.message = msg

    @commands.command(name='spy_stop', aliases=['spystop', '臥底停止'])
    async def stop_spy_cmd(self, ctx: commands.Context):
        guild_id = ctx.guild.id
        if guild_id in self.active_games:
            game = self.active_games[guild_id]
            if ctx.author.id == game.host_id or ctx.author.guild_permissions.administrator:
                del self.active_games[guild_id]
                await ctx.send("🛑 誰是臥底遊戲已被強制停止，並關閉該伺服器的遊戲大廳。")
            else:
                await ctx.send("❌ 只有遊戲發起者或管理員才能強制終止遊戲！")
        else:
            await ctx.send("❌ 目前沒有正在進行中的誰是臥底遊戲。")

    async def update_lobby_message(self, ctx, game, message, view):
        embed = discord.Embed(
            title="🕵️ 誰是臥底 (Who is the Spy) 遊戲大廳",
            description=f"主辦人：<@{game.host_id}>\n請點擊下方按鈕加入或退出大廳，並由主辦人開始遊戲。\n最低要求 3 人，上限 10 人。",
            color=0x9B59B6
        )
        
        player_list = "\n".join([f"{idx+1}. <@{p_id}> ({game.player_names[p_id]})" for idx, p_id in enumerate(game.players)])
        if not player_list:
            player_list = "暫無玩家加入"
            
        embed.add_field(
            name=f"👥 目前加入名單 ({len(game.players)}/10)",
            value=player_list,
            inline=False
        )
        
        try:
            await message.edit(embed=embed, view=view)
        except Exception as e:
            print(f"[Spy] Update lobby message failed: {e}")

    async def start_spy_game_session(self, ctx, game):
        # 1. 隨機抽取一組詞語對
        pair = random.choice(WORD_DATABASE)
        game.word_pair = pair
        
        # 2. 隨機決定平民跟臥底各拿哪一個詞
        words_list = list(pair)
        random.shuffle(words_list)
        game.civilian_word = words_list[0]
        game.spy_word = words_list[1]
        
        # 3. 分配臥底角色數量
        num_players = len(game.players)
        if num_players <= 5:
            num_spies = 1
        elif num_players <= 8:
            num_spies = 2
        else:
            num_spies = 2

        # 4. 隨機挑選臥底
        spy_ids = random.sample(game.players, num_spies)
        
        for p_id in game.players:
            game.is_alive[p_id] = True
            if p_id in spy_ids:
                game.roles[p_id] = "臥底"
                game.words[p_id] = game.spy_word
            else:
                game.roles[p_id] = "平民"
                game.words[p_id] = game.civilian_word

        # 5. 排定描述順序
        game.desc_order = random.sample(game.players, len(game.players))
        game.current_desc_idx = 0

        await ctx.send("🕵️ 詞語已分配完畢！請每個人點選下方白板中的 `🔎 查詢我的詞語` 按鈕，在暫時性訊息（Ephemeral）中私密查閱自己的詞語與身份。")
        
        # 開始第一輪發言
        await self.start_description_round(ctx, game)

    async def start_description_round(self, ctx, game):
        game.state = "DESCRIBING"
        game.current_desc_idx = 0
        # 重新洗牌發言順序
        living_players = [p for p in game.players if game.is_alive[p]]
        game.desc_order = random.sample(living_players, len(living_players))
        
        first_speaker = game.desc_order[0]
        await ctx.send(f"📢 描述發言階段開始！請按照排定順序在頻道中用一句話描述你的詞，但千萬不能說出該詞語本身！\n\n第一個發言者：<@{first_speaker}>。描述完請點選下方的 `描述完成` 按鈕換下一位。")
        
        await self.send_play_message(ctx, game)

    async def send_play_message(self, ctx, game):
        living_players = [p for p in game.players if game.is_alive[p]]
        order_mentions = [f"<@{p_id}>" for p_id in game.desc_order]
        current_speaker_id = game.desc_order[game.current_desc_idx]

        embed = discord.Embed(
            title="🕵️ 誰是臥底 - 描述發言中",
            description=f"目前存活玩家 ({len(living_players)}人)：\n" + ", ".join(order_mentions) + f"\n\n👉 **當前輪到**：<@{current_speaker_id}> ({game.player_names[current_speaker_id]})",
            color=0xFEE75C
        )
        
        view = SpyGamePlayView(self.ctx if hasattr(self, 'ctx') else ctx, game, self)
        msg = await ctx.send(embed=embed, view=view)
        view.message = msg

    async def update_play_message(self, ctx, game, message, view):
        living_players = [p for p in game.players if game.is_alive[p]]
        order_mentions = [f"<@{p_id}>" for p_id in game.desc_order]
        current_speaker_id = game.desc_order[game.current_desc_idx]

        embed = discord.Embed(
            title="🕵️ 誰是臥底 - 描述發言中",
            description=f"目前存活玩家 ({len(living_players)}人)：\n" + ", ".join(order_mentions) + f"\n\n👉 **當前輪到**：<@{current_speaker_id}> ({game.player_names[current_speaker_id]})",
            color=0xFEE75C
        )
        try:
            await message.edit(embed=embed, view=view)
        except Exception as e:
            print(f"[Spy] Update play message failed: {e}")

    async def start_day_vote(self, ctx, game):
        game.state = "VOTING"
        living_players_mentions = [f"<@{p}>" for p in game.players if game.is_alive[p]]
        
        embed = discord.Embed(
            title="🗳️ 誰是臥底 - 投票放逐",
            description=f"請每位存活玩家在下方選單投下你的一票，將你懷疑是臥底的對象放逐！\n\n存活玩家：\n" + ", ".join(living_players_mentions),
            color=0xE67E22
        )
        
        view = SpyVoteView(ctx, game, self)
        msg = await ctx.send(embed=embed, view=view)
        view.message = msg

    async def resolve_day_vote(self, ctx, game):
        vote_counts = {}
        for voter, target in game.votes.items():
            if target != "skip":
                vote_counts[target] = vote_counts.get(target, 0) + 1
        
        game.votes.clear()

        if not vote_counts:
            await ctx.send("🗳️ 投票結果：本次投選無人得票，無人被放逐。")
            await self.check_win_conditions_and_continue(ctx, game)
            return

        max_votes = max(vote_counts.values())
        highest_voted = [k for k, v in vote_counts.items() if v == max_votes]

        detail_lines = []
        for target_id, count in vote_counts.items():
            detail_lines.append(f"• **{game.player_names[target_id]}**: {count} 票")
        await ctx.send("📊 **投票統計**：\n" + "\n".join(detail_lines))

        if len(highest_voted) > 1:
            await ctx.send("⚖️ 投票平手！本輪無人被放逐。")
            await self.check_win_conditions_and_continue(ctx, game)
            return

        executed_id = highest_voted[0]
        game.is_alive[executed_id] = False
        role = game.roles[executed_id]
        
        await ctx.send(f"⚖️ 放逐結果：**{game.player_names[executed_id]}** 被最高票放逐！他的身份是：**【{role}】**！")

        await self.check_win_conditions_and_continue(ctx, game)

    def check_game_over(self, game):
        spies = [p for p in game.players if game.is_alive[p] and game.roles[p] == "臥底"]
        civilians = [p for p in game.players if game.is_alive[p] and game.roles[p] == "平民"]
        
        if len(spies) == 0:
            return True, "civilian"
        if len(spies) >= len(civilians):
            return True, "spy"
        return False, None

    async def check_win_conditions_and_continue(self, ctx, game):
        ended, winner_faction = self.check_game_over(game)
        if ended:
            await self.end_spy_game(ctx, game, winner_faction)
            return

        # 遊戲繼續，重新開啟一輪描述描述
        await ctx.send("🔍 遊戲尚未結束，進入下一輪發言描述！")
        await self.start_description_round(ctx, game)

    async def end_spy_game(self, ctx, game, winner_faction):
        game.state = "ENDED"
        
        embed = discord.Embed(
            title="🏁 誰是臥底遊戲結束！",
            description=f"🎉 恭喜 **{'平民陣營' if winner_faction == 'civilian' else '臥底陣營'}** 獲得本局勝利！\n\n"
                        f"🔹 平民詞語為：**{game.civilian_word}**\n"
                        f"🔸 臥底詞語為：**{game.spy_word}**\n\n**玩家角色與詞語明細**：",
            color=0x43B581 if winner_faction == "civilian" else 0xF04747
        )
        
        for p_id in game.players:
            status = "❤️ 存活" if game.is_alive[p_id] else "💀 死亡"
            embed.add_field(
                name=f"{game.player_names[p_id]} ({status})",
                value=f"身份: **{game.roles[p_id]}** | 詞語: **{game.words[p_id]}**",
                inline=True
            )

        # 結算與發放虛擬貨幣與 EXP 獎勵
        reward_lines = []
        for p_id in game.players:
            user_info = db.get_user(p_id)
            if not user_info:
                continue

            is_spy = (game.roles[p_id] == "臥底")
            is_winner = (winner_faction == "spy" and is_spy) or (winner_faction == "civilian" and not is_spy)
            is_living = game.is_alive[p_id]

            if is_winner:
                funds_reward = 400
                exp_reward = 80
            else:
                funds_reward = 150
                exp_reward = 30

            # 存活且獲勝額外加成
            if is_winner and is_living:
                funds_reward += 150

            new_funds = user_info["funds"] + funds_reward
            new_exp = user_info["exp"] + exp_reward
            
            db.update_user(p_id, funds=new_funds, exp=new_exp)
            reward_lines.append(f"• <@{p_id}>: 獲得 `{funds_reward}` 元 / `{exp_reward}` EXP")

        if reward_lines:
            embed.add_field(
                name="💰 本局遊戲資金與 EXP 結算",
                value="\n".join(reward_lines),
                inline=False
            )
            
        await ctx.send(embed=embed)
        
        if game.guild_id in self.active_games:
            del self.active_games[game.guild_id]


async def setup(bot: commands.Bot):
    await bot.add_cog(Spy(bot))
