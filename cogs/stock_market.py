import discord
from discord.ext import commands
import yfinance as yf
import matplotlib
matplotlib.use('Agg')  # Non-interactive backend to prevent GUI display issues
import matplotlib.pyplot as plt
import os
import json
from datetime import datetime
from cogs import db

class StockMarket(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._stock_name_cache = {}

    def get_stock_chinese_name(self, ticker_symbol: str) -> str:
        if ticker_symbol in self._stock_name_cache:
            return self._stock_name_cache[ticker_symbol]
            
        import urllib.request
        import json
        import ssl
        
        name = ticker_symbol.split('.')[0]
        try:
            url = f"https://query2.finance.yahoo.com/v1/finance/search?q={ticker_symbol}&quotesCount=1&lang=zh-Hant-TW&region=TW"
            context = ssl._create_unverified_context()
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, context=context, timeout=2.0) as response:
                data = json.loads(response.read().decode('utf-8'))
                quotes = data.get("quotes", [])
                if quotes:
                    name = quotes[0].get("longname") or quotes[0].get("shortname") or name
        except Exception:
            pass
            
        self._stock_name_cache[ticker_symbol] = name
        return name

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

    def get_user_funds(self, user_id):
        user_info = db.get_user(user_id)
        if user_info:
            return user_info["funds"]
        return None

    def update_user_funds(self, user_id, amount_change):
        user_info = db.get_user(user_id)
        if user_info:
            new_funds = user_info["funds"] + amount_change
            if new_funds >= 0:
                db.update_user(user_id, funds=new_funds)
                return True
        return False

    def load_portfolios(self):
        if os.path.exists('stock_portfolios.json'):
            try:
                with open('stock_portfolios.json', 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                return {}
        return {}

    def save_portfolios(self, data):
        with open('stock_portfolios.json', 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)

    def get_ticker_symbol(self, symbol: str) -> str:
        symbol = symbol.strip().upper()
        if symbol.isdigit():
            # Taiwan Stock
            tw_symbol = f"{symbol}.TW"
            two_symbol = f"{symbol}.TWO"
            try:
                ticker = yf.Ticker(tw_symbol)
                hist = ticker.history(period="1d")
                if not hist.empty:
                    return tw_symbol
            except:
                pass
            return two_symbol
        return symbol

    @commands.command(name='stock', aliases=['股價', '查詢股票'])
    async def stock(self, ctx: commands.Context, *symbols: str):
        if not symbols:
            await ctx.send("請輸入股票代號！\n例如：`-stock 2330` 或 `-stock 2330 2317`")
            return

        wait_msg = await ctx.send("🔍 正在獲取股市資料與生成趨勢圖，請稍候...")

        plt.figure(figsize=(10, 5))
        has_data = False
        embed_desc = ""

        for sym in symbols:
            ticker_symbol = self.get_ticker_symbol(sym)
            try:
                ticker = yf.Ticker(ticker_symbol)
                hist = ticker.history(period="1mo")
                if hist.empty:
                    embed_desc += f"❌ **{sym}**：找不到此股票數據。\n"
                    continue

                current_price = round(float(hist['Close'].iloc[-1]), 2)
                prev_close = round(float(hist['Close'].iloc[-2]), 2) if len(hist) > 1 else current_price
                price_change = round(current_price - prev_close, 2)
                change_percent = round((price_change / prev_close) * 100, 2)

                if price_change > 0:
                    change_str = f"🔴 +{price_change} (+{change_percent}%)"
                elif price_change < 0:
                    change_str = f"🟢 {price_change} ({change_percent}%)"
                else:
                    change_str = f"⚪ 0.00 (0.00%)"

                chinese_name = self.get_stock_chinese_name(ticker_symbol)
                embed_desc += f"📈 **{sym} {chinese_name}** ({ticker_symbol})：`${current_price}` | {change_str}\n"

                # Plot settings
                if len(symbols) == 1:
                    plt.plot(hist.index, hist['Close'], marker='o', color='#1f77b4', linewidth=2, label=sym)
                    plt.title(f"{sym} ({ticker_symbol}) 1-Month Trend")
                else:
                    # Normalize to 100% to fit on one chart
                    normalized_close = (hist['Close'] / hist['Close'].iloc[0]) * 100
                    plt.plot(hist.index, normalized_close, label=f"{sym} (normalized)")
                    plt.title("Multiple Stocks 1-Month Trend (Normalized to 100%)")

                has_data = True
            except Exception as e:
                embed_desc += f"❌ **{sym}**：查詢時出錯 ({str(e)})。\n"

        if not has_data:
            await wait_msg.delete()
            await ctx.send("❌ 抱歉，未能成功取得任何股票的資料。")
            plt.close()
            return

        plt.xlabel("Date")
        plt.ylabel("Normalized Value (%)" if len(symbols) > 1 else "Price")
        plt.grid(True, linestyle='--', alpha=0.5)
        plt.legend()
        plt.gcf().autofmt_xdate()

        filename = f"temp_stock_{ctx.message.id}.png"
        plt.savefig(filename, bbox_inches='tight', dpi=150)
        plt.close()

        file = discord.File(filename, filename="stock_trend.png")
        embed = discord.Embed(
            title="📈 股市即時行情與趨勢圖 📈",
            description=embed_desc,
            color=discord.Color.blue()
        )
        embed.set_image(url="attachment://stock_trend.png")

        await wait_msg.delete()
        await ctx.send(file=file, embed=embed)

        if os.path.exists(filename):
            os.remove(filename)

    @commands.command(name='buy', aliases=['買入', '買股票'])
    async def buy(self, ctx: commands.Context, symbol: str = "", shares: str = ""):
        id = ctx.author.id
        name = ctx.author.display_name

        user_data = self.check_register(id)
        if not user_data:
            await ctx.send(f' <@{id}>, 您尚未註冊!\n請使用-login註冊')
            return

        if symbol == "" or shares == "":
            await ctx.send("用法：`-buy <代號> <股數>`\n例如：`-buy 2330 10`")
            return

        if not shares.isdigit():
            await ctx.send("股數必須是正整數！")
            return

        shares_count = int(shares)
        if shares_count <= 0:
            await ctx.send("購買股數必須大於 0！")
            return

        wait_msg = await ctx.send("⏳ 正在取得即時價格，請稍候...")

        ticker_symbol = self.get_ticker_symbol(symbol)
        try:
            ticker = yf.Ticker(ticker_symbol)
            hist = ticker.history(period="1d")
            if hist.empty:
                await wait_msg.delete()
                await ctx.send(f"❌ 找不到股票代號 **{symbol}**！")
                return
            current_price = round(float(hist['Close'].iloc[-1]), 2)
        except Exception as e:
            await wait_msg.delete()
            await ctx.send(f"❌ 無法取得股價數據：{str(e)}")
            return

        total_cost = int(current_price * shares_count)
        funds = self.get_user_funds(id)

        if total_cost > funds:
            await wait_msg.delete()
            await ctx.send(f"❌ 您的資金不足！\n本筆交易需要：`{total_cost}` 元\n您目前剩餘：`{funds}` 元")
            return

        # Deduct money
        self.update_user_funds(id, -total_cost)

        # Update portfolio
        portfolios = self.load_portfolios()
        user_id_str = str(id)
        if user_id_str not in portfolios:
            portfolios[user_id_str] = {'holdings': {}}

        holdings = portfolios[user_id_str]['holdings']
        if ticker_symbol not in holdings:
            holdings[ticker_symbol] = {
                'shares': shares_count,
                'buy_price': current_price
            }
        else:
            old_shares = holdings[ticker_symbol]['shares']
            old_price = holdings[ticker_symbol]['buy_price']
            new_shares = old_shares + shares_count
            new_price = round(((old_shares * old_price) + (shares_count * current_price)) / new_shares, 2)
            holdings[ticker_symbol] = {
                'shares': new_shares,
                'buy_price': new_price
            }

        self.save_portfolios(portfolios)
        await wait_msg.delete()

        chinese_name = self.get_stock_chinese_name(ticker_symbol)
        await ctx.send(
            f"✅ **購買成功！**\n"
            f"以均價 `${current_price}` 買入 `{shares_count}` 股 **{symbol.upper()} {chinese_name}** ({ticker_symbol})\n"
            f"共花費 `{total_cost}` 元，餘額 `{funds - total_cost}` 元。"
        )

    @commands.command(name='sell', aliases=['賣出', '賣股票'])
    async def sell(self, ctx: commands.Context, symbol: str = "", shares: str = ""):
        id = ctx.author.id
        name = ctx.author.display_name

        user_data = self.check_register(id)
        if not user_data:
            await ctx.send(f' <@{id}>, 您尚未註冊!\n請使用-login註冊')
            return

        if symbol == "" or shares == "":
            await ctx.send("用法：`-sell <代號> <股數>`\n例如：`-sell 2330 5`")
            return

        if not shares.isdigit():
            await ctx.send("股數必須是正整數！")
            return

        shares_count = int(shares)
        if shares_count <= 0:
            await ctx.send("賣出股數必須大於 0！")
            return

        portfolios = self.load_portfolios()
        user_id_str = str(id)
        holdings = portfolios.get(user_id_str, {}).get('holdings', {})
        ticker_symbol = self.get_ticker_symbol(symbol)

        # Check if holding exists
        if ticker_symbol not in holdings or holdings[ticker_symbol]['shares'] < shares_count:
            owned = holdings.get(ticker_symbol, {}).get('shares', 0)
            await ctx.send(f"❌ 您的持股不足！\n您持有的 **{symbol.upper()}** 股數為: `{owned}` 股")
            return

        wait_msg = await ctx.send("⏳ 正在取得即時價格，請稍候...")

        try:
            ticker = yf.Ticker(ticker_symbol)
            hist = ticker.history(period="1d")
            current_price = round(float(hist['Close'].iloc[-1]), 2)
        except Exception as e:
            await wait_msg.delete()
            await ctx.send(f"❌ 無法取得即時股價：{str(e)}")
            return

        total_revenue = int(current_price * shares_count)
        
        # Add funds
        self.update_user_funds(id, total_revenue)

        # Update holdings
        holdings[ticker_symbol]['shares'] -= shares_count
        if holdings[ticker_symbol]['shares'] <= 0:
            del holdings[ticker_symbol]

        self.save_portfolios(portfolios)
        funds = self.get_user_funds(id)
        await wait_msg.delete()

        chinese_name = self.get_stock_chinese_name(ticker_symbol)
        await ctx.send(
            f"✅ **賣出成功！**\n"
            f"以均價 `${current_price}` 賣出 `{shares_count}` 股 **{symbol.upper()} {chinese_name}** ({ticker_symbol})\n"
            f"獲得金額 `{total_revenue}` 元，目前剩餘現金 `{funds}` 元。"
        )

    @commands.command(name='portfolio', aliases=['持股', 'pf', '股票持股'])
    async def portfolio(self, ctx: commands.Context):
        id = ctx.author.id
        name = ctx.author.display_name

        user_data = self.check_register(id)
        if not user_data:
            await ctx.send(f' <@{id}>, 您尚未註冊!\n請使用-login註冊')
            return

        funds = user_data['funds']
        portfolios = self.load_portfolios()
        user_id_str = str(id)
        user_portfolio = portfolios.get(user_id_str, {})
        holdings = user_portfolio.get('holdings', {})

        if not holdings:
            await ctx.send(f"💼 <@{id}>, 您目前沒有持有任何股票。\n可用現金餘額: `{funds}` 元。")
            return

        wait_msg = await ctx.send("⏳ 正在估算您的持股資產市值...")

        embed = discord.Embed(
            title=f"💼 {name} 的虛擬股票投資組合 💼",
            color=discord.Color.green()
        )

        total_stock_value = 0
        total_cost = 0
        holdings_desc = ""

        for sym, h_data in holdings.items():
            shares = h_data['shares']
            buy_price = h_data['buy_price']
            
            try:
                ticker = yf.Ticker(sym)
                hist = ticker.history(period="1d")
                current_price = round(float(hist['Close'].iloc[-1]), 2)
            except:
                current_price = buy_price
                
            cost = buy_price * shares
            current_value = current_price * shares
            profit_loss = current_value - cost
            roi = (profit_loss / cost) * 100 if cost > 0 else 0
            
            total_stock_value += current_value
            total_cost += cost
            
            pl_sign = "+" if profit_loss > 0 else ""
            pl_color = "🔴" if profit_loss > 0 else ("🟢" if profit_loss < 0 else "⚪")
            
            chinese_name = self.get_stock_chinese_name(sym)
            holdings_desc += (
                f"📈 **{sym.split('.')[0]} {chinese_name}** ({sym})\n"
                f"持股數: `{shares}` | 均價: `{buy_price}` | 現價: `{current_price}`\n"
                f"現值: `{int(current_value)}` 元 | 損益: {pl_color} `{pl_sign}{int(profit_loss)}` 元 ({pl_sign}{roi:.2f}%)\n\n"
            )

        total_pl = total_stock_value - total_cost
        total_roi = (total_pl / total_cost) * 100 if total_cost > 0 else 0
        pl_sign = "+" if total_pl > 0 else ""
        pl_color = "🔴" if total_pl > 0 else ("🟢" if total_pl < 0 else "⚪")

        embed.description = (
            f"💵 **可用現金**: `{funds}` 元\n"
            f"📊 **股票現值**: `{int(total_stock_value)}` 元\n"
            f"💰 **總資產估值**: `{int(funds + total_stock_value)}` 元\n"
            f"📈 **整體損益**: {pl_color} `{pl_sign}{int(total_pl)}` 元 ({pl_sign}{total_roi:.2f}%)\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
            f"{holdings_desc}"
        )

        await wait_msg.delete()
        await ctx.send(embed=embed)

    @commands.command(name='stock_rank', aliases=['股神榜', '股票排行'])
    async def stock_rank(self, ctx: commands.Context):
        wait_msg = await ctx.send("⏳ 正在統計全服資產排行榜...")

        portfolios = self.load_portfolios()
        unique_tickers = set()
        for u_data in portfolios.values():
            for sym in u_data.get('holdings', {}).keys():
                unique_tickers.add(sym)
                
        ticker_prices = {}
        for sym in unique_tickers:
            try:
                ticker = yf.Ticker(sym)
                hist = ticker.history(period="1d")
                ticker_prices[sym] = round(float(hist['Close'].iloc[-1]), 2)
            except:
                ticker_prices[sym] = 0.0

        all_users = db.get_all_users()
            
        leaderboard = []
        for uid, user_info in all_users.items():
            username = user_info["display_name"]
            cash = user_info["funds"]
            
            stock_value = 0
            user_portfolio = portfolios.get(uid, {})
            holdings = user_portfolio.get('holdings', {})
            for sym, h_data in holdings.items():
                shares = h_data['shares']
                price = ticker_prices.get(sym, h_data['buy_price'])
                stock_value += price * shares
                
            total_assets = cash + stock_value
            leaderboard.append({
                'id': uid,
                'name': username,
                'cash': cash,
                'stock_value': int(stock_value),
                'total_assets': int(total_assets)
            })
                
        leaderboard.sort(key=lambda x: x['total_assets'], reverse=True)
        
        embed = discord.Embed(
            title="🏆 全服虛擬股神排行榜 🏆",
            color=discord.Color.gold()
        )
        desc = ""
        for idx, player in enumerate(leaderboard[:10], 1):
            medal = "🥇" if idx == 1 else ("🥈" if idx == 2 else ("🥉" if idx == 3 else f"#{idx}"))
            desc += (
                f"{medal} **{player['name']}**\n"
                f"總資產: `{player['total_assets']}` 元 (現金: `{player['cash']}` | 股票: `{player['stock_value']}`)\n\n"
            )
        embed.description = desc
        
        await wait_msg.delete()
        await ctx.send(embed=embed)

async def setup(bot):
    await bot.add_cog(StockMarket(bot))
