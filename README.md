# Muse × CosyVoice 3｜在 Windows 讓聊天回覆開口說話

在 Muse 的專用副聊天室打字，讓電腦用你選的音色朗讀回覆。第一句有音訊就能播放，下一句可以同時合成。適合想換掉 Koneko、保留文字聊天，或想試不同中文聲線的人。

**[自動聊天語氣與情緒強度](EMOTION.md)** · **[同音色比較 CosyVoice 3 和 IndexTTS-2.5](ENGINES.md)** · **[免錄音設計新聲線與 A/B 盲聽](DESIGN.md)** · **[用圖形介面切換音色與語速](VOICE.md)** · [安裝](#install) · [貼給 Muse 的設定](#muse) · [排錯](#fix)

> 這是非官方的 Windows 本機工具，沒有更動 Muse 內建通話、麥克風或其他聊天室。Muse 必須能在已連線的電腦建立文字檔。語音在本機生成，聊天本身仍經過 Muse。請先用不含個資的句子測試。

```text
Muse 副聊天室 → 每句一個 UTF-8 文字檔 → 本機 CosyVoice 3 或 IndexTTS-2.5 → Windows 預設喇叭
```

想從零做出新聲音？按 **設計新音色**，用本機 Qwen3-TTS 生成樣本，切換設計原音與 Muse 聊天效果，選好再存入音色庫。這是選用功能，已有 WAV 的人可以照常使用。

主視窗可切換聊天引擎。按 **引擎盲聽 A/B**，讓兩個引擎用相同參考音檔、台詞與語速各讀一次，聽完再揭曉引擎及速度。IndexTTS-2.5 需另備本機環境，短句可能一次送出整句。

CosyVoice 3 串流從**收到一個句子**開始。Muse 的思考、寫檔和權限確認會另外花時間。原型在 RTX 5070 Ti 16 GB 暖機後，第一句開始合成約 1.85 秒便送出音訊，2.40 秒合成完畢。這是一次測試，無法保證每次速度相同。

<a id="install"></a>
## 1. 安裝並試聽

**從前一版更新**　先關閉舊版，在專案目錄執行 `git pull --ff-only`，接著用執行接收器的 Python 安裝 `av==16.1.0`。使用本專案虛擬環境時，執行 `.\.venv\Scripts\python.exe -m pip install av==16.1.0`。原有單音色設定可以繼續使用。

先準備 Windows、Git、Python 3.12 x64（含 Tkinter 和 py 啟動器）、可執行 CUDA 12.8 版 PyTorch 的 NVIDIA 顯示卡與驅動，並預留模型及套件的下載空間。下列命令在 PowerShell 依序執行，任何一步失敗請先停下來看錯誤。

```powershell
git clone https://github.com/loin123-rgb/muse-cosyvoice3.git
Set-Location muse-cosyvoice3
git clone https://github.com/FunAudioLLM/CosyVoice.git engine
git -C engine checkout 06becc8476ae40d1cb9afe8143e7311e650a301c
git -C engine submodule update --init --recursive
py -3.12 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install --upgrade pip
& $python -m pip install torch==2.8.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cu128
& $python -m pip install -r requirements-win.txt
& $python -m pip check
& $python -X utf8 prepare.py
.\start.cmd
```

`prepare.py` 下載指定的 [Fun-CosyVoice3-0.5B-2512](https://huggingface.co/FunAudioLLM/Fun-CosyVoice3-0.5B-2512)，保留原始 YAML，另產生只供推論使用的設定。上游程式與模型的授權請見 [CosyVoice 專案](https://github.com/FunAudioLLM/CosyVoice) 和模型頁面。

等到「已就緒」再按 **試聽音色**，應該會聽到「早安，今天想先做什麼呢？」。以後雙擊 `start.cmd` 即可。保持視窗開啟，關閉後停止接收。

### 已有可用的 CosyVoice 3 環境

如果已經有相同版本的 CosyVoice，且根目錄有 `model/cosyvoice3.yaml`、`asset/zero_shot_prompt.wav` 和 `third_party/Matcha-TTS`，可以跳過重複下載。在本專案目錄執行下列命令，把範例路徑換成現有引擎位置。安裝套件那一行只需執行一次。

```powershell
$env:COSYVOICE_ROOT = "D:\Example\CosyVoice3"
& "$env:COSYVOICE_ROOT\.venv\Scripts\python.exe" -m pip install av==16.1.0 sounddevice opencc-python-reimplemented
& "$env:COSYVOICE_ROOT\.venv\Scripts\python.exe" -X utf8 .\bridge.py
```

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
4. 若原本有另一個語音接收程式，先關掉舊程式，避免搶讀檔案或重複播放。

**停止播放** 會略過目前與已排隊的語音。**暫停接收** 會先停止，再暫停讀檔。恢復後，三分鐘內的未讀台詞仍可能播放。這個工具不會自行監聽麥克風。

<a id="fix"></a>
## 3. 找出卡在哪一步

先在本專案目錄手動投遞一個測試檔，分辨是本機問題還是 Muse 沒送出文字。

```powershell
$stamp = Get-Date -Format yyyyMMddHHmmss
Set-Content -LiteralPath ".\inbox\mochi-$stamp-01.txt" -Encoding utf8 -Value "嗨，這是本機語音測試。"
Get-Content .\bridge-status.log -Tail 10
```

| 現象 | 先檢查 |
| --- | --- |
| 試聽也沒聲音 | 等暖機結束，確認 Windows 預設輸出、音量、參考音檔和終端機錯誤。 |
| 手動投遞有聲，Muse 沒聲 | 核對專用副聊天室、是否准許寫入、路徑和副檔名。若 Muse 只有雲端檔案功能，本方法無法自動接收。 |
| 檔案沒消失 | 檢查是否暫停、超過 180 秒、超過 4096 位元組或 600 字。請用新時間建立新檔。 |
| 接收很快但講話斷斷續續 | 關掉占用 GPU 的繪圖工作，請 Muse 先回兩句短句，對照紀錄中的排隊時間與合成時間。 |
| 聲音像朗讀、念錯字或語氣不合 | 依照 [音色指南](VOICE.md) 做同句對照。 |

**資料處理**　接收器只處理指定格式的台詞檔，讀取後就會刪除該檔，合成或播放失敗也不會自動復原。不要把其他文件放進 `inbox`。未讀或不合格式的檔案會留下。狀態紀錄只寫入時間、字數、耗時與錯誤類別。錄音、逐字稿、佇列及執行紀錄都應留在本機。
