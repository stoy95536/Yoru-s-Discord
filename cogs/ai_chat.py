import os
import asyncio
import discord
from discord.ext import commands
import edge_tts
from google import genai
from google.genai import types

def get_ffmpeg_path():
    import shutil
    return os.getenv("FFMPEG_PATH") or shutil.which("ffmpeg") or "ffmpeg"

# 定義所有可用的語音音色
VOICES = {
    # 台灣音色 (推薦)
    "曉臻": "zh-TW-HsiaoChenNeural",  # 預設甜美台灣女聲
    "曉雨": "zh-TW-HsiaoYuNeural",    # 溫柔台灣女聲
    "雲哲": "zh-TW-YunJheNeural",     # 標準台灣男聲
    # 常用高質感音色
    "曉曉": "zh-CN-XiaoxiaoNeural",   # 溫暖知性女聲
    "小依": "zh-CN-XiaoyiNeural",     # 活潑聊天女聲
    "雲希": "zh-CN-YunxiNeural",      # 陽光活力男聲
    "雲夏": "zh-CN-YunxiaNeural",     # 可愛正太/童音男聲
    "雲健": "zh-CN-YunjianNeural",    # 溫柔大哥哥男聲
    "雲野": "zh-CN-YunyangNeural",    # 專業新聞男聲
    "曉北": "zh-CN-liaoning-XiaobeiNeural", # 搞笑東北腔女聲
    "陝西": "zh-CN-shaanxi-XiaoniNeural",   # 陝西腔女聲
}

class AiChat(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # 儲存每位使用者的偏好語音： user_id -> voice_name
        self.user_voices = {}
        # 初始化 Gemini API 客戶端
        api_key = os.getenv("GEMINI_API_KEY")
        if api_key and not api_key.startswith("your_"):
            self.client = genai.Client(api_key=api_key)
        else:
            self.client = None

    def get_client(self):
        # 每次使用時動態讀取，以防使用者在啟動後修改了 .env
        from dotenv import load_dotenv
        load_dotenv(override=True)
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key or api_key.strip() == "" or api_key.startswith("your_"):
            return None
        # 每次動態生成 Client 以確保能使用最新的金鑰
        self.client = genai.Client(api_key=api_key)
        return self.client

    @commands.command(name='setvoice', aliases=['設定語音', 'sv'])
    async def setvoice(self, ctx: commands.Context, name: str = None):
        """設定您專屬的 AI 說話音色"""
        if name is None:
            available_list = []
            for k, v in VOICES.items():
                gender = "女聲" if "Female" in v or "Xiaoxiao" in v or "Xiaoyi" in v or "Xiaobei" in v or "Xiaoni" in v or "Hsiao" in v else "男聲"
                # 排除一下 HsiaoChen 和 HsiaoYu 其實是女聲，而 YunJhe 是男聲的特殊判定
                if "Hsiao" in v:
                    gender = "女聲"
                elif "YunJhe" in v:
                    gender = "男聲"
                available_list.append(f"`{k}` ({gender})")
            
            available = ", ".join(available_list)
            
            await ctx.send(
                f"ℹ️ **目前可用的語音音色列表：**\n{available}\n\n"
                f"👉 **設定指令**：`-setvoice <音色名稱>`（例如：`-setvoice 雲哲`）\n"
                f"💡 目前您的設定為：**{self.user_voices.get(ctx.author.id, '曉臻')}**"
            )
            return

        if name not in VOICES:
            await ctx.send(f"❌ 找不到名為 `{name}` 的音色。請輸入 `-setvoice` 取得所有可用音色列表！")
            return

        self.user_voices[ctx.author.id] = name
        await ctx.send(f"✅ 成功將您專屬的對話音色設定為：**{name}**！")

    @commands.command(name='talk', aliases=['ai', '對話'])
    async def talk(self, ctx: commands.Context, *, message: str = None):
        """與 AI 機器人對話，並在語音頻道用語音（TTS）回覆"""
        if message is None:
            await ctx.send("💡 請輸入你想對我說的話，例如：`-talk 你今天過得好嗎？`")
            return

        client = self.get_client()
        if client is None:
            await ctx.send("❌ 系統未偵測到有效的 `GEMINI_API_KEY`。請在專案根目錄的 `.env` 檔案中填入正確的金鑰後重啟機器人。")
            return

        # 確保使用者在語音頻道內
        if ctx.author.voice is None or ctx.author.voice.channel is None:
            await ctx.send("❌ 您必須先進入一個語音頻道！")
            return

        target_channel = ctx.author.voice.channel
        voice_client = ctx.guild.voice_client

        # 連接或移動到使用者的語音頻道
        if voice_client is None:
            try:
                voice_client = await target_channel.connect(timeout=20.0, reconnect=True)
            except Exception as e:
                await ctx.send(f"❌ 無法連接到語音頻道: {e}")
                return
        elif voice_client.channel != target_channel:
            try:
                await voice_client.move_to(target_channel)
            except Exception as e:
                await ctx.send(f"❌ 無法移動到您的語音頻道: {e}")
                return

        # 發送「思考中」提示
        thinking_msg = await ctx.send("🤔 正在思考回覆並準備語音中...")

        # 定義暫存檔案路徑
        audio_source = f"./cogs/tts_{ctx.author.id}.mp3"
        
        # 如果有舊的暫存檔，先嘗試刪除
        if os.path.exists(audio_source):
            try:
                os.remove(audio_source)
            except Exception:
                pass

        try:
            # 1. 呼叫 Gemini API 取得回覆
            user_voice_name = self.user_voices.get(ctx.author.id, "曉臻")
            voice_code = VOICES.get(user_voice_name, "zh-TW-HsiaoChenNeural")
            
            # 根據性別稍微調整人格特質
            gender_hint = "少女" if "Neural" in voice_code and ("Hsiao" in voice_code or "Xiao" in voice_code) else "少年"
            if "YunJhe" in voice_code or "Yunxi" in voice_code or "Yunjian" in voice_code or "Yunyang" in voice_code:
                gender_hint = "少年"
            
            system_instruction = (
                f"你是一個親切、溫柔且俏皮的 Discord 機器人{gender_hint}伴侶。請使用繁體中文（台灣）回答。"
                "回答語氣要溫柔活潑，可以帶點撒嬌，並適度使用表情符號（如 😊、✨、💕）。"
                "你的回答會被轉換為語音在語音頻道中播放，因此內容請控制在 300 字以內。"
                "請務必提供「完整且語意表達完畢」的回答，結尾必須有適當的結束標點符號，絕對不能在句子中途斷掉或話沒說完。"
            )
            
            # 嘗試呼叫 API，加入自動重試與備用模型機制（避免 503 UNAVAILABLE 伺服器忙碌錯誤）
            models_to_try = ['gemini-3.5-flash', 'gemini-2.5-flash', 'gemini-1.5-flash']
            response = None
            last_error = None
            
            for model_name in models_to_try:
                for attempt in range(3):  # 每個模型嘗試最多 3 次
                    try:
                        response = client.models.generate_content(
                            model=model_name,
                            contents=message,
                            config=types.GenerateContentConfig(
                                system_instruction=system_instruction,
                                max_output_tokens=1000,
                                temperature=0.75
                            )
                        )
                        if response and response.text:
                            break
                    except Exception as e:
                        last_error = e
                        print(f"[AI Chat] 模型 {model_name} 嘗試 {attempt+1} 次失敗: {e}")
                        await asyncio.sleep(1) # 等待 1 秒後重試
                if response:
                    break

            if not response:
                raise last_error if last_error else Exception("無法取得 AI 回覆")
            
            reply_text = response.text.strip()
            
            # 移除表情符號，避免 TTS 唸出表情符號的中文/英文文字描述
            import re
            clean_text_for_tts = re.sub(r'[\u2600-\u27BF\uFE0F]|[\U0001F000-\U0001FAFF]', '', reply_text)
            
            # 2. 將回覆文字透過 edge-tts 轉換成語音
            os.makedirs("./cogs", exist_ok=True)
            communicate = edge_tts.Communicate(clean_text_for_tts, voice_code)
            await communicate.save(audio_source)

            # 3. 更新文字頻道的回覆 (標註使用的語音)
            await thinking_msg.edit(content=f"💬 **AI 回覆 (語音：{user_voice_name})：** {reply_text}")

            # 4. 播放語音
            if voice_client.is_playing():
                voice_client.stop()

            ffmpeg_path = get_ffmpeg_path()
            
            def after_playing(error):
                if error:
                    print(f"[AI Chat] 語音播放出錯: {error}")
                # 播放完畢後嘗試刪除臨時檔案
                try:
                    if os.path.exists(audio_source):
                        os.remove(audio_source)
                except Exception as e:
                    print(f"[AI Chat] 無法刪除語音暫存檔: {e}")

            voice_client.play(
                discord.FFmpegPCMAudio(executable=ffmpeg_path, source=audio_source),
                after=after_playing
            )

        except Exception as e:
            await thinking_msg.edit(content=f"❌ 對話發生錯誤: {e}")
            if os.path.exists(audio_source):
                try:
                    os.remove(audio_source)
                except Exception:
                    pass

async def setup(bot: commands.Bot):
    await bot.add_cog(AiChat(bot))
