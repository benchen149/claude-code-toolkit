# git-platform-mcp（第二階段：GitLab）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 讓現有 14 個工具在 gitlab.com 的 repo 上也能使用，行為與 GitHub 版一致。

**Architecture:** 新增 `providers/gitlab.py`（`GitLabProvider`，實作既有的 `Provider` 介面，包 `glab`），`server.provider_for` 依 remote 平台選 provider。`workflow.py` 與工具介面不變；GitLab 的欄位與狀態值在 provider 內正規化成 GitHub 版的形狀。

**Tech Stack:** Python >=3.10、`mcp>=2,<3`、`glab` 1.135.0（官方 `.deb`）、pytest。

**Spec:** 作者的私人討論筆記（不在此 repo）加上第一階段計畫 `2026-12-02-git-platform-mcp.md`；實作所需決定與實測行為已全部寫在本檔。

## 實測到的 `glab` 行為（1.135.0，gitlab.com；測試資料以此為準）

- `glab repo view <group/project> --output json`：project 為位置參數；有 `default_branch`。
- `glab issue create -R R --title T --description B --yes`：stdout 為 `https://gitlab.com/<path>/-/work_items/N`。
- `glab mr create -R R --source-branch H --target-branch B --title T --description D --yes`：stdout 為 `…/-/merge_requests/N`。
- **專案預設 `remove_source_branch_after_merge=True`：`develop` → `main` 的 MR 合併後 `develop` 被刪除**（`main` 受保護、`develop` 未受保護時）。建立時帶 `--remove-source-branch=false`，合併後 `develop` 保留。
- `glab mr merge` 的 `--auto-merge` 預設 true。push pipeline 還在 `running` 時它印出 `No pipeline has been run` 並立即合併。
- 已合併的 MR 再 merge：exit 1、stderr `this merge request has already been merged.`。
- 查不存在的 MR／issue：exit 1、訊息在 stderr（stdout 另有 JSON error）。
- 狀態值：`opened`／`closed`／`merged`。編號欄位是 `iid`，網址是 `web_url`，內文是 `description`，branch 是 `source_branch`／`target_branch`。
- `glab mr list`：JSON 旗標 `--output json`；狀態旗標無（opened）、`--closed`、`--merged`、`--all`。
- `glab issue list`：JSON 旗標是 **`-O json`**（`-F` 是另一個選項）；`--closed`、`--all`。labels 為字串陣列。
- `glab issue view N -R R --comments --output json`：留言在 `Notes`（大寫），每筆有 `system`、`author.username`、`body`、`created_at`；系統訊息 `system=true`。
- MR 留言：`glab api projects/<url-encoded path>/merge_requests/N/notes?sort=asc&per_page=100`，欄位同上。
- CI：`mr view` JSON 的 `head_pipeline`（沒有 pipeline 時為 null）有 `id`、`status`；jobs 來自 `glab api projects/<enc>/pipelines/<id>/jobs?per_page=100`，每筆 `name`、`stage`、`status`、`web_url`、`allow_failure`。
- `glab issue close`／`glab mr close`：exit 0；重複關閉 issue 仍為 0。
- `glab auth status --hostname gitlab.com`：已登入 exit 0。
- `Closes #N` 只在合進 default branch 時關閉 issue（與 GitHub 相同）。
- snap 版 `glab` 受沙箱限制，讀不到家目錄以外的 repo 與 `/tmp`；必須用非 snap 版。

## Global Constraints

- 工作 branch：`{issue編號}-add-gitlab-provider`（issue 沿用 #34），從 `develop` 切出；PR 用 `Refs #34`，是否關閉 #34 由使用者在 merge 時決定。
- 本 repo 是 public：不得含個人 email、token、私有專案或 group 名稱；測試用 `g/p`、`o/r` 之類假名。
- 沿用第一階段限制：list 參數、無 `shell=True`、有 timeout、不呼叫 `sudo`、不 force push、可預期失敗丟 `GitPlatformError`。
- 長期 branch `main`、`develop` 任何情況都不得被工具刪除，**包含平台端自動刪除**。
- 所有 `glab` 指令明確指定 project（`-R` 或位置參數），不依賴 `glab` 自行讀 git。
- 回傳形狀與 GitHub provider 完全相同；狀態值正規化為 `OPEN`／`CLOSED`／`MERGED`。
- commit 訊息 `type: description`，附 repo 當下的 Co-Authored-By 行；測試在 `packages/git-platform-mcp/` 下 `pytest -v`。

## Review Focus

1. 任何由本工具建立的 MR（尤其 `create_sync_pr`）合併後都不能刪掉 `develop`。（Task 1）
2. `merge_pr` 執行後 MR 若沒有變成 `merged`（例如被排入 auto-merge），要報錯，且不得刪 branch。（Task 1）
3. MR 沒有 pipeline → `pr_checks` 回 `[]`；running／failed 回對應 bucket。（Task 2）
4. 多層 group（`a/b/c`）在 `glab api` 路徑要整段 URL-encode（`a%2Fb%2Fc`）。（Task 2）
5. 裝到 snap 版 `glab` 時，`doctor` 要指出問題，而不是讓使用者遇到 `not a git repository`。（Task 4）

---

### Task 1: GitLabProvider 寫入操作

**Files:**
- Create: `git_platform_mcp/providers/gitlab.py`、`tests/test_gitlab_write.py`

**Interfaces:**
- Consumes: `runner.run`、`GitPlatformError`、`Provider`、`tests/conftest.py` 的 `fake_run`
- Produces: `GitLabProvider(repo: str, cwd: str | None = None, run=runner.run)`，方法 `auth_ok`、`default_branch`、`create_issue`、`create_pr`、`merge_pr`、`close_issue`、`close_pr`（簽名同 `Provider`）

- [ ] **Step 1: 寫失敗測試**（斷言完整指令，`repo="g/p"`）
  - `auth_ok` → `["glab","auth","status","--hostname","gitlab.com"]`；丟錯時回 False
  - `default_branch` → `["glab","repo","view","g/p","--output","json"]`，stdout `{"default_branch":"main"}` → `"main"`
  - `create_issue("feat: x","b")` → `["glab","issue","create","-R","g/p","--title","feat: x","--description","b","--yes"]`；stdout `https://gitlab.com/g/p/-/work_items/12` → `{"number":12,"url":…}`；末段非數字丟錯
  - `create_pr("t","b","34-x","develop")` → `["glab","mr","create","-R","g/p","--source-branch","34-x","--target-branch","develop","--title","t","--description","b","--remove-source-branch=false","--yes"]`
  - **Review Focus 1**：`create_pr(..., "develop", "main")` 的指令含 `--remove-source-branch=false`
  - `merge_pr(7)`：依序 `["glab","mr","merge","7","-R","g/p","--auto-merge=false","--yes"]`、`["glab","mr","view","7","-R","g/p","--output","json"]`；view 回 `{"state":"merged"}` 時正常返回
  - **Review Focus 2**：view 回 `{"state":"opened"}` → 丟 `GitPlatformError`，訊息含 `not merged`
  - `close_issue(3)` → `["glab","issue","close","3","-R","g/p"]`；`close_pr(3)` → `["glab","mr","close","3","-R","g/p"]`
- [ ] **Step 2: 執行確認失敗**
- [ ] **Step 3: 實作**。`merge_pr` 不帶 `--remove-source-branch`；遠端 branch 刪除仍由 `workflow.merge_pr` 處理。一律 `--remove-source-branch=false` 建立 MR。
- [ ] **Step 4: 執行確認通過**
- [ ] **Step 5: Commit** — `feat: add GitLab write operations`

---

### Task 2: GitLabProvider 唯讀查詢

**Files:**
- Modify: `git_platform_mcp/providers/gitlab.py`
- Create: `tests/test_gitlab_read.py`

**Interfaces:**
- Consumes: Task 1 的 `GitLabProvider`
- Produces: `list_issues`、`view_issue`、`list_prs`、`view_pr`、`pr_checks`、`pr_comments`，簽名與回傳鍵名同 `GitHubProvider`

- [ ] **Step 1: 寫失敗測試**（假 JSON 用上節欄位名）
  - `list_issues("all",["bug"],5)` → `["glab","issue","list","-R","g/p","--per-page","5","--all","--label","bug","-O","json"]`；回傳 `{number,title,state,url,labels}`，`opened`→`OPEN`
  - `list_issues` 的 `state`：`open`（無旗標）、`closed`、`all`；`merged` 或其他值丟 `GitPlatformError` 且不呼叫指令
  - `list_prs` 的 `state`：`open`、`closed`、`merged`、`all` 對應旗標；指令 `["glab","mr","list","-R","g/p","--per-page","30", <旗標>,"--output","json"]`；回傳含 `head`、`base`
  - `view_pr(7)` → `{number,title,state,url,body,head,base}`，`description` 為 null 時 `body == ""`
  - `view_issue(2)` → 指令含 `--comments --per-page 100 --output json`；`Notes` 中 `system=true` 者排除；`Notes` 為 null 時 `comments == []`
  - `pr_comments(7)`：指令 `["glab","api","projects/g%2Fp/merge_requests/7/notes?sort=asc&per_page=100"]`；排除系統訊息；每筆 `{author,body,createdAt,kind:"comment"}`
  - **Review Focus 3**：`head_pipeline` 為 null → `pr_checks == []` 且沒有 api 呼叫；jobs 狀態對應 `bucket`：`success`→`pass`、`failed`→`fail`、`running|pending|created|preparing|waiting_for_resource|scheduled`→`pending`、`skipped|manual`→`skipping`、`canceled`→`cancel`；每筆 `{name,state,bucket,link,workflow}`，`state` 為大寫原始狀態、`workflow` 為 `stage`
  - **Review Focus 4**：`GitLabProvider("a/b/c")` 的 api 路徑含 `projects/a%2Fb%2Fc/`
- [ ] **Step 2: 執行確認失敗**
- [ ] **Step 3: 實作**；URL-encode 用 `urllib.parse.quote(repo, safe="")`。
- [ ] **Step 4: 執行確認通過**
- [ ] **Step 5: Commit** — `feat: add GitLab read-only queries`

---

### Task 3: server 接上 GitLab

**Files:**
- Modify: `git_platform_mcp/server.py`、`tests/test_server.py`

**Interfaces:**
- Consumes: `GitLabProvider`
- Produces: `provider_for` 對 `platform == "gitlab"` 回 `GitLabProvider(info.path, cwd)`

- [ ] **Step 1: 改寫測試**：移除 `test_gitlab_remote_gives_clear_error`；新增 `test_gitlab_remote_uses_gitlab_provider`（monkeypatch `server.detect_remote` 回 gitlab、`server.GitLabProvider` 為 stub，`list_issues` 的結果來自 stub 且 `repo == "g/p"`）；新增 `test_merge_pr_description_mentions_ci`（描述含 `does not wait for CI`）
- [ ] **Step 2: 執行確認失敗**
- [ ] **Step 3: 實作**；`merge_pr` 描述加一句：`It merges immediately and does not wait for CI; check pr_checks first.`
- [ ] **Step 4: 執行確認通過**
- [ ] **Step 5: Commit** — `feat: route gitlab.com remotes to the GitLab provider`

---

### Task 4: doctor、安裝腳本、文件

**Files:**
- Modify: `runner.py`（`INSTALL_HINTS["glab"]`）、`doctor.py`、`install.sh`、套件 `README.md`、根 `README.md`、`shared/CLAUDE.md`、`tests/test_doctor.py`、`tests/test_install_sh.py`

**Interfaces:**
- Produces: `run_checks` 另含名稱 `glab`、`glab login` 的 `Check`

- [ ] **Step 1: 寫失敗測試**
  - 全部存在且登入 → 全 ok，名稱含 `glab`、`glab login`
  - `which("glab")` 為 None → `glab`、`glab login` 失敗且有 hint
  - **Review Focus 5**：`which("glab")` 回 `/snap/bin/glab` → `glab` 項 `ok=False`，`detail` 含 `snap`
  - `glab auth status` 失敗 → hint 含 `glab auth login --hostname gitlab.com`
  - `install.sh`：缺 `glab` 時印出官方 release 網址 `https://gitlab.com/gitlab-org/cli/-/releases` 並非零結束；齊全時的假執行檔清單加入 `glab`，輸出含 `! glab auth login --hostname gitlab.com`
- [ ] **Step 2: 執行確認失敗**
- [ ] **Step 3: 實作**。`INSTALL_HINTS["glab"]` 與腳本提示：從官方 release 頁下載 `.deb` 並核對 `checksums.txt`，**不要用 snap 版**。README 移除「第一階段只支援 GitHub」，加上 GitLab 登入步驟與「建議在 GitLab 將 `develop` 設為 protected branch（在網頁上手動建立的 sync MR 預設可能刪掉來源 branch）」。`shared/CLAUDE.md` 第 5 節標題與內文改為涵蓋 GitHub 與 GitLab。
- [ ] **Step 4: 驗證** — `pytest -v` 全綠；`bash -n install.sh`；本機 `git-platform-mcp doctor`（venv 版）全 ok
- [ ] **Step 5: Commit** — `feat: add glab checks, install hints and GitLab docs`

---

### Task 5: 實機驗證與收尾

- [ ] **Step 1:** 用 MCP client 腳本（不 commit）對拋棄式 GitLab 專案走完：`detect_repo` → `create_issue` → `start_feature_branch` → commit/push → `create_pr` → `view_pr`／`pr_checks`／`pr_comments`（含一則真實留言與一條有失敗 job 的 pipeline）→ `merge_pr` → `create_sync_pr` → 在平台上合併該 sync MR，**確認 `develop` 仍存在**、issue 已關閉 → `close_prs`／`close_issues`
- [ ] **Step 2:** 對 GitHub 測試 repo 重跑一次主要流程，確認沒有退化
- [ ] **Step 3:** 重跑 `./install.sh`（**先徵得使用者同意**）
- [ ] **Step 4:** 開 PR 到 `develop`（`Refs #34`），merge 前等使用者確認

---

## Self-Review

- **Spec coverage**：14 個工具的 GitLab 實作（Task 1–3）、前置作業與 snap 限制（4）、實機驗證（5）。`/setup-gitlab-ssh` 與淘汰 `/github-flow` 不在本計畫。
- **型別一致**：`GitLabProvider` 簽名與 `Provider`、回傳鍵名與 `GitHubProvider` 一致；`workflow.py` 不需修改。
- **我的決定**：一律 `--remove-source-branch=false`（刪除交給 workflow）；`--auto-merge=false` 並事後確認狀態；`merge_pr` 不等 CI（與 GitHub 版一致，只在描述提醒）；狀態值正規化成 GitHub 寫法；`install.sh` 同時要求 `gh` 與 `glab`。
