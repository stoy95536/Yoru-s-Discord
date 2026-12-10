import discord
from discord.ext import commands
import random
import asyncio
from cogs import db

class WerewolfGame:
    def __init__(self, guild_id, host_id):
        self.guild_id = guild_id
        self.host_id = host_id
        self.players = []  # 玩家 ID 列表
        self.player_names = {}  # ID -> 暱稱
        self.roles = {}  # ID -> 角色名稱
        self.is_alive = {}  # ID -> 是否存活 (bool)
        self.state = "JOINING"  # JOINING, NIGHT, DAY, ENDED
        self.night_actions = {
            "wolf_target": None,
            "seer_target": None,
            "witch_save": False,
            "witch_poison": None,
        }
        self.witch_has_save = True
        self.witch_has_poison = True
        self.votes = {}  # 投票：voter_id -> target_id 或 "skip"
        self.day_number = 1


class SelectionButton(discord.ui.Button):
    # This is a helper button for interaction views
    pass


class WolfTargetSelect(discord.ui.Select):
    def __init__(self, game, living_players):
        options = [
            discord.SelectOption(label=game.player_names[p_id], value=str(p_id))
            for p_id in living_players
        ]
        super().__init__(placeholder="選擇要襲擊的玩家...", options=options)
        self.game = game

    async def callback(self, interaction: discord.Interaction):
        target_id = int(self.values[0])
        self.game.night_actions["wolf_target"] = target_id
        await interaction.response.edit_message(content=f"🐺 你已選擇襲擊玩家：**{self.game.player_names[target_id]}**。", view=None)


class SeerTargetSelect(discord.ui.Select):
    def __init__(self, game, living_players, seer_id):
        options = [
            discord.SelectOption(label=game.player_names[p_id], value=str(p_id))
            for p_id in living_players if p_id != seer_id
        ]
        super().__init__(placeholder="選擇要驗明身份的玩家...", options=options)
        self.game = game
        self.seer_id = seer_id

    async def callback(self, interaction: discord.Interaction):
        target_id = int(self.values[0])
        self.game.night_actions["seer_target"] = target_id
        target_role = self.game.roles[target_id]
        faction = "【狼人陣營】" if target_role == "🐺狼人" else "【好人陣營】"
        await interaction.response.edit_message(
            content=f"🔮 驗人結果：玩家 **{self.game.player_names[target_id]}** 的陣營為 {faction}。", 
            view=None
        )


class WitchSaveButton(discord.ui.Button):
    def __init__(self, label, save_choice, game, witch_id):
        super().__init__(label=label, style=discord.ButtonStyle.success if save_choice else discord.ButtonStyle.secondary)
        self.save_choice = save_choice
        self.game = game
        self.witch_id = witch_id

    async def callback(self, interaction: discord.Interaction):
        if self.save_choice:
            self.game.night_actions["witch_save"] = True
            self.game.witch_has_save = False
            content = "🧪 你選擇使用解藥救人。"
        else:
            self.game.night_actions["witch_save"] = False
            content = "❌ 你選擇不使用解藥。"

        # 檢查是否還有毒藥可以調配
        if self.game.witch_has_poison:
            living_players = [p for p in self.game.players if self.game.is_alive[p]]
            view = discord.ui.View()
            view.add_item(WitchPoisonSelect(self.game, living_players, self.witch_id))
            await interaction.response.edit_message(
                content=content + "\n🧪 接著，請選擇是否要使用毒藥（限用一次）：",
                view=view
            )
        else:
            await interaction.response.edit_message(content=content + "\n✅ 你已完成今晚的行動。", view=None)


class WitchPoisonSelect(discord.ui.Select):
    def __init__(self, game, living_players, witch_id):
        options = [
            discord.SelectOption(label=game.player_names[p_id], value=str(p_id))
            for p_id in living_players if p_id != witch_id
        ]
        options.append(discord.SelectOption(label="❌ 不使用毒藥", value="none"))
        super().__init__(placeholder="選擇使用毒藥的目標...", options=options)
        self.game = game

    async def callback(self, interaction: discord.Interaction):
        val = self.values[0]
        if val == "none":
            self.game.night_actions["witch_poison"] = None
            content = "❌ 你選擇不使用毒藥。"
        else:
            target_id = int(val)
            self.game.night_actions["witch_poison"] = target_id
            self.game.witch_has_poison = False
            content = f"🧪 你選擇毒殺玩家：**{self.game.player_names[target_id]}**。"

        await interaction.response.edit_message(content=content + "\n✅ 你已完成今晚的行動。", view=None)


class WerewolfNightView(discord.ui.View):
    def __init__(self, ctx, game, cog):
        super().__init__(timeout=180.0)
        self.ctx = ctx
        self.game = game
        self.cog = cog
        self.message = None

    @discord.ui.button(label="🐺 狼人襲擊", style=discord.ButtonStyle.primary, custom_id="ww_night_wolf")
    async def wolf_action(self, interaction: discord.Interaction, button: discord.ui.Button):
        p_id = interaction.user.id
        if p_id not in self.game.players:
            await interaction.response.send_message("⚠️ 你不在這場遊戲中！", ephemeral=True)
            return
        if not self.game.is_alive[p_id]:
            await interaction.response.send_message("❌ 你已經死亡，無法行動！", ephemeral=True)
            return
        if self.game.roles[p_id] != "🐺狼人":
            await interaction.response.send_message("❌ 你不是狼人，今晚請閉眼！", ephemeral=True)
            return

        living_players = [p for p in self.game.players if self.game.is_alive[p]]
        view = discord.ui.View()
        view.add_item(WolfTargetSelect(self.game, living_players))
        
        wolves = [self.game.player_names[w] for w in self.game.players if self.game.roles[w] == "🐺狼人"]
        teammates = ", ".join(wolves)
        await interaction.response.send_message(
            content=f"🐺 你的狼人夥伴有：{teammates}\n請選擇今晚要襲擊的目標：",
            view=view,
            ephemeral=True
        )

    @discord.ui.button(label="🔮 預言家驗人", style=discord.ButtonStyle.primary, custom_id="ww_night_seer")
    async def seer_action(self, interaction: discord.Interaction, button: discord.ui.Button):
        p_id = interaction.user.id
        if p_id not in self.game.players:
            await interaction.response.send_message("⚠️ 你不在這場遊戲中！", ephemeral=True)
            return
        if not self.game.is_alive[p_id]:
            await interaction.response.send_message("❌ 你已經死亡，無法行動！", ephemeral=True)
            return
        if self.game.roles[p_id] != "🔮預言家":
            await interaction.response.send_message("❌ 你不是預言家，天黑請閉眼！", ephemeral=True)
            return

        living_players = [p for p in self.game.players if self.game.is_alive[p]]
        view = discord.ui.View()
        view.add_item(SeerTargetSelect(self.game, living_players, p_id))
        await interaction.response.send_message(
            content="🔮 請選擇今晚要驗明身份的目標：",
            view=view,
            ephemeral=True
        )

    @discord.ui.button(label="🧪 女巫調配", style=discord.ButtonStyle.primary, custom_id="ww_night_witch")
    async def witch_action(self, interaction: discord.Interaction, button: discord.ui.Button):
        p_id = interaction.user.id
        if p_id not in self.game.players:
            await interaction.response.send_message("⚠️ 你不在這場遊戲中！", ephemeral=True)
            return
        if not self.game.is_alive[p_id]:
            await interaction.response.send_message("❌ 你已經死亡，無法行動！", ephemeral=True)
            return
        if self.game.roles[p_id] != "🧪女巫":
            await interaction.response.send_message("❌ 你不是女巫，天黑請閉眼！", ephemeral=True)
            return

        # 女巫解藥與毒藥判定
        if self.game.witch_has_save:
            target = self.game.night_actions.get("wolf_target")
            target_name = self.game.player_names[target] if target else "無人被殺"
            view = discord.ui.View()
            view.add_item(WitchSaveButton(label="🧪 使用解藥", save_choice=True, game=self.game, witch_id=p_id))
            view.add_item(WitchSaveButton(label="❌ 不使用解藥", save_choice=False, game=self.game, witch_id=p_id))
            await interaction.response.send_message(
                content=f"🧪 昨晚被殺的人是：**{target_name}**。\n請選擇是否使用解藥（每場限用一次）：",
                view=view,
                ephemeral=True
            )
        elif self.game.witch_has_poison:
            living_players = [p for p in self.game.players if self.game.is_alive[p]]
            view = discord.ui.View()
            view.add_item(WitchPoisonSelect(self.game, living_players, p_id))
            await interaction.response.send_message(
                content="🧪 你已沒有解藥。請選擇是否使用毒藥（每場限用一次）：",
                view=view,
                ephemeral=True
            )
        else:
            await interaction.response.send_message("❌ 你的解藥與毒藥都已用盡，今晚無法行動！", ephemeral=True)

    @discord.ui.button(label="🔎 角色查詢", style=discord.ButtonStyle.secondary, custom_id="ww_night_query")
    async def query_role(self, interaction: discord.Interaction, button: discord.ui.Button):
        p_id = interaction.user.id
        if p_id not in self.game.players:
            await interaction.response.send_message("⚠️ 你不在這場遊戲中！", ephemeral=True)
            return
        await interaction.response.send_message(
            content=f"🔎 你的角色是：**{self.game.roles[p_id]}**\n狀態：{'❤️ 存活' if self.game.is_alive[p_id] else '💀 死亡'}",
            ephemeral=True
        )

    @discord.ui.button(label="🌅 進入白天", style=discord.ButtonStyle.success, custom_id="ww_night_resolve")
    async def resolve_night_action(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.game.host_id:
            await interaction.response.send_message("⚠️ 只有遊戲發起者（Host）才能推進時間！", ephemeral=True)
            return

        self.stop()
        
        for item in self.children:
            item.disabled = True
        try:
            await interaction.response.edit_message(view=self)
        except Exception:
            pass

        await self.cog.resolve_night(self.ctx, self.game)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        try:
            await self.message.edit(content="⏳ 夜間行動已逾時，大廳強制結束。", view=self)
        except Exception:
            pass


class WerewolfLobbyView(discord.ui.View):
    def __init__(self, ctx, game, cog):
        super().__init__(timeout=300.0)
        self.ctx = ctx
        self.game = game
        self.cog = cog
        self.message = None

    @discord.ui.button(label="➕ 加入遊戲", style=discord.ButtonStyle.success, custom_id="ww_lobby_join")
    async def join_game(self, interaction: discord.Interaction, button: discord.ui.Button):
        p_id = interaction.user.id
        
        user_info = db.get_user(p_id)
        if not user_info:
            await interaction.response.send_message("❌ 您尚未註冊！請在頻道使用 `-login` 註冊後再加入遊戲。", ephemeral=True)
            return

        if p_id in self.game.players:
            await interaction.response.send_message("⚠️ 您已經加入遊戲了！", ephemeral=True)
            return

        if len(self.game.players) >= 8:
            await interaction.response.send_message("❌ 遊戲人數已滿（上限 8 人）！", ephemeral=True)
            return

        self.game.players.append(p_id)
        self.game.player_names[p_id] = interaction.user.display_name
        
        await interaction.response.send_message("✅ 成功加入狼人殺遊戲！", ephemeral=True)
        await self.cog.update_lobby_message(self.ctx, self.game, self.message, self)

    @discord.ui.button(label="➖ 退出遊戲", style=discord.ButtonStyle.danger, custom_id="ww_lobby_leave")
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

    @discord.ui.button(label="🏁 開始遊戲", style=discord.ButtonStyle.primary, custom_id="ww_lobby_start")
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

        await self.cog.start_werewolf_game_session(self.ctx, self.game)

    @discord.ui.button(label="❌ 終止大廳", style=discord.ButtonStyle.secondary, custom_id="ww_lobby_cancel")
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


class VoteSelect(discord.ui.Select):
    def __init__(self, game, living_players):
        options = [
            discord.SelectOption(label=game.player_names[p_id], value=str(p_id))
            for p_id in living_players
        ]
        options.append(discord.SelectOption(label="💤 棄票", value="skip"))
        super().__init__(placeholder="選擇投票放逐目標...", options=options)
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


class ResolveVoteButton(discord.ui.Button):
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


class WerewolfVoteView(discord.ui.View):
    def __init__(self, ctx, game, cog):
        super().__init__(timeout=180.0)
        self.ctx = ctx
        self.game = game
        self.cog = cog
        self.message = None

        living_players = [p for p in game.players if game.is_alive[p]]
        self.add_item(VoteSelect(game, living_players))
        self.add_item(ResolveVoteButton(game, cog))

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        try:
            await self.message.edit(content="⏳ 投票時間逾時，大廳強制結束。", view=self)
        except Exception:
            pass


class HunterShootSelect(discord.ui.Select):
    def __init__(self, game, living_players, hunter_id):
        options = [
            discord.SelectOption(label=game.player_names[p_id], value=str(p_id))
            for p_id in living_players
        ]
        super().__init__(placeholder="射殺目標...", options=options)
        self.game = game
        self.hunter_id = hunter_id

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.hunter_id:
            await interaction.response.send_message("⚠️ 只有獵人才能發動此技能！", ephemeral=True)
            return

        target_id = int(self.values[0])
        self.game.is_alive[target_id] = False
        
        self.view.stop()
        
        for item in self.view.children:
            item.disabled = True
            
        await interaction.response.edit_message(content=f"💥 獵人扣動了扳機！開槍射殺了 **{self.game.player_names[target_id]}**！", view=self.view)
        await self.view.cog.check_win_conditions_and_continue(self.view.ctx, self.game)


class HunterShootView(discord.ui.View):
    def __init__(self, ctx, game, hunter_id, cog):
        super().__init__(timeout=30.0)
        self.ctx = ctx
        self.game = game
        self.hunter_id = hunter_id
        self.cog = cog
        self.message = None

        living_players = [p for p in game.players if game.is_alive[p]]
        self.add_item(HunterShootSelect(game, living_players, hunter_id))

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        try:
            await self.message.edit(content="⏳ 獵人未能及時開槍，技能失效！", view=self)
        except Exception:
            pass


class Werewolf(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.active_games = {}  # guild_id -> WerewolfGame

    @commands.command(name='werewolf', aliases=['ww', '狼人殺'])
    async def werewolf_cmd(self, ctx: commands.Context):
        guild_id = ctx.guild.id
        
        user_info = db.get_user(ctx.author.id)
        if not user_info:
            await ctx.send(f"❌ <@{ctx.author.id}>，您尚未註冊！\n請使用 `-login` 註冊後再發起遊戲。")
            return

        if guild_id in self.active_games:
            active_game = self.active_games[guild_id]
            if active_game.state != "ENDED":
                await ctx.send("⚠️ 此伺服器已經有一個正在進行中的狼人殺遊戲！")
                return
        
        game = WerewolfGame(guild_id, ctx.author.id)
        game.players.append(ctx.author.id)
        game.player_names[ctx.author.id] = ctx.author.display_name
        self.active_games[guild_id] = game

        embed = discord.Embed(
            title="🐺 狼人殺 (Werewolf) 遊戲大廳",
            description=f"主辦人：<@{ctx.author.id}>\n請點擊下方按鈕加入或退出大廳，並由主辦人開始遊戲。\n最低要求 4 人，上限 8 人。",
            color=0x7289DA
        )
        embed.add_field(
            name=f"👥 目前加入名單 (1/8)",
            value=f"1. <@{ctx.author.id}> ({ctx.author.display_name})",
            inline=False
        )

        view = WerewolfLobbyView(ctx, game, self)
        msg = await ctx.send(embed=embed, view=view)
        view.message = msg

    @commands.command(name='ww_stop', aliases=['wwstop', '狼人殺停止'])
    async def stop_werewolf_cmd(self, ctx: commands.Context):
        guild_id = ctx.guild.id
        if guild_id in self.active_games:
            game = self.active_games[guild_id]
            if ctx.author.id == game.host_id or ctx.author.guild_permissions.administrator:
                del self.active_games[guild_id]
                await ctx.send("🛑 狼人殺遊戲已被強制停止，並關閉該伺服器的遊戲大廳。")
            else:
                await ctx.send("❌ 只有遊戲發起者或管理員才能強制終止遊戲！")
        else:
            await ctx.send("❌ 目前沒有正在進行中的狼人殺遊戲。")

    async def update_lobby_message(self, ctx, game, message, view):
        embed = discord.Embed(
            title="🐺 狼人殺 (Werewolf) 遊戲大廳",
            description=f"主辦人：<@{game.host_id}>\n請點擊下方按鈕加入或退出大廳，並由主辦人開始遊戲。\n最低要求 4 人，上限 8 人。",
            color=0x7289DA
        )
        
        player_list = "\n".join([f"{idx+1}. <@{p_id}> ({game.player_names[p_id]})" for idx, p_id in enumerate(game.players)])
        if not player_list:
            player_list = "暫無玩家加入"
            
        embed.add_field(
            name=f"👥 目前加入名單 ({len(game.players)}/8)",
            value=player_list,
            inline=False
        )
        
        try:
            await message.edit(embed=embed, view=view)
        except Exception as e:
            print(f"[Werewolf] Update lobby message failed: {e}")

    async def start_werewolf_game_session(self, ctx, game):
        game.state = "NIGHT"
        num_players = len(game.players)
        
        if num_players == 4:
            roles_pool = ["🐺狼人", "🔮預言家", "🧪女巫", "🧑村民"]
        elif num_players == 5:
            roles_pool = ["🐺狼人", "🔮預言家", "🧪女巫", "🧑村民", "🧑村民"]
        elif num_players == 6:
            roles_pool = ["🐺狼人", "🐺狼人", "🔮預言家", "🧪女巫", "🧑村民", "🧑村民"]
        elif num_players == 7:
            roles_pool = ["🐺狼人", "🐺狼人", "🔮預言家", "🧪女巫", "🧑村民", "🧑村民", "🧑村民"]
        else:
            roles_pool = ["🐺狼人", "🐺狼人", "🔮預言家", "🧪女巫", "🏹獵人", "🧑村民", "🧑村民", "🧑村民"]
            
        random.shuffle(roles_pool)
        
        for idx, p_id in enumerate(game.players):
            game.roles[p_id] = roles_pool[idx]
            game.is_alive[p_id] = True
            
        await ctx.send("🔮 角色已分配完畢！每個人的角色皆已加密隱藏。請點擊白板下方的 `🔎 角色查詢` 按鈕查看您自己的身份。\n\n**現在天黑了，天黑請閉眼！**")
        
        game.day_number = 1
        embed = discord.Embed(
            title="🌌 第 1 晚天黑請閉眼",
            description="請各角色點擊下方按鈕，在暫時性訊息（Ephemeral）中完成今晚的行動。\n行動完成後，由 Host 點擊 `進入白天` 結算。",
            color=0x2F3136
        )
        
        view = WerewolfNightView(ctx, game, self)
        msg = await ctx.send(embed=embed, view=view)
        view.message = msg

    async def resolve_night(self, ctx, game):
        wolf_target = game.night_actions["wolf_target"]
        witch_save = game.night_actions["witch_save"]
        witch_poison = game.night_actions["witch_poison"]

        dead_players = []

        # 狼人襲擊判定
        wolf_killed = None
        if wolf_target:
            if witch_save:
                pass
            else:
                wolf_killed = wolf_target
                dead_players.append((wolf_killed, "wolf"))

        # 女巫毒藥判定
        if witch_poison:
            dead_players.append((witch_poison, "poison"))

        hunter_to_shoot = None
        death_announcements = []

        for p_id, reason in dead_players:
            game.is_alive[p_id] = False
            death_announcements.append(f"💀 **{game.player_names[p_id]}**")
            
            # 獵人開槍判定
            if game.roles[p_id] == "🏹獵人":
                if reason != "poison":
                    hunter_to_shoot = p_id

        game.state = "DAY"
        
        # 重置夜間行動快照
        game.night_actions = {
            "wolf_target": None,
            "seer_target": None,
            "witch_save": False,
            "witch_poison": None,
        }

        # 結算死亡前先檢查一次勝負
        ended, winner_faction = self.check_game_over(game)
        if ended:
            if death_announcements:
                await ctx.send(f"🌅 天亮了！昨晚有玩家遇害：\n" + "\n".join(death_announcements))
            else:
                await ctx.send("🌅 天亮了！昨晚是個平安夜，無人死亡。")
            await self.end_werewolf_game(ctx, game, winner_faction)
            return

        # 宣告昨晚死亡者
        if death_announcements:
            await ctx.send(f"🌅 天亮了！昨晚有玩家遇害：\n" + "\n".join(death_announcements))
        else:
            await ctx.send("🌅 天亮了！昨晚是個平安夜，無人死亡。")

        # 觸發獵人技能
        if hunter_to_shoot:
            await self.handle_hunter_death(ctx, game, hunter_to_shoot, "wolf")
            return

        await self.start_day_discussion_and_vote(ctx, game)

    async def handle_hunter_death(self, ctx, game, hunter_id, reason):
        if reason == "poison":
            await ctx.send(f"🏹 獵人 <@{hunter_id}> 被女巫毒殺，毒藥發作太快使其無法發動技能開槍！")
            await self.check_win_conditions_and_continue(ctx, game)
            return

        await ctx.send(f"🏹 獵人 <@{hunter_id}> 已經被襲擊死亡！他正在扣動扳機發動技能帶走一人（30秒限時）！")
        
        living_players = [p for p in game.players if game.is_alive[p]]
        if not living_players:
            await self.check_win_conditions_and_continue(ctx, game)
            return

        view = HunterShootView(ctx, game, hunter_id, self)
        msg = await ctx.send(f"<@{hunter_id}> 請選擇你要射殺的目標：", view=view)
        view.message = msg
        await view.wait()

    async def start_day_discussion_and_vote(self, ctx, game):
        game.state = "DAY"
        living_players_mentions = [f"<@{p}>" for p in game.players if game.is_alive[p]]
        
        embed = discord.Embed(
            title=f"☀️ 第 {game.day_number} 天白天",
            description=f"目前存活玩家 ({len(living_players_mentions)}人)：\n" + ", ".join(living_players_mentions) + "\n\n請大家開始發言討論，並點擊下方選單投下你的一票放逐可疑對象！",
            color=0xFEE75C
        )
        
        view = WerewolfVoteView(ctx, game, self)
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
            game.state = "NIGHT"
            await self.start_night(ctx, game)
            return

        max_votes = max(vote_counts.values())
        highest_voted = [k for k, v in vote_counts.items() if v == max_votes]

        detail_lines = []
        for target_id, count in vote_counts.items():
            detail_lines.append(f"• **{game.player_names[target_id]}**: {count} 票")
        await ctx.send("📊 **投票統計**：\n" + "\n".join(detail_lines))

        if len(highest_voted) > 1:
            await ctx.send("⚖️ 投票平手！本輪無人被放逐。")
            game.state = "NIGHT"
            await self.start_night(ctx, game)
            return

        executed_id = highest_voted[0]
        game.is_alive[executed_id] = False
        await ctx.send(f"⚖️ 投票結束！**{game.player_names[executed_id]}** 獲得最高票，被村民放逐！")

        game.state = "NIGHT"

        # 檢查被放逐者是否為獵人
        if game.roles[executed_id] == "🏹獵人":
            await self.handle_hunter_death(ctx, game, executed_id, "vote")
            return

        await self.check_win_conditions_and_continue(ctx, game)

    async def start_night(self, ctx, game):
        game.day_number += 1
        game.state = "NIGHT"
        
        embed = discord.Embed(
            title=f"🌌 第 {game.day_number} 晚天黑請閉眼",
            description="請各角色點擊下方按鈕，在暫時性訊息（Ephemeral）中完成今晚的行動。\n行動完成後，由 Host 點擊 `進入白天` 結算。",
            color=0x2F3136
        )
        
        view = WerewolfNightView(ctx, game, self)
        msg = await ctx.send(embed=embed, view=view)
        view.message = msg

    def check_game_over(self, game):
        wolves = [p for p in game.players if game.is_alive[p] and game.roles[p] == "🐺狼人"]
        goods = [p for p in game.players if game.is_alive[p] and game.roles[p] != "🐺狼人"]
        
        if len(wolves) == 0:
            return True, "good"
        if len(wolves) >= len(goods):
            return True, "wolf"
        return False, None

    async def check_win_conditions_and_continue(self, ctx, game):
        ended, winner_faction = self.check_game_over(game)
        if ended:
            await self.end_werewolf_game(ctx, game, winner_faction)
            return

        if game.state == "DAY":
            await self.start_day_discussion_and_vote(ctx, game)
        else:
            await self.start_night(ctx, game)

    async def end_werewolf_game(self, ctx, game, winner_faction):
        game.state = "ENDED"
        
        embed = discord.Embed(
            title="🏁 狼人殺遊戲結束！",
            description=f"🎉 恭喜 **{'好人陣營' if winner_faction == 'good' else '狼人陣營'}** 獲得本局勝利！\n\n**玩家角色明細**：",
            color=0x43B581 if winner_faction == "good" else 0xF04747
        )
        
        for p_id in game.players:
            status = "❤️ 存活" if game.is_alive[p_id] else "💀 死亡"
            embed.add_field(
                name=f"{game.player_names[p_id]} ({status})",
                value=f"角色: **{game.roles[p_id]}**",
                inline=True
            )

        # 結算與發放虛擬貨幣獎勵
        reward_lines = []
        for p_id in game.players:
            user_info = db.get_user(p_id)
            if not user_info:
                continue

            is_wolf = (game.roles[p_id] == "🐺狼人")
            is_winner = (winner_faction == "wolf" and is_wolf) or (winner_faction == "good" and not is_wolf)
            is_living = game.is_alive[p_id]

            if is_winner:
                funds_reward = 500 if winner_faction == "good" else 800
                exp_reward = 100 if winner_faction == "good" else 150
            else:
                funds_reward = 200
                exp_reward = 50

            # 存活且獲勝加成
            if is_winner and is_living:
                funds_reward += 200
                exp_reward += 50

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
    await bot.add_cog(Werewolf(bot))
