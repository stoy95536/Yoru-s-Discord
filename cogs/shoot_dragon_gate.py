import discord
from discord.ext import commands
import random
from cogs import db

class ShootDragonGate(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.deck = []
        self.player_hand = {}
        self.dealer_hand = {}
        self.self_funds = {}
        self.self_exp = {}
        self.benefit = {}
        self.bet = {}
        self.Moneypool = 0
        self.add_bet = {}

    def get_shuffled_deck(self): #初始化洗好的牌
        suits={'♣', '♠', '♦', '♥'}
        ranks={'2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A'}
        deck=[]
        #建立一副52張的撲克牌
        for suit in suits:
            for rank in ranks:
                deck.append(suit+' '+rank)
        random.shuffle(deck)
        self.deck = deck
    
    
    def deal_card(self,deck,participant):
    
        if len(deck) == 0:
            print("沒有牌了")
            return 0
        
        card=deck.pop()#取一張牌賦值給card，一般是最後一張
        participant.append(card)
        return card
    
    def Seting_Gate(self,houser):
        values={'A':1,'2':2,'3':3,'4':4,'5':5,'6':6,'7':7,'8':8,'9':9,'10':10,'J':11,'Q':12,'K':13}
        
        Gate1 = values[houser[0][2:]]
        Gate2 = values[houser[1][2:]]
        
        if Gate1==Gate2:
            return 3
        else:
            return 2

    
    def compute_benefit(self,id,houser,player,on_gate,choice=""):
        values={'A':1,'2':2,'3':3,'4':4,'5':5,'6':6,'7':7,'8':8,'9':9,'10':10,'J':11,'Q':12,'K':13}        
        Gate1 = values[houser[0][2:]]
        Gate2 = values[houser[1][2:]]
        ball = values[player[0][2:]]
        
        if on_gate == 3:
            if choice == '大':
                if Gate1 < ball:
                    return 1
                elif  ball < Gate1:
                    return 0
                else:
                    return 3
            elif choice == '小':
                if Gate1 > ball:
                    return 1
                elif  ball > Gate1:
                    return 0
                else:
                    return 3
        else:
            if min(Gate1,Gate2) < ball < max(Gate1,Gate2):
                return 1
            elif ball < min(Gate1, Gate2) or ball > max(Gate1, Gate2):
                return 0
            else:
                return 2
            

    def end_game(self, username):
        # Update Money pool in database
        self.Moneypool -= self.benefit[f"{username}"]
        db.set_dragon_gate_pool(self.Moneypool)
            
        final_funds = 0
        user_info = db.get_user(username)
        if user_info:
            final_funds = self.benefit[f"{username}"] + user_info["funds"]
            if self.benefit[f"{username}"] >= 0:
                exp = user_info["exp"] + 100
            else:
                exp = user_info["exp"] + 50
            db.update_user(username, funds=final_funds, exp=exp)
        
        del self.player_hand[f"{username}"] 
        del self.dealer_hand[f"{username}"] 
        del self.self_funds[f"{username}"]
        del self.benefit[f"{username}"]
        del self.bet[f"{username}"]
        if f"{username}" in self.add_bet:
            del self.add_bet[f"{username}"]
            
        return final_funds

    @commands.command(name='射龍門', aliases=['sdg'])
    async def shoot_dragon_gate(self, ctx: commands.Context, *args):
        id = ctx.message.author.id
        name = ctx.message.author.display_name
        import asyncio
        
        user_info = db.get_user(id)
        if not user_info:
            await ctx.send(f' ❌ <@{id}>，您尚未註冊！\n請使用 `-login` 註冊後再進行遊戲。')
            return
            
        self.self_funds[f'{id}'] = user_info["funds"]
        self.benefit[f'{id}']  = 0
        
        base_bet = 10
        if self.self_funds[f"{id}"] < base_bet:
            await ctx.send(f' ❌ <@{id}>，您的餘額不足以支付底金！\n您的資金：`{self.self_funds[f"{id}"]}` 元，需要至少 `{base_bet}` 元才能遊戲。')
            return
            
        self.Moneypool = db.get_dragon_gate_pool()
            
        self.get_shuffled_deck()
        self.bet[f'{id}'] = base_bet
        self.player_hand[f'{id}'] = []
        self.dealer_hand[f'{id}'] = []
        self.benefit[f'{id}'] = -self.bet[f'{id}']
        self.add_bet[f'{id}'] = 0
        
        for i in range(2):
            self.deal_card(self.deck, self.dealer_hand[f'{id}'])
            
        on_gate = self.Seting_Gate(self.dealer_hand[f'{id}'])
        gate_cards_str = ', '.join(self.dealer_hand[f'{id}'])
        
        # 可加注的上限為玩家現有資金扣除底金，或獎金池大小，取其小者
        max_allowed_bet = min(self.self_funds[f"{id}"] - base_bet, self.Moneypool)
        
        if on_gate == 3:
            embed = discord.Embed(
                title="🎯 射龍門 (Shoot Dragon Gate) - 雙邊門 🎯",
                description=f"**玩家**: <@{id}>\n"
                            f"**龍門對子**: `[ {gate_cards_str} ]`\n"
                            f"**獎金池**: `{self.Moneypool}` 元\n"
                            f"**可用餘額**: `{self.self_funds[f'{id}'] - base_bet}` 元 (已扣除底金 {base_bet} 元)\n\n"
                            f"⚠️ **對子情況**：請先輸入你的加注金額 (0 代表放棄，最高可加注 `{max_allowed_bet}` 元)。\n"
                            f"輸入金額後，將會讓你選擇要猜「大」還是「小」。\n"
                            f"*ps. 不加注 (輸入 0) 等於放棄此回合*",
                color=discord.Color.orange()
            )
            await ctx.send(embed=embed)

            def check_bet(m):
                if not (m.author == ctx.author and m.channel == ctx.channel):
                    return False
                if m.content == '0':
                    return True
                if m.content.isdigit():
                    val = int(m.content)
                    return 0 < val <= max_allowed_bet
                return False

            try:
                guess_msg = await self.bot.wait_for('message', check=check_bet, timeout=60.0)
            except asyncio.TimeoutError:
                self.end_game(id)
                await ctx.send(f'⏱️ <@{id}> 逾時未輸入加注金額，自動放棄此回合。扣除底金 {base_bet} 元。')
                return

            guess = int(guess_msg.content)
            if guess <= 0:
                self.end_game(id)
                await ctx.send(f'🚪 <@{id}> 選擇不加注，放棄此回合。扣除底金 {base_bet} 元。')
                return

            await ctx.send(f'⚖️ 您的加注金額為 `{guess}` 元，請輸入 `大` 或 `小`：')

            def check_big_small(m):
                return m.author == ctx.author and m.channel == ctx.channel and m.content in ['大', '小']

            try:
                choice_msg = await self.bot.wait_for('message', check=check_big_small, timeout=60.0)
            except asyncio.TimeoutError:
                # 逾時沒選大小，算做放棄，只扣底金
                self.benefit[f'{id}'] = -base_bet
                self.end_game(id)
                await ctx.send(f'⏱️ <@{id}> 逾時未選擇大或小，自動放棄此回合。只扣除底金 {base_bet} 元。')
                return

            choice = choice_msg.content
            player_card = self.deal_card(self.deck, self.player_hand[f'{id}'])
            self.add_bet[f'{id}'] = guess
            
            result = self.compute_benefit(id, self.dealer_hand[f'{id}'], self.player_hand[f'{id}'], on_gate, choice)
            
            if result == 1:
                self.benefit[f'{id}'] += self.add_bet[f'{id}']
                result_message = f"🎉 恭喜！你的牌為 `[ {player_card} ]`，成功射中龍門！贏得 `{self.add_bet[f'{id}']}` 元！"
            elif result == 3:
                self.benefit[f'{id}'] -= (3 * self.add_bet[f'{id}'])
                result_message = f"💥 慘！你的牌為 `[ {player_card} ]`，與龍門相撞（撞柱）！賠了三倍 `{3 * self.add_bet[f'{id}']}` 元！"
            else:
                self.benefit[f'{id}'] -= self.add_bet[f'{id}']
                result_message = f"😢 殘念！你的牌為 `[ {player_card} ]`，未入龍門！賠了 `{self.add_bet[f'{id}']}` 元！"
            
            final_funds = self.end_game(id)
            
            embed_result = discord.Embed(
                title="🎯 射龍門 (Shoot Dragon Gate) - 遊戲結果 🎯",
                description=f"**玩家**: <@{id}>\n\n"
                            f"**龍門對子**: `[ {gate_cards_str} ]`\n"
                            f"**你的牌**: `[ {player_card} ]` (選擇: `{choice}`)\n\n"
                            f"**加注金額**: `{guess}` 元 (底金 {base_bet} 元)\n"
                            f"**結果**: {result_message}\n"
                            f"**目前餘額**: `{final_funds}` 元",
                color=discord.Color.green() if result == 1 else discord.Color.red()
            )
            await ctx.send(embed=embed_result)
            
        else:
            embed = discord.Embed(
                title="🎯 射龍門 (Shoot Dragon Gate) 🎯",
                description=f"**玩家**: <@{id}>\n"
                            f"**龍門範圍**: `[ {gate_cards_str} ]`\n"
                            f"**獎金池**: `{self.Moneypool}` 元\n"
                            f"**可用餘額**: `{self.self_funds[f'{id}'] - base_bet}` 元 (已扣除底金 {base_bet} 元)\n\n"
                            f"👉 請直接輸入你的加注金額 (0 代表放棄，最高可加注 `{max_allowed_bet}` 元)。\n"
                            f"*ps. 不加注 (輸入 0) 等於放棄此回合*",
                color=discord.Color.blue()
            )
            await ctx.send(embed=embed)

            def check_bet(m):
                if not (m.author == ctx.author and m.channel == ctx.channel):
                    return False
                if m.content == '0':
                    return True
                if m.content.isdigit():
                    val = int(m.content)
                    return 0 < val <= max_allowed_bet
                return False

            try:
                guess_msg = await self.bot.wait_for('message', check=check_bet, timeout=60.0)
            except asyncio.TimeoutError:
                self.end_game(id)
                await ctx.send(f'⏱️ <@{id}> 逾時未輸入加注金額，自動放棄此回合。扣除底金 {base_bet} 元。')
                return

            guess = int(guess_msg.content)
            if guess <= 0:
                self.end_game(id)
                await ctx.send(f'🚪 <@{id}> 選擇不加注，放棄此回合。扣除底金 {base_bet} 元。')
                return

            player_card = self.deal_card(self.deck, self.player_hand[f'{id}'])
            self.add_bet[f'{id}'] = guess
            
            result = self.compute_benefit(id, self.dealer_hand[f'{id}'], self.player_hand[f'{id}'], on_gate)
            
            if result == 1:
                self.benefit[f'{id}'] += self.add_bet[f'{id}']
                result_message = f"🎉 恭喜！你的牌為 `[ {player_card} ]`，成功射中龍門！贏得 `{self.add_bet[f'{id}']}` 元！"
            elif result == 2:
                self.benefit[f'{id}'] -= (2 * self.add_bet[f'{id}'])
                result_message = f"💥 慘！你的牌為 `[ {player_card} ]`，與龍門相撞（撞柱）！賠了兩倍 `{2 * self.add_bet[f'{id}']}` 元！"
            else:
                self.benefit[f'{id}'] -= self.add_bet[f'{id}']
                result_message = f"😢 殘念！你的牌為 `[ {player_card} ]`，未入龍門！賠了 `{self.add_bet[f'{id}']}` 元！"
            
            final_funds = self.end_game(id)
            
            embed_result = discord.Embed(
                title="🎯 射龍門 (Shoot Dragon Gate) - 遊戲結果 🎯",
                description=f"**玩家**: <@{id}>\n\n"
                            f"**龍門範圍**: `[ {gate_cards_str} ]`\n"
                            f"**你的牌**: `[ {player_card} ]`\n\n"
                            f"**加注金額**: `{guess}` 元 (底金 {base_bet} 元)\n"
                            f"**結果**: {result_message}\n"
                            f"**目前餘額**: `{final_funds}` 元",
                color=discord.Color.green() if result == 1 else discord.Color.red()
            )
            await ctx.send(embed=embed_result)

async def setup(bot: commands.Bot):
    await bot.add_cog(ShootDragonGate(bot))