import discord
from discord.ext import commands
import random
from cogs import db

def compute_total(hand):
    flag = 0
    values = {'A':1,'2':2,'3':3,'4':4,'5':5,'6':6,'7':7,'8':8,'9':9,'10':10,'J':10,'Q':10,'K':10}
    result = 0
    for card in hand:
        rank = card[2:]
        result += values[rank]
        if rank == 'A':
            flag = 1
    if flag == 1:
        if result <= 11:
            result += 10
    return result

def deal_card(deck, hand):
    if not deck:
        return None
    card = deck.pop()
    hand.append(card)
    return card

def create_blackjack_embed(username, user_id, bet_amount, status_title, status_desc, color, show_actions=False, player_cards=None, dealer_cards=None):
    dealer_cards_str = ", ".join(dealer_cards) if dealer_cards else "無"
    player_cards_str = ", ".join(player_cards) if player_cards else "無"
    
    dealer_score = compute_total(dealer_cards) if dealer_cards else 0
    player_score = compute_total(player_cards) if player_cards else 0
    
    embed = discord.Embed(
        title="🃏 21 點 (Blackjack) 🃏",
        color=color
    )
    embed.set_author(name=username)
    
    embed.add_field(
        name="🤵 莊家的牌",
        value=f"🎴 `{dealer_cards_str}`\n🔢 點數: `{dealer_score}`",
        inline=True
    )
    embed.add_field(
        name=f"👤 {username} 的牌",
        value=f"🎴 `{player_cards_str}`\n🔢 點數: `{player_score}`",
        inline=True
    )
    
    embed.add_field(
        name="💵 下注金額",
        value=f"`{bet_amount}` 元",
        inline=False
    )
    
    embed.add_field(
        name=status_title,
        value=status_desc,
        inline=False
    )
    
    if show_actions:
        embed.set_footer(text="💡 請點擊下方按鈕進行加牌或停牌")
    else:
        embed.set_footer(text="🎮 遊戲結束")
        
    return embed


class BlackJackView(discord.ui.View):
    def __init__(self, bot, ctx, bet_val, player_hand, dealer_hand, deck):
        super().__init__(timeout=60.0)
        self.bot = bot
        self.ctx = ctx
        self.user_id = ctx.author.id
        self.username = ctx.author.display_name
        self.bet_val = bet_val
        self.player_hand = player_hand
        self.dealer_hand = dealer_hand
        self.deck = deck
        self.message = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("⚠️ 這不是您的遊戲！", ephemeral=True)
            return False
        return True

    def stop_game(self):
        for child in self.children:
            child.disabled = True

    async def on_timeout(self):
        self.stop_game()
        
        user_info = db.get_user(self.user_id)
        if user_info:
            funds = int(float(user_info["funds"])) - self.bet_val
            exp = int(float(user_info["exp"])) + 50
            db.update_user(self.user_id, funds=funds, exp=exp)
            
        embed = create_blackjack_embed(
            self.username, self.user_id, self.bet_val,
            "⏳ 遊戲已逾時結束 (判定玩家認輸)",
            f"💸 您賠了 `{self.bet_val}` 元！\n✨ 獲得 `+50` EXP",
            0xE74C3C,
            show_actions=False,
            player_cards=self.player_hand,
            dealer_cards=self.dealer_hand
        )
        if self.message:
            try:
                await self.message.edit(embed=embed, view=self)
            except Exception:
                pass

    @discord.ui.button(label="加牌 (Hit)", style=discord.ButtonStyle.success, emoji="🟢")
    async def hit_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        card = deal_card(self.deck, self.player_hand)
        if card is None:
            await interaction.response.send_message("沒有牌了!!", ephemeral=True)
            return

        player_score = compute_total(self.player_hand)
        
        if player_score > 21:
            self.stop_game()
            user_info = db.get_user(self.user_id)
            if user_info:
                funds = int(float(user_info["funds"])) - self.bet_val
                exp = int(float(user_info["exp"])) + 50
                db.update_user(self.user_id, funds=funds, exp=exp)
                
            embed = create_blackjack_embed(
                self.username, self.user_id, self.bet_val,
                "💥 爆掉，玩家輸了！",
                f"💸 您賠了 `{self.bet_val}` 元！\n✨ 獲得 `+50` EXP",
                0xE74C3C,
                show_actions=False,
                player_cards=self.player_hand,
                dealer_cards=self.dealer_hand
            )
            await interaction.response.edit_message(embed=embed, view=self)
            self.stop()
            
        elif len(self.player_hand) >= 5:
            self.stop_game()
            user_info = db.get_user(self.user_id)
            if user_info:
                funds = int(float(user_info["funds"])) + (2 * self.bet_val)
                exp = int(float(user_info["exp"])) + 100
                db.update_user(self.user_id, funds=funds, exp=exp)
                
            embed = create_blackjack_embed(
                self.username, self.user_id, self.bet_val,
                "🎉 玩家過五關，玩家贏了！",
                f"💰 您賺了 `{2 * self.bet_val}` 元！\n✨ 獲得 `+100` EXP",
                0x2ECC71,
                show_actions=False,
                player_cards=self.player_hand,
                dealer_cards=self.dealer_hand
            )
            await interaction.response.edit_message(embed=embed, view=self)
            self.stop()
            
        else:
            embed = create_blackjack_embed(
                self.username, self.user_id, self.bet_val,
                "🎮 進行中",
                "請點擊下方按鈕選擇加牌或停牌。",
                0x3498DB,
                show_actions=True,
                player_cards=self.player_hand,
                dealer_cards=self.dealer_hand
            )
            await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="停牌 (Stand)", style=discord.ButtonStyle.danger, emoji="🔴")
    async def stand_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stop_game()
        
        while compute_total(self.dealer_hand) < 17:
            card = deal_card(self.deck, self.dealer_hand)
            if card is None:
                await interaction.response.send_message("沒有牌了!!", ephemeral=True)
                return
                
            if compute_total(self.dealer_hand) > 21:
                user_info = db.get_user(self.user_id)
                if user_info:
                    funds = int(float(user_info["funds"])) + self.bet_val
                    exp = int(float(user_info["exp"])) + 100
                    db.update_user(self.user_id, funds=funds, exp=exp)
                    
                embed = create_blackjack_embed(
                    self.username, self.user_id, self.bet_val,
                    "🎉 爆掉，莊家輸了！",
                    f"💰 您賺了 `{self.bet_val}` 元！\n✨ 獲得 `+100` EXP",
                    0x2ECC71,
                    show_actions=False,
                    player_cards=self.player_hand,
                    dealer_cards=self.dealer_hand
                )
                await interaction.response.edit_message(embed=embed, view=self)
                self.stop()
                return

        house_total = compute_total(self.dealer_hand)
        player_total = compute_total(self.player_hand)
        
        user_info = db.get_user(self.user_id)
        if house_total > player_total:
            if user_info:
                funds = int(float(user_info["funds"])) - self.bet_val
                exp = int(float(user_info["exp"])) + 50
                db.update_user(self.user_id, funds=funds, exp=exp)
                
            embed = create_blackjack_embed(
                self.username, self.user_id, self.bet_val,
                "😢 莊家贏！",
                f"💸 您賠了 `{self.bet_val}` 元！\n✨ 獲得 `+50` EXP",
                0xE74C3C,
                show_actions=False,
                player_cards=self.player_hand,
                dealer_cards=self.dealer_hand
            )
        elif house_total == player_total:
            if user_info:
                exp = int(float(user_info["exp"])) + 100
                db.update_user(self.user_id, exp=exp)
                
            embed = create_blackjack_embed(
                self.username, self.user_id, self.bet_val,
                "🤝 平手！",
                "您沒有賠錢也沒有賺錢。\n✨ 獲得 `+100` EXP",
                0x95A5A6,
                show_actions=False,
                player_cards=self.player_hand,
                dealer_cards=self.dealer_hand
            )
        else:
            if user_info:
                funds = int(float(user_info["funds"])) + self.bet_val
                exp = int(float(user_info["exp"])) + 100
                db.update_user(self.user_id, funds=funds, exp=exp)
                
            embed = create_blackjack_embed(
                self.username, self.user_id, self.bet_val,
                "🎉 玩家贏！",
                f"💰 您賺了 `{self.bet_val}` 元！\n✨ 獲得 `+100` EXP",
                0x2ECC71,
                show_actions=False,
                player_cards=self.player_hand,
                dealer_cards=self.dealer_hand
            )
            
        await interaction.response.edit_message(embed=embed, view=self)
        self.stop()


class BlackJack(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name='blackjack', aliases=['bj'])
    async def blackjack(self, ctx: commands.Context, bet: str = ""):
        user_id = ctx.author.id
        username = ctx.author.display_name
        
        user_info = db.get_user(user_id)
        if not user_info:
            await ctx.send(f' <@{user_id}>, 您尚未註冊!\n請使用-login註冊')
            return
            
        if bet == "":
            await ctx.send(f' <@{user_id}>, 請輸入下注金!\n下注方式-bj <注金>')
            return
        
        try:
            bet_val = float(bet)
        except ValueError:
            await ctx.send(f' <@{user_id}>, 下注金必須是數字!\n下注方式-bj <注金>')
            return
            
        if bet_val <= 0:
            await ctx.send(f' <@{user_id}>, 下注金必需大於 0!\n下注方式-bj <注金>')
            return
            
        funds = float(user_info["funds"])
        if bet_val > funds:
            await ctx.send(f' <@{user_id}>, 您的存款不足!\n您的資金: {funds} 元')
            return

        suits = {'♣', '♠', '♦', '♥'}
        ranks = {'2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A'}
        deck = []
        for suit in suits:
            for rank in ranks:
                deck.append(suit + ' ' + rank)
        random.shuffle(deck)
        
        player_hand = []
        dealer_hand = []
        
        deal_card(deck, player_hand)
        deal_card(deck, dealer_hand)
        deal_card(deck, player_hand)
        deal_card(deck, dealer_hand)
        
        bet_amount = int(bet_val)

        if compute_total(player_hand) == 21:
            benefit = int(2.5 * bet_amount)
            new_funds = int(funds) + benefit
            new_exp = int(float(user_info["exp"])) + 100
            db.update_user(user_id, funds=new_funds, exp=new_exp)
            
            embed = create_blackjack_embed(
                username, user_id, bet_amount,
                "🎉 Black Jack!! 玩家獲勝",
                f"💰 您賺了 `{benefit}` 元！\n✨ 獲得 `+100` EXP",
                0xF1C40F,
                show_actions=False,
                player_cards=player_hand,
                dealer_cards=dealer_hand
            )
            await ctx.send(embed=embed)
            
        elif compute_total(dealer_hand) == 21:
            benefit = int(2.5 * bet_amount)
            new_funds = int(funds) - benefit
            new_exp = int(float(user_info["exp"])) + 50
            db.update_user(user_id, funds=new_funds, exp=new_exp)
            
            embed = create_blackjack_embed(
                username, user_id, bet_amount,
                "😢 Black Jack!! 莊家獲勝",
                f"💸 您賠了 `{benefit}` 元！\n✨ 獲得 `+50` EXP",
                0xE74C3C,
                show_actions=False,
                player_cards=player_hand,
                dealer_cards=dealer_hand
            )
            await ctx.send(embed=embed)
            
        else:
            embed = create_blackjack_embed(
                username, user_id, bet_amount,
                "🎮 進行中",
                "請點擊下方按鈕進行加牌 (Hit) 或停牌 (Stand)。",
                0x3498DB,
                show_actions=True,
                player_cards=player_hand,
                dealer_cards=dealer_hand
            )
            view = BlackJackView(self.bot, ctx, bet_amount, player_hand, dealer_hand, deck)
            message = await ctx.send(embed=embed, view=view)
            view.message = message

    @commands.command(name='hit')
    async def hit(self, ctx: commands.Context):
        await ctx.send(f"⚠️ <@{ctx.author.id}>, 21點已改為按鈕操作，請直接點擊遊戲訊息下方的 **加牌 (Hit)** 按鈕！")

    @commands.command(name='stop')
    async def stop(self, ctx: commands.Context):
        await ctx.send(f"⚠️ <@{ctx.author.id}>, 21點已改為按鈕操作，請直接點擊遊戲訊息下方的 **停牌 (Stand)** 按鈕！")

async def setup(bot: commands.Bot):
    await bot.add_cog(BlackJack(bot))