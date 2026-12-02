# git-platform-mcp（第一階段：GitHub）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 新增 `packages/git-platform-mcp/`，一個以 `gh` CLI 為底的 MCP server，提供 `/github-flow` 對應的寫入工具與唯讀查詢；架構預留 GitLab provider，但 GitLab 實作留到第二階段。

**Architecture:** `server.py` 以 `MCPServer` 註冊薄工具；工具呼叫 `workflow.py`（慣例與多步驟流程）；`workflow.py` 透過 `Provider` 介面操作平台，本地 git 操作走 `runner.run`。Provider 依 `origin` 網址選擇，第一階段只實作 `GitHubProvider`。

**Tech Stack:** Python >=3.10、`mcp>=2,<3`（官方 SDK，`from mcp.server.mcpserver import MCPServer`；2.x 已將 FastMCP 更名為 MCPServer）、`gh` CLI、pytest。

**Spec:** `/userap/hb/git/discuss-notes/2026-12-02-discussion-git-platform-mcp.md`（References 節為完整設計；該 repo 為 private，本計畫已把實作所需決定全部寫在此檔）。

## Global Constraints

- 工作在 branch `34-add-git-platform-mcp`，issue #34；第一階段的 PR body 用 `Refs #34`，不用 `Closes #34`（GitLab 尚未做）。
- 本 repo 是 **public**：程式、文件、commit、測試資料不得含個人 email、token、私有 repo 名稱。
- Python `requires-python = ">=3.10"`；依賴只有 `mcp>=2,<3`，dev 依賴 `pytest>=7`。
- 所有 subprocess 一律 list 參數、不使用 `shell=True`、一定設 timeout（預設 60 秒）。
- 不呼叫 `sudo`；不 force push；不在工具參數或回傳中出現 token。
- 長期 branch 只有 `main`、`develop`，任何刪除 branch 的動作拒絕這兩者。
- Issue 標題 regex：`^(feat|fix|chore|docs|refactor|test|ci|build|perf|style)(\(.+\))?: .+`，且不得含 CJK 字元（U+3000–U+9FFF、U+AC00–U+D7AF、U+FF00–U+FFEF）。
- Feature branch 名：`{issue}-{slug}`，slug 符合 `^[a-z0-9]+(-[a-z0-9]+)*$`。
- 所有可預期的失敗一律丟 `GitPlatformError`（繼承 SDK 的 `ToolError`，訊息會原樣傳給使用者）。
- 所有工具接受選用 `cwd: str | None`；回傳 JSON 可序列化的 `dict` 或 `list[dict]`，不回傳 CLI 原始文字。
- 每個 commit 訊息格式 `type: description`（英文），並附 repo 當下的 Co-Authored-By 結尾行。測試在 `packages/git-platform-mcp/` 下以 `pytest -v` 執行。

## Review Focus

1. 目錄沒有 `origin` remote（或不是 git repo）→ `GitPlatformError`，不是 traceback。（Task 3）
2. remote URL 變體：https 有／無 `.git`、scp 式 `git@github.com:o/r.git`、`ssh://git@github.com/o/r.git`、結尾斜線、host 大小寫。（Task 3）
3. `merge_pr` 遇到 head 是 `develop`／`main` 或非 `{數字}-…` 的 PR → 拒絕，且**沒有**呼叫 merge。（Task 6）
4. GitHub 已因 repo 設定自動刪除 head branch → `merge_pr` 仍成功，不因遠端 branch 不存在而失敗。（Task 6）
5. `pr_checks` 在「沒有任何 check」「有失敗」「仍在跑」三種情況都回傳 list（可為空），不當成錯誤。（Task 5）

---

## File Structure

```
packages/git-platform-mcp/
  pyproject.toml
  README.md
  install.sh
  git_platform_mcp/
    __init__.py
    errors.py          # GitPlatformError
    runner.py          # subprocess 包裝
    conventions.py     # 標題／branch 規則、長期 branch 保護
    remote.py          # origin URL 解析、平台判斷
    providers/
      __init__.py
      base.py          # Provider Protocol
      github.py        # GitHubProvider（包 gh）
    workflow.py        # 粗粒度流程（含本地 git）
    doctor.py          # 前置檢查
    server.py          # MCPServer 與工具註冊
    cli.py             # 入口：無參數 → stdio server；`doctor` → 檢查
  tests/
    conftest.py        # fake_run fixture
    test_runner.py test_conventions.py test_remote.py
    test_github_write.py test_github_read.py
    test_workflow.py test_server.py test_doctor.py test_install_sh.py
```

---

### Task 1: 套件骨架、errors、runner

**Files:**
- Create: `packages/git-platform-mcp/pyproject.toml`、`git_platform_mcp/__init__.py`、`errors.py`、`runner.py`、`tests/test_runner.py`

**Interfaces:**
- Produces:
  - `class GitPlatformError(ToolError)`（`errors.py`，`ToolError` 來自 `mcp.server.mcpserver.exceptions`）
  - `def run(args: list[str], cwd: str | None = None, timeout: float = 60.0, ok_codes: tuple[int, ...] = (0,)) -> str` — 回傳去尾端空白的 stdout
  - `INSTALL_HINTS: dict[str, str]`（`git`、`gh`、`claude` 的安裝提示；`gh` 的提示指向 https://github.com/cli/cli#installation）

- [ ] **Step 1: 寫失敗測試 `tests/test_runner.py`**
  - `test_run_returns_stripped_stdout`：`run(["echo", "hi"]) == "hi"`
  - `test_missing_binary_mentions_install_hint`：`run(["gh-does-not-exist"])` 丟 `GitPlatformError`，訊息含 `gh-does-not-exist`；另對 `run(["gh"])` 在 PATH 清空（`monkeypatch.setenv("PATH", "")`）時，訊息含 `INSTALL_HINTS["gh"]`
  - `test_nonzero_exit_raises_with_stderr`：`run(["bash","-c","echo bad >&2; exit 3"])` 丟 `GitPlatformError`，訊息含 `bad`
  - `test_ok_codes_allows_nonzero`：`run(["bash","-c","echo x; exit 8"], ok_codes=(0, 8)) == "x"`
  - `test_timeout_raises`：`run(["sleep","5"], timeout=0.2)` 丟 `GitPlatformError`，訊息含 `timed out`
  - `test_nonexistent_cwd_raises`：`run(["echo","x"], cwd="/no/such/dir")` 丟 `GitPlatformError`
- [ ] **Step 2: 執行確認失敗** — `pytest tests/test_runner.py -v`，預期 import error
- [ ] **Step 3: 實作** `pyproject.toml`（仿 `packages/usage-bar/pyproject.toml`：name `git-platform-mcp`、`[project.scripts] git-platform-mcp = "git_platform_mcp.cli:main"`、setuptools、`include = ["git_platform_mcp*"]`）、`errors.py`、`runner.py`。`runner.run` 用 `subprocess.run(args, cwd=..., capture_output=True, text=True, timeout=...)`，把 `FileNotFoundError`（含 cwd 不存在）、`TimeoutExpired`、非 ok_codes 的 returncode 全轉成 `GitPlatformError`。
- [ ] **Step 4: 驗證** — `pip install -e '.[dev]'`（在套件目錄的 venv 內）後 `pytest -v` 全綠；`git status --short` 不得出現 `.venv`、`*.egg-info`、`__pycache__`（若出現，補進根目錄 `.gitignore`）
- [ ] **Step 5: Commit** — `feat: scaffold git-platform-mcp package with subprocess runner`

---

### Task 2: conventions

**Files:**
- Create: `git_platform_mcp/conventions.py`、`tests/test_conventions.py`

**Interfaces:**
- Consumes: `GitPlatformError`
- Produces:
  - `PROTECTED_BRANCHES: frozenset[str]` = `{"main", "develop"}`
  - `validate_issue_title(title: str) -> str`（合法則原樣回傳）
  - `feature_branch_name(issue: int, slug: str) -> str`
  - `is_feature_branch(name: str) -> bool`
  - `assert_deletable(branch: str) -> None`

- [ ] **Step 1: 寫失敗測試**
  - 合法標題：`"feat: add xxx"`、`"fix(api): handle empty"` 通過
  - 非法標題丟錯：`"add xxx"`（無 type）、`"feat:add"`（冒號後無空格）、`"feat: 新增功能"`（CJK）、`"foo: bar"`（type 不在清單）、`""`
  - `feature_branch_name(34, "add-git-platform-mcp") == "34-add-git-platform-mcp"`；slug `"Add Thing"`、`"a_b"`、`""`、`"-x"` 丟錯；`issue <= 0` 丟錯
  - `is_feature_branch`：`"34-add-x"` 為 True；`"develop"`、`"main"`、`"feature/x"`、`"34"`、`"34-"` 為 False
  - `assert_deletable("main")`、`("develop")` 丟錯；`("34-add-x")` 通過
- [ ] **Step 2: 執行確認失敗**
- [ ] **Step 3: 實作**，常數與 regex 直接取自 Global Constraints
- [ ] **Step 4: 執行確認通過**
- [ ] **Step 5: Commit** — `feat: add workflow convention validators`

---

### Task 3: remote 解析與平台判斷

**Files:**
- Create: `git_platform_mcp/remote.py`、`tests/test_remote.py`

**Interfaces:**
- Consumes: `runner.run`、`GitPlatformError`
- Produces:
  - `@dataclass(frozen=True) class RemoteInfo: platform: Literal["github","gitlab"]; host: str; path: str`（`path` 為 `owner/repo`，不含 `.git`）
  - `parse_remote_url(url: str) -> RemoteInfo`
  - `detect_remote(cwd: str | None = None, run=runner.run) -> RemoteInfo`（執行 `git remote get-url origin`）

- [ ] **Step 1: 寫失敗測試**（以下全部預期 `RemoteInfo("github","github.com","benchen149/claude-code-toolkit")`）：`https://github.com/benchen149/claude-code-toolkit.git`、無 `.git`、結尾 `/`、`git@github.com:benchen149/claude-code-toolkit.git`、`ssh://git@github.com/benchen149/claude-code-toolkit.git`、`https://GitHub.com/benchen149/claude-code-toolkit`。另測 `https://gitlab.com/g/p.git` → `platform == "gitlab"`、`path == "g/p"`（GitLab 允許多層 group，如 `a/b/c` 要完整保留）；`https://example.com/o/r.git` 與 `""` 丟 `GitPlatformError`。
  - `detect_remote`：注入 fake `run` 讓它丟 `GitPlatformError`（模擬無 origin）→ 轉丟的錯誤訊息含 `origin`。
- [ ] **Step 2: 執行確認失敗**
- [ ] **Step 3: 實作**；host 比對轉小寫；只認 `github.com`、`gitlab.com`。
- [ ] **Step 4: 執行確認通過**
- [ ] **Step 5: Commit** — `feat: add origin remote parsing and platform detection`

---

### Task 4: Provider 介面與 GitHub 寫入操作

**Files:**
- Create: `providers/__init__.py`、`providers/base.py`、`providers/github.py`、`tests/conftest.py`、`tests/test_github_write.py`

**Interfaces:**
- Consumes: `runner.run`、`GitPlatformError`
- Produces:
  - `tests/conftest.py` 的 `fake_run` fixture：回傳 `FakeRun`，`FakeRun(responses: dict[tuple[str,...], str | Exception])`，呼叫時記錄 `calls: list[list[str]]`，依「args 以某個 key 開頭」匹配回應，找不到則 `AssertionError`
  - `base.Provider`（`typing.Protocol`），方法：
    - `auth_ok(self) -> bool`
    - `default_branch(self) -> str`
    - `create_issue(self, title: str, body: str) -> dict`（`{"number": int, "url": str}`）
    - `create_pr(self, title: str, body: str, head: str, base: str) -> dict`（同上）
    - `merge_pr(self, number: int) -> None`
    - `close_issue(self, number: int) -> None`、`close_pr(self, number: int) -> None`
    - 讀取方法於 Task 5 加入
  - `GitHubProvider(repo: str, cwd: str | None = None, run=runner.run)`

- [ ] **Step 1: 寫失敗測試 `test_github_write.py`**（用 `fake_run`，斷言組出的指令）
  - `create_issue("feat: x", "body")` → 呼叫 `["gh","issue","create","--repo","o/r","--title","feat: x","--body","body"]`；stdout `https://github.com/o/r/issues/12` → 回傳 `{"number": 12, "url": "https://github.com/o/r/issues/12"}`
  - `create_pr("t","b","34-x","develop")` → `["gh","pr","create","--repo","o/r","--title","t","--body","b","--head","34-x","--base","develop"]`，回傳 `{"number":…, "url":…}`（由 URL 末段取數字）
  - `merge_pr(7)` → `["gh","pr","merge","7","--repo","o/r","--merge"]`（**不含** `--delete-branch`，遠端刪除由 workflow 負責）
  - `close_issue(3)` → `["gh","issue","close","3","--repo","o/r"]`；`close_pr(3)` → `["gh","pr","close","3","--repo","o/r"]`
  - `default_branch()` → 解析 `gh repo view --repo o/r --json defaultBranchRef -q .defaultBranchRef.name` 的輸出
  - `auth_ok()`：`gh auth status` 成功為 True；fake 丟 `GitPlatformError` 為 False
  - 若 `create_issue` 輸出末段不是數字 → 丟 `GitPlatformError`
- [ ] **Step 2: 執行確認失敗**
- [ ] **Step 3: 實作** `base.py`、`github.py`（所有指令都帶 `--repo`，`cwd` 傳給 `run`）。
- [ ] **Step 4: 執行確認通過**
- [ ] **Step 5: Commit** — `feat: add Provider interface and GitHub write operations`

---

### Task 5: GitHub 唯讀查詢

**Files:**
- Modify: `providers/base.py`、`providers/github.py`
- Create: `tests/test_github_read.py`

**Interfaces:**
- Consumes: Task 4 的 `GitHubProvider`、`fake_run`
- Produces（加入 `Provider` 與 `GitHubProvider`）：
  - `list_issues(self, state: str = "open", labels: list[str] | None = None, limit: int = 30) -> list[dict]`，每筆 `{number,title,state,url,labels:list[str]}`
  - `view_issue(self, number: int) -> dict`，欄位 `number,title,state,url,body,labels,comments:list[{author,body,createdAt}]`
  - `list_prs(self, state: str = "open", limit: int = 30) -> list[dict]`，每筆 `{number,title,state,url,head,base}`
  - `view_pr(self, number: int) -> dict`，欄位 `number,title,state,url,body,head,base`
  - `pr_checks(self, number: int) -> list[dict]`，每筆 `{name,state,bucket,link,workflow}`
  - `pr_comments(self, number: int) -> list[dict]`，合併 `comments` 與 `reviews`，每筆 `{author,body,createdAt,kind}`（`kind` 為 `"comment"` 或 `"review"`）

- [ ] **Step 1: 寫失敗測試**：以 fake stdout（gh `--json` 的 JSON 字串，欄位名取自 `gh` 實際 JSON 欄位：`headRefName`、`baseRefName`、`author.login`、`labels[].name`）斷言正規化後的輸出；指令分別含 `--json number,title,state,url,labels`（issue list）、`--json number,title,state,url,body,labels,comments`（issue view）、`--json number,title,state,url,headRefName,baseRefName`（pr list）、`--json number,title,state,url,body,headRefName,baseRefName`（pr view）、`--json name,state,bucket,link,workflow`（pr checks）、`--json comments,reviews`（pr comments）；`labels` 篩選對每個 label 加 `--label`。
  - **Review Focus 5**：`pr_checks` 三個情境各一測：(a) 全部通過 → list；(b) 含失敗：fake `run` 被以 `ok_codes=(0,1,8)` 呼叫並回傳 JSON → 回傳 list；(c) gh 輸出 `no checks reported` 且非零退出（fake 丟 `GitPlatformError("... no checks reported ...")`）→ 回傳 `[]`。
- [ ] **Step 2: 執行確認失敗**
- [ ] **Step 3: 實作**；`pr_checks` 呼叫 `run(..., ok_codes=(0, 1, 8))`（gh：1 = 有失敗，8 = 仍在跑），並只對錯誤訊息含 `no checks reported` 的 `GitPlatformError` 回 `[]`，其他錯誤照丟。
- [ ] **Step 4: 執行確認通過**
- [ ] **Step 5: Commit** — `feat: add GitHub read-only queries`

---

### Task 6: workflow（粗粒度流程）

**Files:**
- Create: `git_platform_mcp/workflow.py`、`tests/test_workflow.py`

**Interfaces:**
- Consumes: `Provider`、`conventions.*`、`runner.run`
- Produces（每個函式第一個參數都是 `provider: Provider`，最後兩個關鍵字參數 `cwd: str | None = None`、`run=runner.run`）：
  - `detect_repo(provider, remote: RemoteInfo, ...) -> dict` → `{platform, repo, default_branch, has_develop, authenticated, warnings: list[str]}`；`default_branch != "main"` 時 `warnings` 含提示；`has_develop` 由 `git ls-remote --exit-code --heads origin develop` 判斷（退出碼 2 視為 False，不是錯誤）
  - `create_issue(provider, title, body, ...) -> dict`（先 `validate_issue_title`）
  - `start_feature_branch(provider, issue: int, slug: str, base: str = "develop", ...) -> dict` → `{"branch": "34-x"}`；依序 `git checkout base`、`git pull origin base`、`git checkout -b <branch>`
  - `create_pr(provider, title, body, head, base="develop", ...) -> dict`
  - `merge_pr(provider, number: int, cleanup_local: bool = True, ...) -> dict` → `{"merged": number, "branch": head, "remote_deleted": bool, "local_cleaned": bool}`
  - `close_issues(provider, numbers: list[int], ...) -> list[int]`、`close_prs(provider, numbers: list[int], ...) -> list[int]`
  - `create_sync_pr(provider, issues: list[int], ...) -> dict`：標題固定 `chore: sync develop changes to main`、head `develop`、base `main`、body 為每行一個 `Closes #N`；`issues` 為空丟錯

- [ ] **Step 1: 寫失敗測試**（`fake_run` + 假 `Provider` 物件，記錄呼叫）
  - `start_feature_branch(p, 34, "add-x")`：git 呼叫依序為 `["git","checkout","develop"]`、`["git","pull","origin","develop"]`、`["git","checkout","-b","34-add-x"]`；slug 不合法時**沒有**任何 git 呼叫
  - `create_issue` 標題不合法時 provider 未被呼叫
  - **Review Focus 3**：`view_pr` 回 head 為 `"develop"`、`"main"`、`"feature/x"` 時，`merge_pr` 丟 `GitPlatformError`，且 provider.merge_pr 與所有 git 刪除指令皆未呼叫
  - head 為 `"34-add-x"`、base `"develop"` 的正常路徑：呼叫順序 provider.merge_pr(7) → `git ls-remote --heads origin 34-add-x`（有輸出）→ `git push origin --delete 34-add-x` → `git checkout develop` → `git pull origin develop` → `git branch -d 34-add-x`；回傳 `remote_deleted` 與 `local_cleaned` 皆 True
  - `cleanup_local=False`：不出現 checkout／pull／branch -d，`local_cleaned` 為 False
  - **Review Focus 4**：`git ls-remote --heads origin 34-add-x` 輸出為空字串 → 不呼叫 `git push origin --delete`，`remote_deleted` 為 False，整體不丟錯
  - `create_sync_pr(p, [34, 35])` → provider.create_pr 收到 body `"Closes #34\nCloses #35"`、head `develop`、base `main`
  - `detect_repo`：default branch `"master"` 時 `warnings` 非空；`ls-remote` 退出碼 2（fake 丟 `GitPlatformError` 且 `ls-remote` 以 `ok_codes=(0,2)` 呼叫、輸出空）→ `has_develop` False
- [ ] **Step 2: 執行確認失敗**
- [ ] **Step 3: 實作**；merge 前一律用 `provider.view_pr(number)` 取得 `head`／`base`，先驗證再 merge；本地 `git branch -d`（小寫 d，不用 `-D`）。
- [ ] **Step 4: 執行確認通過**
- [ ] **Step 5: Commit** — `feat: add workflow layer with convention enforcement`

---

### Task 7: MCP server 與 CLI 入口

**Files:**
- Create: `git_platform_mcp/server.py`、`cli.py`、`tests/test_server.py`

**Interfaces:**
- Consumes: `workflow.*`、`remote.detect_remote`、`GitHubProvider`
- Produces:
  - `build_server() -> MCPServer`（名稱 `git-platform`）
  - `provider_for(cwd: str | None) -> tuple[Provider, RemoteInfo]`：github → `GitHubProvider(info.path, cwd)`；gitlab → `GitPlatformError("GitLab support is not implemented yet (phase 2)")`
  - 工具（名稱即函式名，皆含 `cwd: str | None = None`）：`detect_repo`、`create_issue(title, body)`、`start_feature_branch(issue, slug, base="develop")`、`create_pr(title, body, head, base="develop")`、`merge_pr(number, cleanup_local=True)`、`close_issues(numbers)`、`close_prs(numbers)`、`create_sync_pr(issues)`、`list_issues(state="open", labels=None, limit=30)`、`view_issue(number)`、`list_prs(state="open", limit=30)`、`view_pr(number)`、`pr_checks(number)`、`pr_comments(number)`
  - `cli.main(argv: list[str] | None = None) -> int`：無參數 → `build_server().run()`（stdio）；`doctor` → Task 8 的檢查；未知子指令 → 印用法、回傳 2

- [ ] **Step 1: 寫失敗測試**（`asyncio.run`；SDK 的 `list_tools()`／`call_tool()` 在工具丟錯時會 raise `ToolError`，不是回傳 error 結果）
  - `test_all_tools_registered`：`{t.name for t in await build_server().list_tools()}` 等於上列 14 個名稱
  - `test_every_tool_accepts_cwd`：每個工具的 input schema `properties` 含 `cwd`
  - `test_gitlab_remote_gives_clear_error`：monkeypatch `server.detect_remote` 回 gitlab 的 `RemoteInfo`，`call_tool("detect_repo", {})` raise 的 `ToolError` 訊息含 `not implemented`
  - `test_no_origin_gives_clear_error`：monkeypatch `server.detect_remote` 丟 `GitPlatformError("no origin remote")` → 同一訊息傳出（對應 Review Focus 1，串到工具層）
- [ ] **Step 2: 執行確認失敗**
- [ ] **Step 3: 實作**；工具函式只做「解 provider → 呼叫 workflow → 回傳」，不放邏輯；`cli.main` 的入口用 `raise SystemExit(main())`。
- [ ] **Step 4: 驗證** — `pytest -v` 全綠；再以真實 stdio 做冒煙測試：
  `printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"t","version":"0"}}}' | git-platform-mcp`，輸出為含 `serverInfo` 的 JSON-RPC 回應（若 SDK 要求的 protocolVersion 不同，依其錯誤訊息調整）。
- [ ] **Step 5: Commit** — `feat: add MCP server exposing GitHub workflow tools`

---

### Task 8: doctor、安裝腳本、README

**Files:**
- Create: `git_platform_mcp/doctor.py`、`install.sh`、`README.md`、`tests/test_doctor.py`、`tests/test_install_sh.py`

**Interfaces:**
- Consumes: `runner.run`、`INSTALL_HINTS`
- Produces:
  - `@dataclass class Check: name: str; ok: bool; detail: str; hint: str | None`
  - `run_checks(which=shutil.which, run=runner.run) -> list[Check]`：檢查 `git`、`gh`、`claude` 是否存在，以及 `gh auth status` 是否成功（`gh` 不存在時登入檢查標為失敗並提示先安裝）
  - `format_report(checks: list[Check]) -> str`
  - `install.sh`：檢查 `git`、`gh`、`pipx`、`claude`；缺少者**只印出安裝指令**（Ubuntu 的 apt 指令寫在腳本內，`sudo` 只出現在印出的文字，不執行），有缺少就以非零結束且不做後續步驟；齊全時 `pipx install --force "$(dirname "$0")"`，若 `claude mcp get git-platform` 失敗才 `claude mcp add --scope user git-platform -- git-platform-mcp`；最後印出 `! gh auth login` 提示並執行 `git-platform-mcp doctor`

- [ ] **Step 1: 寫失敗測試**
  - `test_doctor`：`which` 全回路徑、`run` 成功 → 全部 `ok`；`which("gh")` 回 `None` → `gh` 與登入兩項 `ok=False` 且 `hint` 非空；`gh auth status` 丟 `GitPlatformError` → 登入項 `ok=False`、`hint` 含 `gh auth login`；`format_report` 含每項名稱
  - `test_install_sh`（subprocess 執行 `bash install.sh`，環境 `PATH` 指到只含 `bash`、`dirname` 的暫存 bin 目錄）：輸出含 `sudo apt` 與 `gh`，退出碼非零，且暫存 bin 內的假 `pipx`（若放）**未被呼叫**；另測 `bash -n install.sh` 語法通過
- [ ] **Step 2: 執行確認失敗**
- [ ] **Step 3: 實作** `doctor.py`、`install.sh`（`chmod +x`）、`README.md`（安裝流程：clone → `./install.sh` → `! gh auth login` → `git-platform-mcp doctor`；工具清單；第一階段僅 GitHub；若根目錄 `README.md` 有套件清單，以相同格式加一列）。
- [ ] **Step 4: 驗證** — `pytest -v` 全綠；`shellcheck install.sh`（若未安裝則略過並在 PR 註明）；本機執行 `./install.sh` 與 `git-platform-mcp doctor`，輸出顯示 git／gh／claude／登入皆 ok
- [ ] **Step 5: Commit** — `feat: add doctor command, install script and README`

---

### Task 9: 實機驗證與收尾（需使用者參與）

**Files:** 無程式碼異動（若發現問題，回到對應 Task 補測試再修）

- [ ] **Step 1: 向使用者要一個拋棄式 GitHub 測試 repo**（建議 private、有 `main` 與 `develop`）；**未取得前不執行後續步驟**，也不自行建立 repo
- [ ] **Step 2: 註冊 MCP 並在該 repo 目錄的新 session 實測**：`detect_repo` → `create_issue` → `start_feature_branch` → 手動 commit/push → `create_pr` → `pr_checks`／`pr_comments`／`view_pr` → `merge_pr`（確認遠端與本地 branch 皆被清掉）→ `create_sync_pr` → `close_prs`／`close_issues`；另試 `create_issue` 傳中文標題、`merge_pr` 傳 head 為 `develop` 的 PR，皆應被拒絕。把每個工具的實際結果記錄給使用者
- [ ] **Step 3: 全套 `pytest -v`、`git status --short` 確認只有預期檔案**
- [ ] **Step 4: 以 `/github-flow` Step 6 開 PR 到 `develop`**，body 用 `Refs #34` 並註明「第一階段（GitHub）；GitLab 留待第二階段」；merge 前等使用者確認
- [ ] **Step 5: 在 issue #34 留言**：第一階段完成、第二階段（GitLab provider、`glab` 前置檢查、`doctor` 加 `glab`）待辦

---

## Self-Review

- **Spec coverage**：套件結構／FastMCP→MCPServer 更正（Task 1、7）、provider 抽象與 URL 判斷（3、4）、寫入工具 7 個＋`detect_repo`（6、7）、唯讀 6 個（5、7）、工作流程慣例（2、6）、錯誤處理（1、7）、前置作業 `doctor`＋不 sudo 的腳本（8）、驗證方式（各 Task 單元測試 + Task 9 手動）。GitLab 與 `glab` 相關項目**刻意不在本計畫**（第二階段）。
- **型別一致**：`RemoteInfo`、`Provider` 方法簽名、`workflow` 回傳 dict 鍵名在 Task 3–7 一致；`view_pr` 的 `head`／`base` 鍵由 Task 5 產生、Task 6 使用。
- **比例**：以簽名、測試名與斷言取代函式本體。
- **已知假設（我的決定）**：`pr_checks` 的 `ok_codes=(0,1,8)` 與 `no checks reported` 字串取自 `gh` 行為，Task 9 實機驗證；MCP 協定冒煙測試的 `protocolVersion` 可能需依 SDK 調整。
