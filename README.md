# Muse 語音工作室 · IndexTTS-2.5

在 Windows 上用 IndexTTS-2.5 朗讀 Muse 副聊天室送來的台詞。支援逐句接收、情緒強度、音色庫及調速。可自行匯入 WAV，或選裝 Qwen3-TTS 設計聲線。

[附加聲音｜小薛濤、元稹](附加聲音/README.md) · [聊天語氣](EMOTION.md) · [免錄音設計](DESIGN.md) · [匯入與調速](VOICE.md) · [讓 Muse 送出台詞](#muse)

這是非官方本機工具。Muse 必須能在已連線的電腦建立文字檔。語音在本機生成，聊天仍經過 Muse。短句通常合成完才開始播放，較長的內容可分段播放。等待時間包含 Muse 思考、寫檔及模型生成。

<a id="install"></a>
## 1. 安裝與更新

1. 準備 Windows、Git、Python 3.12 x64（含 Tkinter）及支援 CUDA、BF16 的 NVIDIA GPU。測試環境為 RTX 5070 Ti 16 GB，未測最低顯存。
2. 依 [IndexTTS 上游專案](https://github.com/index-tts/index-tts) 的授權與安裝說明，另備可離線合成中文的 2.5 版和完整模型快取。工作室會執行其 Python，請只選擇可信任的環境。根目錄需有以下檔案。

~~~text
.venv/Scripts/python.exe
indextts/infer_v2_5.py
checkpoints/config.yaml
checkpoints/gpt.pth
~~~

3. 在 PowerShell 執行以下命令。從舊版升級時先關閉工作室，在原專案執行 git pull --ff-only，再從建立 .studio 環境那行開始。保留 voices、voice.json、inbox 和本機設定檔。已設定過 IndexTTS 的使用者可沿用原路徑。

~~~powershell
git clone https://github.com/loin123-rgb/muse-cosyvoice3.git
Set-Location muse-cosyvoice3
py -3.12 -m venv .studio
.\.studio\Scripts\python.exe -m pip install -r requirements-win.txt
.\start.cmd
~~~

4. 工作室預設尋找 index-runtime。若提示找不到模型，按 **選擇 IndexTTS 資料夾**，選上面準備好的根目錄，確認後重開。程式會在啟動時載入模型。
5. 選取有使用權的 WAV 或設計新音色，試聽後按 **儲存並套用**。首次使用必須先存入音色才能接收聊天。逐字稿選填。預設使用自動語氣，強度 65%。

<a id="muse"></a>
## 2. 讓 Muse 逐句送出台詞

1. 開啟工作室，等候「接收中」。將 **聊天語氣** 選為 **自動**，強度先用 65%。強度為 0 時會關閉情緒。
2. 按 **複製 Muse 指令**，貼進要使用語音的 Muse 副聊天室並送出。指令已填入這台電腦的收件匣路徑。舊聊天室也要送一次新版規則。請勿將含有私人路徑的指令公開。
3. 試著說「請用兩句話，先恭喜我完成工作，再輕聲提醒我休息，兩句用不同情緒和強度。」若 Muse 要求寫入權限，先確認是目前的收件匣和本次台詞檔。
4. 聊天室應只顯示回覆。工作室的「本句」會顯示實際合成語氣與百分比。可在 bridge-status.log 查看兩次「語氣」及「播放結束」。每次生成結果可能不同。
5. 日後直接在同一間副聊天室打字即可。其他聊天室需要分別設定。若 Muse 忘記規則，可再貼一次。避免多間同時送出語音。

工作室只處理最近 180 秒內的指定格式檔案，讀取成功後會移除台詞檔。Muse 負責根據對話前文選擇語氣，本機只收到各句台詞與標記。詳見 [語氣格式與優先順序](EMOTION.md)。

<a id="muse-prompt"></a>
### 可直接複製的副聊天室指令與兩句測試

這段指令已包含兩句測試，可以取代上方第 2、3 步。貼到 Muse 副聊天室前，請將「小鹿」換成你的角色名稱，並確認收件匣路徑與工作室「複製 Muse 指令」提供的路徑一致。範例沿用舊資料夾名稱，實際朗讀引擎為 IndexTTS-2.5。

~~~text
小鹿，只更新這個副聊天室的語音約定。現在本機用 IndexTTS-2.5，保留原先 D:\AI-tools\CosyVoice3\inbox 的寫檔方式。從這次起，請依聊天上下文自行決定你每句話的情緒及強度，每句一想好就用已連線的 Windows 檔案工具建立一個 UTF-8 純文字檔，檔名 mochi-YYYYMMDDHHmmss-01.txt，使用新時間，下一句 -02.txt，勿覆蓋舊檔。檔案內容是 [語氣:強度]台詞，可用自然、開心、驚喜、溫柔、撒嬌、害羞、委屈、難過、生氣、耳語，強度用 0 至 100 整數，例如 [溫柔:40]我在這裡。聊天室只顯示台詞，不顯示標記，也不放其他人的話、私密資料或程式碼進檔案。不要用內建語音，不執行程式，不改其他聊天室。這次測試只說兩句，第一句恭喜我完成工作，第二句輕聲提醒我休息，各自選不同情緒和強度，請實際寫兩個檔。
~~~

## 排錯

- 沒有聲音時，先檢查是否顯示接收中、Windows 預設播放裝置及 bridge-status.log。暫停時不接收新台詞，停止播放會略過待播句子。
- 找不到模型時，先在 IndexTTS 自己的環境確認能離線生成，再重新選擇路徑。
- 模型、使用者音色、環境路徑和聊天檔都不包含在儲存庫內。請勿提交本機資料。
