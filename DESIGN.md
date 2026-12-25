# 用 Qwen3-TTS 設計聲音，再交給 Muse 朗讀

[回主頁](README.md) · [匯入 WAV、語速與音色庫](VOICE.md)

**想聽同一個音色在兩個引擎的差別？** 選好一版後按 [引擎盲聽 A/B](ENGINES.md)。雙音色盲聽則用來挑選 Qwen 樣本。

不用提供任何錄音。Qwen3-TTS VoiceDesign 依描述製作一段聲音樣本，目前選定的聊天引擎參考這段聲音，朗讀 Muse 的新回覆。設計時會載入額外模型，生成完畢便釋放。正常聊天不需要再次載入 Qwen。

## 第一次試聽

1. 在 Muse 語音工作室按 **設計新音色**。如果上方顯示「尚未設定模型」，先完成下方的環境設定。
2. 從「微笑日常」開始。保留設計台詞，按 **生成一版**。若想比較兩個版本，按 **雙音色盲聽**。等待生成完成，這段時間主視窗仍可接收聊天，但兩個模型共用 GPU 可能影響速度。
3. 按 **聽設計原音** 聽 Qwen 生成的樣本。接著把「聊天台詞」改成一個新句子，例如「外面好像下雨了，你有帶傘嗎？」再按 **聽 Muse 效果**。這會直接用目前的聊天引擎試讀，不會把測試訊息送到 Muse。
4. 盲聽時，先選 A 或 B，再按同一個試聽按鈕。兩版使用相同設計台詞，一版採用目前的甜美度和氣音，另一版調整兩項強度，順序隨機。按「揭曉設定」可查看各版實際使用的提示強度。每次生成也有隨機差異，這個比較適合選聲音，無法單獨測量某個參數的效果。
5. 選定版本並取名，按 **存入音色庫並套用**。程式會複製所選音高的 WAV 並帶入設計台詞，下一句新收到的 Muse 回覆就會用這個聲音。初始語速是 1.00×，可回主視窗調整再儲存。若想保留舊聲線，請用不同名稱。
6. 若要切回原本的聲音，在主視窗選舊音色，按「儲存並套用」。

每輪生成會取代試聽區的候選版本。先儲存喜歡的版本再開始下一輪。關閉整個工作室會清除尚未儲存的暫存樣本。音色庫保留實際音檔和逐字稿，不保證以相同文字重新生成能得到相同聲音。

## 怎麼調

| 控制項 | 作用與限制 |
| --- | --- |
| 風格起點 | 午後電台、微笑日常、晚安耳語、週末旅伴、深夜書房。選擇後可再修改聲線描述。 |
| 聲線描述 | 自訂成年聲線、口音與說話習慣，例如「成年女聲，台灣國語，中低音，句尾輕輕收住」。 |
| 情緒 | 自然、開心、溫柔、害羞、沉穩、期待、俏皮、難過。作用在設計樣本，聊天時不會自動辨識每句情緒。 |
| 甜美度、氣音 | 各五段。由文字提示引導 Qwen，強度是相對描述，沒有精確百分比。 |
| 音高 | −4 到 +4 半音。以原始樣本重新取樣並用 atempo 補償時長，試聽與存檔時生效，不用重新生成。建議先試 ±1 半音。大幅移調可能改變共鳴感。 |
| 設計台詞 | 12–55 字，生成後自動當作逐字稿。若聽到錯字、漏念，請換簡單句子重新生成。 |
| 聊天台詞 | 1–110 字，專門試聽聊天引擎的新句。建議每版都用同一句，讓比較容易些。 |

除了音高，改動設計參數後請重新生成。未重新生成時，儲存的仍是已選取的舊樣本。參考音檔固定，但聊天引擎重說新台詞時，韻律與音高可能不同。

## Windows 安裝（選用）

請先依 [主程式安裝說明](README.md#install) 裝好工作室。若原本已能在本機執行 Qwen3-TTS，按「選擇 Qwen 資料夾」，選擇同時包含下列兩個位置的可信任根目錄。程式會執行其中的 Python。

    .venv/Scripts/python.exe
    models/VoiceDesign-1.7B/config.json

需要完整模型與 speech_tokenizer 子目錄，只有 CustomVoice 或 Base 無法使用。路徑記在本機 design.local.json。請勿分享此檔案。

### 從零安裝設計引擎

兩個引擎使用不同版本的 Transformers，請分開安裝。以下 PowerShell 範例適用於 Python 3.12 和支援 CUDA 12.8 的 NVIDIA 環境。請在主程式專案根目錄執行。

~~~powershell
py -3.12 -m venv .qwen-runtime.venv
$q = ".qwen-runtime.venvScriptspython.exe"
& $q -m pip install --upgrade pip
& $q -m pip install torch==2.8.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cu128
& $q -m pip install qwen-tts==0.1.1 soundfile "huggingface-hub<1"
& $q -m pip check
& $q -c "from huggingface_hub import snapshot_download; snapshot_download('Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign', local_dir='qwen-runtime/models/VoiceDesign-1.7B')"
~~~

開啟工作室後會預設尋找 qwen-runtime。已指定其他路徑時可重選。若使用舊版 CosyVoice 環境，也請在主程式的 Python 安裝 soxr 及 av==16.1.0。

### 排錯

- 模型找不到時，選擇包含 .venv 和 models 的上一層資料夾，別直接選模型檔。
- 顯存不足時先關掉其他繪圖或語音生成工作。每次按生成都會啟動一次 Qwen 程序，等候時間包含載入成本。五分鐘後會逾時。
- 試聽沿用工作室的播放佇列。若有很多舊台詞，可先按停止播放，再試聽。按停止播放不會中止設計引擎的生成工作。
- 不想安裝 Qwen 時，原本的 WAV 匯入與朗讀可單獨使用。

[Qwen3-TTS 專案與授權](https://github.com/QwenLM/Qwen3-TTS) · [VoiceDesign 模型卡](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign)
