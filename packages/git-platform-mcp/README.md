# git-platform-mcp

把 `/github-flow` 的操作做成同時支援 GitHub 與 GitLab 的 MCP server，讓 Claude 直接呼叫固定的工具，並把工作流程慣例（`main` + `develop`、`Closes #X`、英文標題）寫進程式。

依 `origin` 網址自動選擇平台：`github.com` 走 `gh`，`gitlab.com` 走 `glab`。兩邊工具與回傳格式相同，GitLab 的 merge request 一律稱 `pr`。

## 安裝（新電腦）

```bash
git clone <this repo> && cd claude-code-toolkit/packages/git-platform-mcp
./install.sh
```

腳本會檢查 `git`、`pipx`、`claude`，以及 `gh`、`glab`（**至少要有一個**；只用 GitHub 就不必裝 `glab`，反之亦然，缺的那個只會標為 optional）。**缺少的項目只會印出安裝指令，不會執行 `sudo`**；裝好後再跑一次即可。齊全時它會：

1. `pipx install --force` 本套件
2. `claude mcp add --scope user git-platform -- git-platform-mcp`（已註冊則略過）
3. 執行 `git-platform-mcp doctor`

登入需要互動輸入，腳本不代做。在 Claude Code 裡輸入：

```
! gh auth login
! glab auth login --hostname gitlab.com
```

`glab` 請用[官方 release](https://gitlab.com/gitlab-org/cli/-/releases) 的 `.deb`（下載後核對 `checksums.txt`）。**不要用 snap 版**：它受沙箱限制，讀不到家目錄以外的 repo。`glab auth login` 的 git protocol 選 SSH 即可。

只需要登入有安裝的那個 CLI。之後隨時可以用 `git-platform-mcp doctor` 檢查 `git`、`gh`、`glab`、`claude` 與登入狀態（沒安裝的另一個平台顯示 `[skip]`，不算失敗）；缺什麼會列出來。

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
- `main`、`develop` 不可被刪除；`merge_pr` 只接受 head 為 feature branch 的 PR；**來自 fork 的 PR 一律拒絕**，請到平台上審查與合併
- `merge_pr` 合併後刪除遠端 feature branch（平台已自動刪除時會略過），並預設清理本地 branch
- `create_sync_pr`（`develop` → `main`）至少要帶一個 issue 編號，body 產生 `Closes #N`
- merge、close 的確認由 Claude 在對話中向使用者詢問，MCP 本身不彈確認

## GitLab 注意事項

- GitLab 專案預設可能在 merge 後刪除來源 branch。本工具建立的 MR 一律關閉這個選項；但**在網頁上手動建立的 `develop` → `main` MR 仍可能刪掉 `develop`**，建議把 `develop` 設為 protected branch。
- `merge_pr` 立即合併，不等 CI；合併前先看 `pr_checks`。

## 開發

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/pytest -v
```
