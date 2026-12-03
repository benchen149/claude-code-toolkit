# claude-code-toolkit

跟 [Claude Code](https://claude.com/claude-code) 搭配使用的工具與共用設定。

## 內容

| 項目 | 說明 |
|---|---|
| [`packages/usage-bar`](packages/usage-bar/) | Ubuntu 上的浮動視窗,即時顯示 Claude Code 的 `/usage` 額度使用狀況 |
| [`packages/git-platform-mcp`](packages/git-platform-mcp/) | MCP server:把 `/github-flow` 的操作做成工具,支援 GitHub 與 GitLab(gitlab.com) |
| [`shared/CLAUDE.md`](shared/CLAUDE.md) | 共用程式碼修改原則(取自 [Karpathy guidelines](https://github.com/multica-ai/andrej-karpathy-skills)),所有專案生效 |
| [`/github-flow`](shared/commands/github-flow.md) | issue → branch → PR → merge 流程,一律採用 `main` + `develop` |
| [`/setup-github-ssh`](shared/commands/setup-github-ssh.md) | 新電腦一次性設定:`gh`、SSH key、`gh` 登入、git 身份 |
| [`discuss`](shared/skills/discuss/SKILL.md) | 記錄討論到 discuss-notes repo(路徑由 `DISCUSS_NOTES_DIR` 指定) |

## 情境一:新電腦(例如公司)

1. 安裝 Claude Code 與 `git`
2. 安裝共用設定(可重複執行;之後 toolkit 有新增 command 時再跑一次即可):

   ```bash
   git clone https://github.com/benchen149/claude-code-toolkit.git ~/git/claude-code-toolkit
   mkdir -p ~/.claude/commands
   L="@$HOME/git/claude-code-toolkit/shared/CLAUDE.md"
   grep -qxF "$L" ~/.claude/CLAUDE.md 2>/dev/null || echo "$L" >> ~/.claude/CLAUDE.md
   ln -sf ~/git/claude-code-toolkit/shared/commands/*.md ~/.claude/commands/
   mkdir -p ~/.claude/skills
   ln -sfn ~/git/claude-code-toolkit/shared/skills/discuss ~/.claude/skills/discuss
   ```

3. 開啟 `claude`,執行 `/setup-github-ssh` 完成 SSH key 與 `gh` 登入
4. 確認:`/memory` 有 `shared/CLAUDE.md`;輸入 `/` 看得到 `github-flow`、`setup-github-ssh`
5. (選用,只有要用 `discuss` skill 才需要)clone 你的 discuss-notes repo,並在 `~/.claude/settings.json` 的 `env` 設定 `DISCUSS_NOTES_DIR` 為該路徑,例如:

   ```json
   { "env": { "DISCUSS_NOTES_DIR": "/home/<user>/git/discuss-notes" } }
   ```

   `env` 在 session 啟動時才讀取,設定後要開新 session 才會生效。沒設定時 `discuss` 會停下來提示,不會猜路徑。

6. 安裝 `git-platform` MCP(`shared/CLAUDE.md` 第 5 節要求用它操作 GitHub／GitLab):

   1. 先準備好 `pipx`(`sudo apt install pipx && pipx ensurepath`),以及 `gh`、`glab` **至少一個**。`glab` 用[官方 release](https://gitlab.com/gitlab-org/cli/-/releases) 的 `.deb`(下載後核對 `checksums.txt`),**不要用 snap 版**(讀不到家目錄以外的 repo)
   2. 執行安裝腳本;缺少的項目只會印出安裝指令,不會自動 `sudo`:

      ```bash
      ~/git/claude-code-toolkit/packages/git-platform-mcp/install.sh
      ```

   3. 登入有安裝的 CLI(互動式):`gh auth login`、`glab auth login --hostname gitlab.com`
   4. 開新的 `claude` session,輸入 `/mcp` 確認 `git-platform` 已連線;`git-platform-mcp doctor` 可逐項檢查

   細節與工具清單見 [`packages/git-platform-mcp`](packages/git-platform-mcp/)。

## 情境二:新增 git repo

1. 建立 repo 並 clone(`--add-readme` 讓 `main` 有第一個 commit,才能從它建立 `develop`):

   ```bash
   cd ~/git
   gh repo create benchen149/<name> --public --add-readme --clone
   cd <name>
   ```

2. 建立 `develop`,並保護 `main` 與 `develop`(禁止刪除與 force push):

   ```bash
   git push origin main:develop
   for b in main develop; do
     echo '{"required_status_checks":null,"enforce_admins":false,"required_pull_request_reviews":null,"restrictions":null,"allow_force_pushes":false,"allow_deletions":false}' \
       | gh api -X PUT "repos/benchen149/<name>/branches/$b/protection" --input -
   done
   ```

3. 開啟 `claude`,開始開發:
   - `/init`:產生專案自己的 `CLAUDE.md`,只寫這個專案特有的內容(build、測試、目錄結構)
   - `/github-flow`:每次改動都走 issue → branch → PR → merge

不需要把 command 或原則複製進新 repo,它們已經在 `~/.claude/` 對所有 repo 生效。

### GitLab(gitlab.com)

步驟 1、2 換成以下指令(需要已登入的 `glab`;`<namespace>` 是個人帳號或 group):

```bash
cd ~/git
glab repo create <namespace>/<name> --private --readme --defaultBranch main
cd <name>
git push origin main:develop
glab api -X POST "projects/<namespace>%2F<name>/protected_branches" \
  -f name=develop -F allow_force_push=false
```

- `main` 在 GitLab 預設已受保護,**`develop` 要自己加**。GitLab 專案預設會在 merge 後刪除來源 branch,沒保護的 `develop` 在網頁上合併 `develop` → `main` 時會被刪掉
- 多層 group 的路徑,`glab api` 裡的每個 `/` 都要寫成 `%2F`
- 也可以在網頁上設定:Settings → Repository → Protected branches
- 步驟 3 的 `/github-flow` 只支援 GitHub;GitLab 上請直接要求 Claude 做事,它會依 `shared/CLAUDE.md` 第 5 節使用 `git-platform` MCP(MR 在工具裡叫 `pr`)

## 更新共用設定

```bash
cd ~/git/claude-code-toolkit && git pull
```

原則、command 與 skill 是 import / symlink,`git pull` 後馬上生效。`git-platform` MCP 是用 `pipx` 安裝的複本,`git pull` 後要重跑 `packages/git-platform-mcp/install.sh`,再開新 session 才會更新。

## 結構

```
claude-code-toolkit/
  docs/superpowers/   # 設計文件與實作計畫
  packages/           # 各工具,每個獨立成一個 package
  shared/
    CLAUDE.md         # 共用程式碼修改原則
    commands/         # 共用 slash command
    skills/           # 共用 skill(symlink 到 ~/.claude/skills/)
```
