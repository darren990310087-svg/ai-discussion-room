# AI協作討論室（Claude × ChatGPT × Gemini × Grok × Mistral × GitHub Copilot）

執行檔：`dist\ClaudeMuseArena\ClaudeMuseArena.exe`，雙擊就能開啟。

## 使用流程
1. **你提問**：可以附上一個專案資料夾。
2. **AI 分析**：所有 AI 同時從自己的身份角度分析問題，再把大家想問的合併成一份問題清單。
3. **釐清細節**：你回答問題，可以點選建議選項，也可以按「略過」讓 AI 自行假設。
4. **AI 討論**：第一輪大家同時各自提出答案，之後輪流發言、互相反駁，直到全員同意，或達到輪數上限、Token 上限，或被判定在原地打轉。
5. **給出答案**：產出最終結論。沒有完全共識時，會列出「仍有分歧」的地方。
6. **一起寫程式**（可選）：一位 AI 寫程式，其他 AI 審查並要求修正，最多來回 N 輪。做網站這類大東西時，會照結論裡的「要做的項目」分批寫、分批審，全部看完才算通過。完成後你可以再提修正意見，也可以按「還原所有變更」。

討論、寫程式、做文件的途中，都可以在畫面下方的輸入框補充文字、檔案、專案資料夾或以前的討論（按「＋」選，檔案也能直接拖進去），下一個發言或動手的 AI 就會看到。回答 AI 的問題、按「繼續討論」、送出修正意見時也一樣能附加。這場已經有專案資料夾時，再加的會當成**參考資料夾**（最多 3 個）：AI 只會看，不會改裡面的檔案；寫程式的 AI 只看得到重點節錄。額度不夠時，按上方 AI 底下的「加額度」就能當場加，已經退出的也會回來。

7. **做成簡報或 Word**（可選）：可以填要做幾頁，留空由 AI 決定；分工寫文案、排版、畫圖（有圓餅圖、長條圖、表格、時間軸）。寫的人看得到專案檔案和 App 量好的統計，空著沒填或前後重複的頁會退回重寫。其他 AI 審稿（圖裡的字有沒有超出或疊在一起由 App 量，有問題會請 AI 重畫，最多兩次），產生可以編輯的 `.pptx` 和 `.docx`，存在「文件\AI協作討論室」。

開始前可以做的設定：
- **選 AI**：至少要選 2 個 AI。
- **指定身份**：每個 AI 都可以指定身份，例如軟體架構師、資安審查員、魔鬼代言人、務實派，或自訂身份。

## 六個 AI 怎麼接
| AI | 方式 | 取得 |
|---|---|---|
| Claude | 本機 Claude Code CLI，用你的訂閱額度 | 安裝 Claude Code，並在終端機執行 `claude` 登入一次 |
| ChatGPT | **預設**：本機 OpenAI Codex CLI（`codex exec`，唯讀沙箱、空白暫存資料夾），用 ChatGPT 帳號登入，算在 ChatGPT 方案額度裡，不用 API。備用：OpenAI API key（照用量付費） | ChatGPT 卡片 →「安裝並登入 ChatGPT」：用 winget 安裝 `OpenAI.Codex` 並執行 `codex login` |
| Gemini | **預設**：本機 Google Antigravity CLI（`agy -p --output-format json`，空白暫存資料夾），用 Google 帳號登入，不用 API。備用：AI Studio API key | Gemini 卡片 →「安裝並登入 Gemini」：官方安裝程式 `antigravity.google/cli/install.ps1` + `agy login` |
| Grok | xAI 官方 Grok Build CLI（`grok`），用 Grok 帳號登入。只負責回答，寫程式時由 App 寫入檔案。有專案資料夾時不讀檔案，從第 2 輪起審查其他 AI 的說法 | Grok 卡片 →「安裝並登入 Grok」 |
| Mistral | 官方 Mistral Vibe CLI（`vibe -p`，空白暫存資料夾，工具全關），用 Mistral 帳號登入。只負責回答 | Mistral 卡片 →「安裝並登入 Mistral」：用 uv 安裝 `mistral-vibe` ，再開瀏覽器登入（不跑 Vibe 的個人化設定） |
| GitHub Copilot | 官方 Copilot CLI（`copilot`，空白暫存資料夾），用 GitHub 帳號登入。只負責回答 | GitHub Copilot 卡片 →「安裝並登入 GitHub Copilot」：用 winget 安裝 `GitHub.Copilot` 並執行 `copilot login` |

**App 本身不需要登入**：打開就直接進主畫面，紀錄存在這台電腦。只有 AI 要各自登入：每個 AI 各自用自己的官方程式在瀏覽器登入，App 不經手任何密碼；登入狀態由 `claude auth status`、`codex login status`、`agy login --status` 檢查。（以前用 Google 帳號登入時的紀錄，第一次開新版時會自動搬過來。）

在設定填好之後，每個 AI 都可以按「測試」確認連線。測試不會消耗 token。

## 額度保護
| 項目 | 預設 | 程式寫死的上限 |
|---|---|---|
| 討論輪數 | 4 | 8 |
| 討論 Token | 60k | 300k |
| 寫程式 Token | 250k | 1M |
| 審查輪數 | 2 | 4 |
| 每次發言大約幾個字 | 600 | 2000 |

其他省額度的做法：
- **精簡上下文**：較早的發言只保留各自的提案，不重送全文。
- **Claude 工具限制**：分析階段只能讀檔。辯論階段不能用任何工具，也不載入預設的長系統提示。
- **該想的想深一點，小雜事少想**：討論、寫程式和審查用高思考強度；Grok、Mistral 太慢，維持低。Gemini 看你選的模型名稱。
- **小雜事用便宜的模型**：合併問題、判斷有沒有卡住用 haiku；最終答案用你選的 Claude 模型。
- **僵局偵測**：偵測到原地打轉就提前收斂，不會繼續耗額度。

## 安全
- **寫程式能做的事**：AI 只能讀寫你選的資料夾，**不能執行任何指令**。AI 輸出的檔案路徑如果跑到資料夾外，App 會拒絕寫入。
- **可能有密碼的檔案不給 AI**：`.env`、金鑰檔、`credentials.json` 這類檔案，還有裡面寫了密碼或金鑰的設定檔，AI 只看得到檔名，也不能改。直接寫在程式碼（`.py`、`.js`）裡的密碼認不出來，請移到 `.env`。你自己附加的檔案照樣會給 AI 看。
- **自動備份**：開始寫程式前，App 會備份文字檔，之後可以一鍵還原。
- **加密保存**：API key 用 Windows DPAPI 加密。
- **本機伺服器**：只聽 127.0.0.1，而且每次啟動會換一組隨機 token。

## 重新打包
App 的視窗、選檔案和選資料夾的視窗是 Rust 寫的，放在 `window\`。改過才要先重新編譯（需要 Rust 和 Visual Studio 的 C++ 工具）：
```powershell
pwsh -File .\window\build.ps1
```
再打包：
```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```
每次打包都會自動用 Git 存一版原始碼（`tools\save_version.ps1`）。看存過哪些版本：
```powershell
git log --oneline
```
