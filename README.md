# Muse 語音工作室 · IndexTTS-2.5

在 Windows 上用 IndexTTS-2.5 朗讀 Muse 副聊天室送來的台詞。支援逐句接收、情緒強度、音色庫及調速。可自行匯入 WAV，或選裝 Qwen3-TTS 設計聲線。

[聊天語氣](EMOTION.md) · [免錄音設計](DESIGN.md) · [匯入與調速](VOICE.md) · [讓 Muse 送出台詞](#muse)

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

在專案目錄另開 PowerShell，執行 `(Resolve-Path .\inbox).Path`，複製顯示的完整路徑。**inbox 在本專案底下**，即使共用舊引擎也一樣。

在 Muse 開一個新副聊天室，將下方的 `<INBOX>` 換成剛才的路徑後送出。

```text
只在這個副聊天室使用本機語音，其他聊天和全域設定維持原樣。
請使用已連線 Windows 電腦的檔案工具，只在 <INBOX> 建立檔案。
第一次只建立 probe.txt，內容為 READY，回報是否寫入成功。
從下一次回覆開始，每想好一句要說的話就立刻寫一個 UTF-8 純文字檔。
檔名使用 mochi-YYYYMMDDHHmmss-01.txt，時間改為本輪實際年月日時分秒，
同一輪後續句子依序用 -02、-03。只用半形數字、連字號及指定字首，避免重複檔名。
每檔只放一句自己的自然口語，建議 10 至 40 字，不要放我的問題、私密資料、網址或程式碼。
聊天室照常顯示相同文字，不用內建語音、Koneko 或語音附件。
無法寫入時請直接告訴我，不要執行其他程式或改權限。
```

1. Muse 若顯示寫入要求，先確認路徑和檔名，再選「允許此任務」。不必開放永久權限。
2. 在 PowerShell 執行 `Get-Content .\inbox\probe.txt`。看到 `READY` 代表檔案寫入成功，這一步不會發聲。
3. 在同一聊天室輸入「請用兩句短句跟我打招呼。」檢查接收計數與播放聲音。每次新任務可能要再允許寫入。
4. 若有另一個接收程式，請先關閉，避免搶讀檔案。接收器只處理最近 180 秒內、檔名符合規則的檔案，讀取成功後會移除該台詞檔。

## 排錯

- 沒有聲音時，先檢查是否顯示接收中、Windows 預設播放裝置及 bridge-status.log。暫停時不接收新台詞，停止播放會略過待播句子。
- 找不到模型時，先在 IndexTTS 自己的環境確認能離線生成，再重新選擇路徑。
- 模型、使用者音色、環境路徑和聊天檔都不包含在儲存庫內。請勿提交本機資料。
