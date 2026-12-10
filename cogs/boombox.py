import discord
from discord.ext import commands
import os
import requests
from bs4 import BeautifulSoup
import asyncio
import yt_dlp

def get_ffmpeg_path():
    import shutil
    return os.getenv("FFMPEG_PATH") or shutil.which("ffmpeg") or "ffmpeg"

class SelectionButton(discord.ui.Button):
    def __init__(self, label, index, style):
        super().__init__(label=label, style=style)
        self.index = index

    async def callback(self, interaction: discord.Interaction):
        # 僅限制發起指令的成員可以使用按鈕
        if interaction.user.id != self.view.ctx.author.id:
            await interaction.response.send_message("⚠️ 只有發起搜尋的人才能選擇歌曲！", ephemeral=True)
            return

        self.view.stop()

        # 停用所有按鈕元件
        for item in self.view.children:
            item.disabled = True

        if self.index == -1:
            await interaction.response.edit_message(content="❌ 已經取消搜尋。", embed=None, view=self.view)
            return

        entry = self.view.entries[self.index]
        selected_url = entry.get('url')
        selected_title = entry.get('title', '未知歌曲')

        await interaction.response.edit_message(content=f"✅ 已選擇播放：**{selected_title}**", embed=None, view=self.view)
        
        # 開始播放
        await self.view.boombox.play_song_by_url(self.view.ctx, selected_url, selected_title)


class SearchSelectionView(discord.ui.View):
    def __init__(self, ctx, entries, boombox_cog):
        super().__init__(timeout=30.0)
        self.ctx = ctx
        self.entries = entries[:5]
        self.boombox = boombox_cog
        self.message = None

        # 動態新增 1-5 選擇按鈕
        for i in range(len(self.entries)):
            self.add_item(SelectionButton(label=str(i + 1), index=i, style=discord.ButtonStyle.primary))
        
        # 取消按鈕
        self.add_item(SelectionButton(label="❌ 取消", index=-1, style=discord.ButtonStyle.danger))

    async def on_timeout(self):
        # 逾時停用所有按鈕
        for item in self.children:
            item.disabled = True
        try:
            await self.message.edit(content="⏳ 搜尋已逾時，請重新輸入指令。", embed=None, view=self)
        except Exception:
            pass


class Boombox(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # 佇列：guild_id -> list of URLs
        self.playing_queues = {}
        # 歌名清單：guild_id -> list of song names
        self.song_names = {}
        # 循環狀態：guild_id -> bool
        self.loop_states = {}
        # 啟動時清理所有殘留的 Song_*.mp3
        self.cleanup_all_leftover_files()

    def cleanup_all_leftover_files(self):
        import glob
        pattern = "./cogs/Song_*.mp3"
        for filepath in glob.glob(pattern):
            try:
                os.remove(filepath)
                print(f"[Boombox] 啟動清理殘留音檔: {filepath}")
            except Exception:
                pass

    def cleanup_old_files(self, guild_id, current_path=None):
        import glob
        pattern = f"./cogs/Song_{guild_id}_*.mp3"
        for filepath in glob.glob(pattern):
            if current_path and os.path.abspath(filepath) == os.path.abspath(current_path):
                continue
            try:
                os.remove(filepath)
                print(f"[Boombox] 成功清理舊音檔: {filepath}")
            except Exception:
                pass

    def get_ydl_opts(self, guild_id, unique_id):
        # 每個伺服器與每次點歌使用獨立隨機名稱，防止 Windows 檔案鎖定衝突
        import shutil
        ffmpeg_bin = get_ffmpeg_path()
        ffmpeg_dir = os.path.dirname(ffmpeg_bin) if os.path.dirname(ffmpeg_bin) else None
        
        node_bin = shutil.which("node")
        js_runtimes = {'node': {'path': node_bin}} if node_bin else {'node': {}}

        return {
            'outtmpl': f'./cogs/Song_{guild_id}_{unique_id}.%(ext)s',
            'ffmpeg_location': ffmpeg_dir,
            'format': 'worstaudio',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
            'quiet': True,
            'noplaylist': True,
            'js_runtimes': js_runtimes,
        }

    def endSong(self, guild_id, path):
        # 播放完後的步驟，進行前一首歌刪除，抓取一首清單內的歌進行播放
        loop_active = self.loop_states.get(guild_id, False)

        # 用 generator 安全取得該伺服器的 voice client
        voice = next((vc for vc in self.bot.voice_clients if vc.guild.id == guild_id), None)

        if loop_active:
            # 循環播放目前這首歌 (直接播放原有 path)
            if voice:
                ffmpeg_path = get_ffmpeg_path()
                voice.play(
                    discord.FFmpegPCMAudio(executable=ffmpeg_path, source=path, options='-vn -filter:a "volume=0.05"'),
                    after=lambda x: self.endSong(guild_id, path)
                )
        else:
            # 不循環，先刪除舊歌檔
            if os.path.exists(path):
                try:
                    os.remove(path)
                except Exception as e:
                    print(f"[Boombox] 無法刪除舊音檔: {e}")

            queue = self.playing_queues.get(guild_id, [])
            names = self.song_names.get(guild_id, [])
            current_playing_path = None

            if queue:
                if voice:
                    url = queue.pop(0)
                    if names:
                        names.pop(0)
                    
                    import uuid
                    next_unique_id = uuid.uuid4().hex[:8]
                    next_path = f"./cogs/Song_{guild_id}_{next_unique_id}.mp3"
                    ydl_opts = self.get_ydl_opts(guild_id, next_unique_id)
                    try:
                        # 下載下一首歌 (這是在音樂播放執行緒的回呼中，同步執行即可)
                        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                            ydl.download([url])
                        
                        ffmpeg_path = get_ffmpeg_path()
                        voice.play(
                            discord.FFmpegPCMAudio(executable=ffmpeg_path, source=next_path, options='-vn -filter:a "volume=0.05"'),
                            after=lambda x: self.endSong(guild_id, next_path)
                        )
                        current_playing_path = next_path
                    except Exception as e:
                        print(f"[Boombox] 下載或播放出錯: {e}")
            else:
                # 佇列空了，清空歌名
                if guild_id in self.song_names:
                    self.song_names[guild_id].clear()
            
            # 異步/同步清理其他舊檔案，傳入目前正在播放的檔案路徑以防止被刪除
            self.cleanup_old_files(guild_id, current_path=current_playing_path)

    @commands.command(name='loop', aliases=['lp'])
    async def loop(self, ctx):
        guild_id = ctx.guild.id
        self.loop_states[guild_id] = True
        await ctx.send("🔄 已經開啟單曲循環播放模式")

    async def play_song_by_url(self, ctx, url, title=None):
        if not ctx.message.author.voice:
            await ctx.send(f"{ctx.message.author.name} 沒有在語音頻道內")
            return
        
        channel = ctx.message.author.voice.channel
        voice_client = ctx.guild.voice_client

        if voice_client is None:
            voice_client = await channel.connect()
        elif voice_client.channel != channel:
            await ctx.send(f"{ctx.message.author.name} 機器人目前正在其他語音頻道被使用")
            return

        guild_id = ctx.guild.id
        self.playing_queues.setdefault(guild_id, [])
        self.song_names.setdefault(guild_id, [])

        if not title:
            # 解析歌名
            try:
                loop = asyncio.get_event_loop()
                web = await loop.run_in_executor(None, lambda: requests.get(url))
                soup = BeautifulSoup(web.text, 'html.parser')
                title = soup.title.text[:-10] if soup.title else "未知歌曲"
            except Exception:
                title = "網路影片"

        import uuid
        unique_id = uuid.uuid4().hex[:8]
        audio_path = f"./cogs/Song_{guild_id}_{unique_id}.mp3"

        if voice_client.is_playing() or voice_client.is_paused():
            # 已經在播放，將歌曲放入佇列
            self.playing_queues[guild_id].append(url)
            self.song_names[guild_id].append(title)
            await ctx.send(f"📥 已加入播放清單：**{title}**")
        else:
            # 目前沒在播放，立即下載並播放
            self.song_names[guild_id].append(title)
            await ctx.send(f"🎵 準備播放：**{title}**")

            # 清理以前該伺服器沒被鎖定/用完的舊檔案
            self.cleanup_old_files(guild_id)

            ydl_opts = self.get_ydl_opts(guild_id, unique_id)
            try:
                # 使用 run_in_executor 進行非阻塞下載，避免 Discord 機器人卡頓或斷線
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, lambda: yt_dlp.YoutubeDL(ydl_opts).download([url]))
                
                # 播放音樂
                ffmpeg_path = get_ffmpeg_path()
                voice_client.play(
                    discord.FFmpegPCMAudio(executable=ffmpeg_path, source=audio_path, options='-vn -filter:a "volume=0.05"'),
                    after=lambda x: self.endSong(guild_id, audio_path)
                )
            except Exception as e:
                await ctx.send(f"❌ 播放失敗: {e}")

    @commands.command(name='play', aliases=['p', '唱歌'])
    async def play(self, ctx, *, query: str = ""):
        if not query:
            await ctx.send("💡 請輸入要播放的 Youtube 網址，或輸入關鍵字搜尋，例如：`-play <網址>` 或 `-play <歌名>`")
            return

        if not ctx.message.author.voice:
            await ctx.send(f"{ctx.message.author.name} 沒有在語音頻道內")
            return

        # 檢查是否為網址
        from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
        is_url = False
        try:
            parsed_url = urlparse(query)
            if parsed_url.scheme in ["http", "https"] or "youtube.com" in query or "youtu.be" in query:
                is_url = True
        except Exception:
            pass

        guild_id = ctx.guild.id

        if is_url:
            # 自動清理 YouTube 播放清單與多餘參數，僅保留要播放的單曲 ID
            try:
                parsed_url = urlparse(query)
                if "youtube.com" in parsed_url.netloc:
                    if "watch" in parsed_url.path:
                        query_params = parse_qs(parsed_url.query)
                        video_id = query_params.get("v")
                        if video_id:
                            new_query = urlencode({"v": video_id[0]})
                            parsed_url = parsed_url._replace(query=new_query)
                            query = urlunparse(parsed_url)
                elif "youtu.be" in parsed_url.netloc:
                    video_id = parsed_url.path.strip("/")
                    if video_id:
                        query = f"https://www.youtube.com/watch?v={video_id}"
            except Exception as e:
                print(f"[Boombox] 網址解析清理失敗: {e}")

            await self.play_song_by_url(ctx, query)
        else:
            # 搜尋 YouTube 關鍵字
            await ctx.send(f"🔍 正在搜尋 YouTube：`{query}` ...")
            loop = asyncio.get_event_loop()
            ydl_opts = {
                'extract_flat': 'in_playlist',
                'skip_download': True,
                'quiet': True,
                'noplaylist': True,
                'js_runtimes': self.get_ydl_opts(guild_id, "search").get('js_runtimes', {}),
            }
            try:
                info = await loop.run_in_executor(None, lambda: yt_dlp.YoutubeDL(ydl_opts).extract_info(f"ytsearch5:{query}", download=False))
            except Exception as e:
                await ctx.send(f"❌ 搜尋失敗: {e}")
                return
            
            entries = info.get('entries', [])
            if not entries:
                await ctx.send(f"❌ 找不到與 `{query}` 相關的影片")
                return

            embed = discord.Embed(
                title="🔍 YouTube 搜尋結果",
                description="請點擊下方的按鈕選擇要播放的歌曲：",
                color=0x5865F2
            )
            for i, entry in enumerate(entries[:5]):
                title = entry.get('title', '未知歌曲')
                duration_sec = entry.get('duration')
                uploader = entry.get('uploader', '未知頻道')

                if duration_sec:
                    m, s = divmod(int(duration_sec), 60)
                    duration_str = f"{m:02d}:{s:02d}"
                else:
                    duration_str = "未知長度"

                embed.add_field(
                    name=f"{i+1}. {title[:60]}",
                    value=f"上傳者: {uploader} | 時長: {duration_str}",
                    inline=False
                )

            view = SearchSelectionView(ctx, entries, self)
            message = await ctx.send(embed=embed, view=view)
            view.message = message

    @commands.command()
    async def pause(self, ctx):
        voice = ctx.guild.voice_client
        if voice and voice.is_playing():
            voice.pause()
            await ctx.send("⏸️ 已暫停播放")
        else:
            await ctx.send("❌ 目前沒有音樂正在播放")

    @commands.command(name='resume')
    async def resume(self, ctx):
        voice = ctx.guild.voice_client
        if voice and voice.is_paused():
            voice.resume()
            await ctx.send("▶️ 已繼續播放")
        else:
            await ctx.send("❌ 音樂並未被暫停")

    @commands.command(name='queue', aliases=['q'])
    async def queue(self, ctx):
        guild_id = ctx.guild.id
        names = self.song_names.get(guild_id, [])
        if not names:
            await ctx.send("📭 目前播放清單是空的")
            return
        
        # 顯示正在播放與排隊中的歌曲
        current = names[0]
        upcoming = names[1:]
        
        msg = f"🎶 **目前正在播放**：{current}\n"
        if upcoming:
            msg += "**待播放清單**：\n"
            for i, name in enumerate(upcoming, 1):
                msg += f"{i}. {name}\n"
        
        await ctx.send(f"```{msg}```")

    @commands.command(name='skip')
    async def skip(self, ctx):
        guild_id = ctx.guild.id
        self.loop_states[guild_id] = False
        
        voice = ctx.guild.voice_client
        if voice and (voice.is_playing() or voice.is_paused()):
            # 這會停止目前播放，觸發 after 回呼並自動執行 endSong 播放下一首
            voice.stop() 
            await ctx.send("⏭️ 已跳過目前歌曲")
        else:
            await ctx.send("❌ 目前沒有音樂正在播放，無法跳過")

    @commands.command(name='clear')
    async def clear(self, ctx):
        guild_id = ctx.guild.id
        self.loop_states[guild_id] = False
        
        # 清空佇列
        if guild_id in self.playing_queues:
            self.playing_queues[guild_id].clear()
        if guild_id in self.song_names:
            self.song_names[guild_id].clear()

        voice = ctx.guild.voice_client
        if voice:
            voice.stop()
        
        # 清空佇列時，順便嘗試清理該伺服器所有非鎖定的暫存音樂檔
        self.cleanup_old_files(guild_id)
        
        await ctx.send("🗑️ 播放清單已清空，且已停止播放")

async def setup(bot: commands.Bot):
    await bot.add_cog(Boombox(bot))
