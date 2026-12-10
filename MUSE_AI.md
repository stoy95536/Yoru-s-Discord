# Muse AI 交接：Yoru's Discord

這個儲存庫只包含主 Discord 機器人。入口是 `bot.py`，啟動時會載入
`cogs/` 中的 15 個模組；指令前綴是 `-`。SKPORT 簽到機器人是另一個
獨立專案，不在此儲存庫中，也不需要一起執行。

## 執行方式

1. 使用 Python 3.13 以上版本。
2. 安裝 `requirements.txt`：`python -m pip install -r requirements.txt`。
3. 在 Muse AI 的秘密／環境變數設定中提供 `DISCORD_TOKEN`。AI 對話功能
   另外需要 `GEMINI_API_KEY`。不要把真實值寫進程式碼或 GitHub。
4. 安裝 FFmpeg 並使其可在 `PATH` 找到；也可設定 `FFMPEG_PATH` 為
   FFmpeg 執行檔的完整路徑，供音樂與語音功能使用。
5. 在儲存庫根目錄執行 `python bot.py`，並保持程序持續運行。

若 Muse AI 提供 `uv`，可用 `uv sync --frozen` 與 `uv run python bot.py`。
`pyproject.toml`、`uv.lock` 亦已保留。

Discord Developer Portal 需為機器人啟用相應的 privileged intents，
尤其是 Message Content，才能接收前綴指令。機器人須有加入語音頻道、
傳送訊息與使用指令所需的權限。

## 持久資料

`database.json` 記錄註冊、經濟等資料；`stock_portfolios.json` 記錄持股。
這兩個檔案會在執行時於工作目錄讀寫，已由 Git 忽略。請在 Muse AI
提供持久磁碟或備份這兩個檔案；若每次部署都清空工作目錄，使用者資料
也會清空。不要把目前本機的資料檔上傳到公開儲存庫。

## 目前驗證範圍

本機已檢查 Python 語法、安裝依賴的匯入，且 15 個 `cogs/` 模組可載入。
實際 Discord 連線、YouTube／FFmpeg 播放、Gemini 回答與即時股價需要
在部署環境中用有效憑證與網路逐項驗證。
