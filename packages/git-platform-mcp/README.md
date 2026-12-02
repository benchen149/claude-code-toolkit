# git-platform-mcp

把 `/github-flow` 的 GitHub 操作做成 MCP server，讓 Claude 直接呼叫固定的工具，並把工作流程慣例（`main` + `develop`、`Closes #X`、英文標題）寫進程式。

**目前狀態：第一階段，只支援 GitHub（底層是 `gh` CLI）。** GitLab（gitlab.com）預計第二階段加入，工具介面不變；在 GitLab repo 裡呼叫會得到明確的 not implemented 錯誤。

## 安裝（新電腦）

```bash
git clone <this repo> && cd claude-code-toolkit/packages/git-platform-mcp
./install.sh
```

腳本會檢查 `git`、`gh`、`pipx`、`claude`。**缺少的項目只會印出安裝指令，不會執行 `sudo`**；裝好後再跑一次即可。齊全時它會：

1. `pipx install --force` 本套件
2. `claude mcp add --scope user git-platform -- git-platform-mcp`（已註冊則略過）
3. 執行 `git-platform-mcp doctor`

登入需要互動輸入，腳本不代做。在 Claude Code 裡輸入：

```
! gh auth login
```

之後隨時可以用 `git-platform-mcp doctor` 檢查 `git`、`gh`、`claude` 與登入狀態；缺什麼會列出來。

## 工具

所有工具都接受選用參數 `cwd`（repo 目錄）；未給時用 server 啟動時的目錄。回傳皆為結構化 JSON。

| 類型 | 工具 |
|---|---|
| 偵測 | `detect_repo` |
| 寫入 | `create_issue`、`start_feature_branch`、`create_pr`、`merge_pr`、`close_issues`、`close_prs`、`create_sync_pr` |
| 唯讀 | `list_issues`、`view_issue`、`list_prs`、`view_pr`、`pr_checks`、`pr_comments` |

## 慣例（由程式強制）

- Issue 標題：`type: description`，type 為 `feat|fix|chore|docs|refactor|test|ci|build|perf|style`，不得含中日韓字元
- Feature branch：`{issue編號}-{slug}`，slug 為小寫英數與 `-`
- `main`、`develop` 不可被刪除；`merge_pr` 只接受 head 為 feature branch 的 PR
- `merge_pr` 合併後刪除遠端 feature branch（GitHub 已自動刪除時會略過），並預設清理本地 branch
- `create_sync_pr`（`develop` → `main`）至少要帶一個 issue 編號，body 產生 `Closes #N`
- merge、close 的確認由 Claude 在對話中向使用者詢問，MCP 本身不彈確認

## 開發

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/pytest -v
```
