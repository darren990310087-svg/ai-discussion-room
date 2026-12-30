<p align="center"><img src="docs/icon.png" width="128" alt="AI協作討論室的圖示"></p>
<h1 align="center">AI協作討論室</h1>
<p align="center">讓 Claude、ChatGPT、Gemini、Grok、Mistral、GitHub Copilot 一起討論你的問題，<br>互相挑錯，談攏了再給你答案。</p>
<p align="center"><img src="https://img.shields.io/badge/version-1.02-blue" alt="版本 1.02"> <img src="https://img.shields.io/badge/status-beta%203-orange" alt="狀態：Beta 3 測試版"></p>
<p align="center"><a href="../../releases/tag/v1.02-beta.3"><b>下載 1.02 Beta 3 版</b></a>　Windows 10／11（64 位元）</p>

> **Beta 3 測試版**：功能大致完成，但還在測試，可能有錯誤，之後也可能會改。遇到問題請到 [Issues](../../issues) 回報。

> **全 AI 編寫聲明**：這個專案的程式碼、畫面、圖示和說明文件，全部由 AI 編寫。作者負責提出需求、決定方向和試用。程式可能還有沒發現的錯誤，請自行評估後再使用。

![主畫面](docs/home.png)

## 這是什麼

只問一個 AI，它答錯了你也不容易發現。這個 App 會把同一個問題交給好幾個 AI，讓它們各自回答、互相反駁，最後整理成一份答案。沒談攏的地方也會列出來，不會假裝大家都同意。

討論完可以接著請它們寫程式、做簡報或畫圖。

![討論畫面](docs/talk.png)
<p align="center"><sub>畫面裡的內容是示範資料</sub></p>

## 功能

| 功能 | 說明 |
|---|---|
| **一起討論** | 選 2～6 個 AI，可以各自指定身份，例如軟體架構師、資安審查員、魔鬼代言人 |
| **先問清楚** | 題目不夠清楚時，AI 會先問你，也可以略過 |
| **寫程式** | 一個 AI 寫，其他 AI 審查並要求修正，不滿意可以一鍵還原 |
| **做文件** | 產生可以編輯的 PowerPoint、Word、Excel，能指定要做幾頁 |
| **畫圖** | 每個 AI 各畫一張，不看是誰畫的，投票選出最好的 |
| **途中插話** | 討論到一半可以補充文字、檔案或整個資料夾 |
| **手機接著用** | Android 手機掃 QR 碼配對，在外面也能連回家裡的電腦 |

## 優點

- **不用買 API 金鑰**：用你原本的 AI 帳號登入就能用，算在你自己的方案額度裡。
- **會互相挑錯**：不是把答案排在一起給你看，而是真的來回反駁，直到談攏或到你設的上限。
- **依據會核對**：AI 附上的來源，由程式去找原文比對，對不上的會標示出來。
- **額度看得到、管得住**：每個 AI 剩多少額度都會顯示，也能分別設定最多用多少。
- **做得出成品**：從討論一路做到程式、簡報、文件和圖片，不用換工具。
- **資料留在你的電腦**：紀錄存在本機，問題和檔案只會送給你選的 AI。

## 跟類似的專案比

| 專案 | 它的做法 | 跟這個 App 比，不足的地方 |
|---|---|---|
| [LLM Council](https://github.com/karpathy/llm-council) | 多個 AI 各自回答，互相評分後，由一個 AI 整理 | 要申請 OpenRouter 金鑰並儲值，還要自己用指令安裝。只互評一次，不會來回反駁。作者說明不會再維護 |
| [Cherry Studio](https://github.com/CherryHQ/cherry-studio) | 在同一個視窗使用很多家的模型，並比較回答 | 雲端模型主要靠自己設定 API 金鑰。說明裡沒有讓 AI 互相反駁、達成共識的流程 |
| [ChatHub](https://github.com/chathub-dev/chathub) | 瀏覽器外掛，同時問多個 AI，把回答並排 | 誰對誰錯要自己比。說明裡沒有共同寫程式、審查或做簡報的功能 |
| [ChatDev](https://github.com/OpenBMB/ChatDev)、[MetaGPT](https://github.com/FoundationAgents/MetaGPT) | 讓多個 AI 扮演不同職位，合作寫軟體 | 要先裝 Python 和 Node.js，再設定 API 金鑰，比較適合會寫程式的人 |
| [council](https://github.com/seeARMS/council) | 同時問 Codex、Claude、Gemini，再合併成一個答案 | 只有指令，沒有視窗畫面。只支援三家，也不會來回討論 |
| [Conclave](https://github.com/adndvlp/conclave) | 多個 AI 辯論後再寫程式，做法跟這個 App 最接近 | 以寫程式為主。作者標明是實驗專案，會有錯誤，不建議正式使用 |

<sub>依各專案 2026 年 12 月的官方說明整理，之後可能會改變。它們也有這個 App 沒有的優點，例如 Cherry Studio 支援 Mac 和 Linux。</sub>

## 開始使用

1. 到[下載頁](../../releases/tag/v1.02-beta.3)下載「安裝程式」並打開。不想安裝就下載「免安裝版」，解壓縮後直接執行。
2. 在 AI 的卡片上按「安裝並登入」，用你自己的帳號登入。討論至少要 2 個 AI。
3. 輸入問題，按「開始」。

安裝時如果出現「Windows 已保護您的電腦」，是因為程式沒有買數位簽章。先用下載頁的 `SHA256.txt` 確認檔案沒被改過，再按「其他資訊」→「仍要執行」。

## 使用前要知道

- 電腦版只支援 Windows，手機版只支援 Android 11 以上，而且要連回開著的電腦才能用。
- 同時用好幾個 AI，花的時間和額度會比只問一個多。
- Grok 和 Mistral 的回應比較慢，有時會逾時。
- 全部的 AI 都答錯時，討論也不一定抓得出來。重要的事請再自己查證。

## 安全

- 登入由各家 AI 的官方工具處理，App 不會看到你的密碼。
- AI 只能修改你選的資料夾，不能在你的電腦執行指令。
- 寫程式前會自動備份文字檔（超過 2 MB 的檔案除外）。
- `.env`、金鑰檔這類可能有密碼的檔案，不會給 AI 看內容。

## 程式分布

| 語言 | 比重 | 用在哪裡 |
|---|---:|---|
| Python | 83.2% | 討論流程、呼叫 AI、做文件，還有測試 |
| JavaScript | 9.4% | 畫面上的按鈕和內容 |
| Java | 2.2% | Android 手機版 |
| CSS | 2.0% | 畫面外觀 |
| PowerShell | 1.3% | 打包和安裝 |
| HTML | 1.2% | 畫面結構 |
| Rust | 0.6% | Windows 視窗 |

| 資料夾 | 比重 | 內容 |
|---|---:|---|
| `app` | 60.0% | 電腦版主程式 |
| `tests` | 35.9% | 68 個自動測試，全部通過才會打包 |
| `phone` | 2.4% | Android 手機版 |
| `tools`、`window`、打包腳本 | 1.7% | 安裝程式、Windows 視窗、打包工具 |

想看怎麼運作、怎麼自己打包，請看[開發說明](docs/開發說明.md)。

---

<sub>這是個人專案，跟 Anthropic、OpenAI、Google、xAI、Mistral AI、GitHub 沒有合作關係。各產品名稱和標誌屬於各自的公司。手機版掃 QR 碼使用 [ZXing](https://github.com/zxing/zxing)（Apache License 2.0）。</sub>
