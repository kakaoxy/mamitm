# mamitm 项目深度审查报告

> 审查日期：2026-10-11
> 审查方式：静态代码审查 + 测试运行验证 + Git 历史核查
> **零侵入声明**：本次审查未修改任何业务逻辑代码、未改动任何运行中功能；仅新增本报告文档。审查过程中运行的测试为只读验证（229 个测试全部通过，耗时 57s）。

---

## 目录

1. [项目概览](#1-项目概览)
2. [架构现状评估](#2-架构现状评估)
3. [发现汇总与优先级矩阵](#3-发现汇总与优先级矩阵)
4. [详细发现与改进建议](#4-详细发现与改进建议)
5. [迭代路线图](#5-迭代路线图)
6. [附录：审查方法与范围](#6-附录审查方法与范围)

---

## 1. 项目概览

**项目定位**：基于 mitmproxy 的多渠道房源数据抓取插件。拦截微信小程序/移动端 API 响应，提取贝壳、太平洋、兔博士（网签）、我爱我家四个渠道的房源数据，去重后写入 CSV 并异步推送至远端 API。另含 `chrome.js`（Tampermonkey 用户脚本，浏览器端贝壳数据收集器，1206 行）。

**技术栈**：Python 3.13（uv 管理）+ mitmproxy 12.x + urllib3/certifi（子进程推送）+ python-dotenv。

**代码规模**：Python 业务代码约 1800 行（不含测试），测试 12 个文件 / 229 个用例，全部通过。

**目录结构**：

```
mamitm/
├── main.py                  # mitmproxy Addon 入口
├── config.py                # 环境变量配置
├── interfaces.py            # DataSource 抽象接口（ABC）
├── base_source.py           # 数据源通用基类
├── data_source_manager.py   # 数据源管理器（路径正则匹配）
├── utils.py                 # BoundedSet / BufferedCsvWriter
├── sources/                 # 4 个数据源实现 + 注册器
├── services/                # HouseService / field_converter
├── pusher/                  # ApiPusher / AsyncPushWorker / DataPushService
├── tests/                   # 229 个单元测试
├── chrome.js                # Tampermonkey 用户脚本（独立客户端）
└── history/                 # 历史 CSV 数据（已 gitignore）
```

**已有良好实践（值得保持）**：

- 数据源注册器模式（装饰器自动注册），新增数据源仅需 1 个文件
- 异步推送（队列 + 后台线程），主线程不被网络延迟阻塞
- BoundedSet 有界去重，内存可控
- CSV 缓冲写入，I/O 次数降低 50 倍
- 子进程隔离推送，规避了 Windows 下 mitmproxy 与 OpenSSL 的冲突（`pusher/api_pusher.py` 中有清晰的根因注释）
- TLS 校验开启（`ssl.CERT_REQUIRED`），未发现跳过证书验证的代码
- `.env` 已 gitignore，API Key 未硬编码、历史上从未提交过（已核查 git 全量历史）
- 测试覆盖核心逻辑，229 用例全部通过

---

## 2. 架构现状评估

### 2.1 数据流

```
手机/小程序 → mitmproxy(8080, upstream 7897)
                │ response(flow)
                ▼
        DataSourceManager（路径正则匹配 → 数据源）
                │ extract_houses()
                ▼
        HouseService（字段提取/规范化/去重 BoundedSet）
           │                │
           ▼                ▼
    AsyncPushWorker     BufferedCsvWriter
    (队列→后台线程→         (缓冲 50 条
     子进程 urllib3         批量落盘)
     → 远端 API)
```

### 2.2 架构评价

项目在 `.trae/specs/refactor-architecture/spec.md` 记录的上一轮架构重构质量较高：接口统一为 ABC、全局状态消除、推送异步化、去重有界化均已落地且与 spec 一致。当前架构分层清晰（sources / services / pusher 职责分离），可扩展性良好。

主要遗留问题集中在三处：

1. **依赖/工具链与实际运行环境脱节**（详见 D1，本次审查发现的最高优先级问题之一）
2. **推送链路的健壮性细节**（失败记录配对错位、id() 作重试键）
3. **无宿主过滤的路径匹配**（存在误捕获他站流量的可能）

---

## 3. 发现汇总与优先级矩阵

优先级定义：**P0** = 尽快处理（影响正确性/可复现性/安全）；**P1** = 近期迭代；**P2** = 择机优化；**P3** = 长期演进。

成本定义：**S** = < 0.5h；**M** = 0.5~2h；**L** = 0.5~2 天；**XL** = > 2 天。

| ID | 维度 | 问题摘要 | 优先级 | 预期收益 | 成本 |
|----|------|---------|--------|---------|------|
| D1 | 依赖 | pytest/coverage 未声明，测试实际运行在全局 Anaconda Python 3.12 | **P0** | 环境可复现，测试与生产同版本 | S |
| R1 | 可靠性 | 推送失败时 errors 与 failed_records 可能错位配对 | **P0** | 避免认证失败误判、重试计数错乱 | S |
| D2 | 依赖 | requests 为直接依赖但生产已不使用；urllib3/certifi 被子进程直接 import 却只是传递依赖 | P1 | 依赖清单反映真实使用 | S |
| S1 | 安全 | 缺少 `.env.example`；密钥无脱敏日志规范 | P1 | 降低配置门槛与泄露风险 | S |
| S2 | 安全 | `.coverage` 二进制、空 `.vscode/settings.json` 被 git 跟踪（仓库托管于 GitHub） | P1 | 仓库干净，避免泄露本地信息 | S |
| S3 | 安全 | chrome.js `@connect *` 允许向任意域名发送数据 | P1 | 收紧数据外发范围 | S |
| R2 | 可靠性 | AsyncPushWorker 以 `id(record)` 做重试计数键，依赖对象存活期假设 | P1 | 消除隐性脆弱点 | S |
| R3 | 可靠性 | 数据源匹配无 Host 过滤，泛化路径（如 `/house/list`）可能误捕获他站 | P1 | 消除误采集风险 | M |
| R4 | 可靠性 | 去重状态不持久化，重启后重复推送/写盘；BoundedSet 淘汰后重复数据回流 | P1 | 断点续传、数据完整 | M |
| D3 | 工具链 | 无 lint/format/类型检查配置 | P1 | 代码风格统一、提前捕获缺陷 | M |
| M1 | 质量 | 死代码：`write_to_csv_file`、`Config.LOG_*`、`main._options` | P2 | 降低认知负担 | S |
| M2 | 质量 | `main.py` 使用 `__import__('json')` 反模式 | P2 | 可读性 | S |
| M3 | 质量 | `extract_field_value() -> str` 类型注解失实（实际返回 list/原始对象） | P2 | 类型可信，IDE/检查器有效 | M |
| M4 | 质量 | 魔法字符串（状态"在售"/"成交"、中文列名）散落各处 | P2 | 防拼写漂移、便于重构 | M |
| M5 | 质量 | 测试为 unittest 风格 + 12 处 `sys.path.append` hack，无 conftest.py | P2 | 测试基建统一 | M |
| M6 | 质量 | `rabbit.py` target path 缺前导斜杠，与其他源不一致 | P2 | 一致性 | S |
| R5 | 可靠性 | `configure()` 为空，mitmproxy 选项热更新不生效（需重启） | P2 | 配置即改即用 | M |
| P1 | 性能 | 每批次推送 spawn 新 Python 子进程（Windows 下 ~200-500ms 启动开销） | P2 | 高频小批量场景延迟降低 | M |
| P2 | 性能 | 主线程（mitmproxy 事件循环）内做 JSON 解析+字段提取，大批次可能拖慢代理转发 | P2 | 代理无感延迟 | M |
| P3 | 性能 | 响应体无大小上限即全量 decode | P3 | 内存防护 | S |
| A1 | 架构 | 数据源字段提取可声明化（field_mapping 全量化） | P3 | 新增数据源成本进一步降低 | L |
| A2 | 架构 | 去重存储演进为 SQLite（持久化 + 查询能力） | P3 | 与 R4 合并实施 | L |
| A3 | 架构 | chrome.js 与 Python 端字段转换逻辑重复，无共享 schema | P3 | 两端数据契约一致 | L |
| A4 | 工程化 | 无 CI（仓库有 GitHub remote）、无 pre-commit | P2 | 提交质量门禁 | M |
| D4 | 文档 | README 仅 1 行启动命令，缺环境变量/架构/使用说明 | P2 | 上手成本低 | M |

---

## 4. 详细发现与改进建议

### 4.1 依赖管理与开发体验

#### D1【P0】测试运行环境与项目环境脱节

**现象**（已实测验证）：

- `pyproject.toml` 未声明 pytest/coverage，`uv.lock` 中也没有 pytest
- `.venv`（Python 3.13）中实际没有 pytest：`uv run python -c "import pytest"` 报 `ModuleNotFoundError`
- 但 `uv run pytest tests/` 能跑通 —— 因为 `pytest.exe` 来自 **全局 Anaconda**（`C:\Users\Bugco\anaconda3\Scripts\pytest.exe`，pytest 8.0.0，Python 3.12）
- 佐证：`tests/__pycache__` 与 `pusher/__pycache__` 中同时存在 `cpython-312` 和 `cpython-313` 两套 `.pyc`

**风险**：测试与生产（3.13 venv）不同解释器、不同依赖版本；换一台机器或重装环境后测试直接不可运行；`.coverage` 文件是 3.12 环境的产物。

**操作指引**：

1. 在 `pyproject.toml` 中添加开发依赖组（PEP 735，uv 原生支持）：

   ```toml
   [dependency-groups]
   dev = [
       "pytest>=8.0",
       "pytest-cov>=5.0",
   ]
   ```

2. 运行 `uv sync`（dev 组默认安装），之后统一用 `uv run pytest tests/` —— 此时 pytest 来自项目 venv（3.13）
3. 清理历史产物：删除各 `__pycache__` 下的 `cpython-312` 文件与根目录 `.coverage`（见 S2）
4. 验证：`uv run python -c "import pytest, sys; print(sys.version)"` 应输出 3.13

**预期收益**：测试/生产同环境，`uv sync` 一条命令即可在新机器复现全部开发依赖。
**实施成本**：S（约 15 分钟）。

#### D2【P1】依赖清单与真实使用不符

**现象**：生产代码已全部改用子进程 `urllib3 + certifi` 推送（`pusher/api_pusher.py`），`requests` 仅剩测试文件引用（`tests/test_api_pusher.py:70,84` 用它的异常类型做 mock）。同时子进程直接 `import urllib3` / `import certifi`，但二者只是 requests 的传递依赖——若未来移除 requests，子进程推送将直接崩坏。

**操作指引**：

```toml
dependencies = [
    "mitmproxy>=12.2.0",
    "python-dotenv>=1.0.0",
    "urllib3>=2.0",      # 子进程推送直接使用，显式声明
    "certifi>=2024.0",   # 同上
]

[dependency-groups]
dev = [
    "pytest>=8.0",
    "pytest-cov>=5.0",
    "requests>=2.31.0",  # 仅测试引用
]
```

**预期收益**：依赖图真实化，避免"删了 requests 推送静默崩坏"的隐患。
**实施成本**：S。

#### D3【P1】缺少代码质量工具链

**现象**：无 ruff/flake8/black/mypy 任何配置；代码中存在双倍空行（`config.py`）、超长函数等风格不一致问题。

**操作指引**：

1. `pyproject.toml` 添加：

   ```toml
   [tool.ruff]
   line-length = 100
   target-version = "py313"

   [tool.ruff.lint]
   select = ["E", "F", "W", "I", "B", "UP", "SIM"]

   [tool.mypy]
   python_version = "3.13"
   check_untyped_defs = true
   ```

2. dev 组加 `"ruff"`、`"mypy"`，先跑 `uv run ruff check . --statistics` 看存量问题，按量决定是否配置 ignore 清单渐进收敛。

**预期收益**：统一风格、静态捕获 bug（如未使用变量、可疑比较）。
**实施成本**：M（配置 S，存量清理视结果 0.5~2h）。

#### D4【P2】文档与配置样例缺失

**操作指引**：

1. 新建 `.env.example`（不含真实值）：

   ```ini
   API_PUSH_URL=http://127.0.0.1:8000/api/v1/push
   API_KEY=
   MAX_BATCH_SIZE=1000
   PUSH_TIMEOUT=30
   PUSH_RETRY_TIMES=3
   BATCH_RETRY_TIMES=3
   ENABLE_PUSH=true
   ```

2. 扩充 README：启动方式（start.bat / toggle_proxy.bat 说明）、环境变量表、数据源接入指南（引用 `.trae/specs` 中的架构说明）、chrome.js 安装与配置方法。

**成本**：M。

---

### 4.2 安全性

#### S1【P1】密钥管理规范化

**现状**：`.env` 中存有真实 API Key（已 gitignore，git 全量历史核查未发现泄露，✅ 良好）。`chrome.js` 无硬编码密钥（✅）。子进程通过 stdin 传递密钥（✅ 命令行参数会暴露在进程列表，当前方案安全）。

**待改进**：

1. 补 `.env.example`（见 D4）
2. 日志脱敏规范：当前代码无密钥落日志，建议在 code review 清单中固化"禁止记录 API_KEY"约定；可在 `ApiPusher.__init__` 增加对 `repr` 误用的一道防线（例如日志工具函数统一过滤）
3. **密钥轮换建议**：本机 `.env` 曾被多个 AI 工具/编辑器上下文读取过（本次审查亦读入），若怀疑有扩散风险，建议在服务端轮换一次密钥——成本低、消除不确定性

**成本**：S。

#### S2【P1】Git 跟踪了非源码产物

**现象**：`.coverage`（52KB 二进制）与空的 `.vscode/settings.json`（`{}`）被 git 跟踪；`.gitignore` 中 `*.csv` 重复出现两次。

**风险**：仓库托管于 GitHub（`github.com/kakaoxy/mamitm`），二进制产物会泄露本地绝对路径等信息，且持续产生无意义 diff。

**操作指引**：

```powershell
git rm --cached .coverage
# .gitignore 中：删除重复的 *.csv，追加一行 .coverage
git commit -m "chore: untrack coverage artifact"
```

**成本**：S。

#### S3【P1】chrome.js 放开发送目标

**现象**：`chrome.js` 用户脚本头部 `@connect *`，配合 GM_xmlhttpRequest 意味着脚本可向任意域名发送采集到的数据。当前 pushUrl 由用户在配置面板填写，风险可控，但通配符扩大了误配置/恶意修改的影响面。

**操作指引**：将 `@connect *` 替换为实际需要的域，如：

```
// @connect fangmengchina.com
// @connect localhost
```

若 pushUrl 需要灵活配置，至少在 README 说明该权限的含义。

**成本**：S。

#### S4【P2】推送重试的幂等性

**现象**：`ApiPusher._make_request_with_retry` 在网络异常/超时时重试整个 POST。若第一次请求实际已达服务端（响应丢失），重试会造成重复推送。

**操作指引**：确认服务端是否按 `数据源 + 房源ID` 幂等去重；若不是，可在请求体中附加批次 UUID，由服务端去重，或改为"先查询后推送"。当前若服务端已按房源 ID 去重则无需改动。

**成本**：S（确认）/ M（改造）。

---

### 4.3 正确性与可靠性

#### R1【P0】推送失败记录配对可能错位

**位置**：[pusher/api_pusher.py#L263-L275](../pusher/api_pusher.py#L263-L275) 与 [pusher/async_push_worker.py#L139](../pusher/async_push_worker.py#L139)

**问题**：`_parse_success_response` 中，`errors` 由全部 `raw_errors` 构建，但 `failed_records` 只回填 index 合法（`0 <= idx < len(records)`）的记录。当服务端返回某条 error 的 index 越界/-1 时，`errors` 与 `failed_records` 数量不一致。而 `AsyncPushWorker._process_records` 用 `zip(result.errors, result.failed_records)` 逐位配对来判定"认证失败不重试"和"重试计数"——错位后会把 A 记录的失败原因安到 B 记录头上，可能出现：可重试的记录被当作认证失败丢弃，或认证失败的记录被无意义重试。

代码注释声称"errors 与 failed_records 顺序对齐（见 ApiPusher 实现）"，但该对齐仅在没有非法 index 时成立，属于隐式脆弱契约。

**操作指引**（推荐方案 A，改动最小）：

- 方案 A：在 `AsyncPushWorker` 中放弃 `zip` 配对，改为遍历 `result.failed_records` 并从 `result.errors` 按 index 建立查找映射：

  ```python
  # _parse_success_response 返回时保证 failed_records[i] 与 errors[i] 严格一一对应：
  # 在 api_pusher.py 中改为：
  failed_records, aligned_errors = [], []
  for e in raw_errors:
      idx = e.get("index", -1)
      err = PushError(idx, e.get("source_property_id", "N/A"), e.get("reason", "Unknown"))
      errors.append(err)
      if isinstance(idx, int) and 0 <= idx < len(records):
          failed_records.append(records[idx])
          aligned_errors.append(err)   # 只保留能配对的部分
  # PushResult(errors=errors, failed_records=failed_records)
  # AsyncPushWorker 改为 zip(result.failed_records, aligned_errors) —— 或直接让 PushResult 携带配对结果
  ```

- 方案 B：`PushResult` 增加 `failed_pairs: List[Tuple[PushError, Dict]]` 字段，在构建处一次配对，彻底消灭跨模块 zip。

配套：在 `tests/test_async_push_worker.py` 增加一个"服务端返回非法 index"的用例锁定行为。

**预期收益**：消除认证误判与重试计数错乱，失败统计准确。
**成本**：S~M（含测试）。

#### R2【P1】`id(record)` 作为重试计数键

**位置**：[pusher/async_push_worker.py#L119-L123](../pusher/async_push_worker.py#L119-L123)

**问题**：以 CPython 对象内存地址为键，正确性依赖"全程保留同一引用"的实现细节（注释已自述）。任何未来的浅拷贝/重建 dict 改动都会让重试计数失效，且 id 复用风险理论上存在（当前缓冲持有引用所以安全，但这是靠约定而非机制保证）。

**操作指引**：以业务键替代——`(record.get("数据源"), record.get("房源ID"))` 二元组作键；或定义轻量包装：

```python
@dataclass
class RetryableRecord:
    record: Dict[str, Any]
    retries: int = 0
```

重试缓冲直接存 `RetryableRecord`，计数随对象走，不再依赖 id()。

**成本**：S。

#### R3【P1】数据源匹配缺少 Host 过滤

**位置**：[data_source_manager.py#L43-L56](../data_source_manager.py#L43-L56)、[main.py#L101-L105](../main.py#L101-L105)

**问题**：`response()` 对代理上**所有** HTTP 响应做路径匹配，而太平洋等数据源的路径相当泛化（`/house/list`、`/api/house/search`）。任何网站的 JSON 响应只要路径含这些子串、且恰好有 `data.list` 之类的结构，就可能被误提取并推送/落盘。

**操作指引**：

1. `DataSource` 接口新增 `get_target_hosts() -> List[str]`（如贝壳小程序的 API 域名），正则模式改为 `host` 与 `path` 联合匹配：

   ```python
   # 构建时：(?P<...>) 按源分组，或维护 host_re + path_re 两个编译正则
   def get_data_source_by_path(self, host: str, path: str) -> Optional[DataSource]:
       ...
   ```

2. `main.py response()` 中传入 `flow.request.host`（或 `pretty_host`）。
3. 未配置 host 的数据源可保持现状（仅 path），渐进补全。

**预期收益**：消除跨站误采集，同时减少无谓的正则扫描。
**成本**：M（接口 + 4 个源 + 测试）。

#### R4【P1】去重状态不持久化

**现象**：`processed_ids`（BoundedSet）仅存内存：进程重启后历史数据会被再次推送/写盘；容量 100,000 淘汰后，旧 ID 重复流入也会重复推送（设计权衡已在 spec 记录）。

**操作指引**（分两步，先低成本止血）：

1. **启动预热**：`_ensure_initialized` 时扫描 `history/` 最新 CSV（或指定文件）的 `数据源+房源ID` 两列灌入 BoundedSet——零新依赖，解决大部分重启重复问题
2. **长期方案**（合并 A2）：改用 SQLite（`sqlite3` 标准库，无新依赖），`INSERT OR IGNORE` 天然持久化 + 容量无限 + 可查询；BoundedSet 保留为内存热点缓存

**成本**：M（步骤 1）/ L（步骤 2）。

#### R5【P2】mitmproxy 选项热更新不生效

**位置**：[main.py#L53-L55](../main.py#L53-L55)

**现象**：`configure()` 为空 `pass`，所有配置在首次请求时经 `_ensure_initialized` 固化。运行中通过 mitmproxy 控制台修改 `enable_push` / `api_url` / `csv_file` 均不生效。

**操作指引**：在 `configure()` 中比对 `updated` 集合，对 `enable_push` 变更做 worker 启停、对 `api_url` 变更重建 push_service（注意线程安全：这些操作都在 mitmproxy 主线程，安全）。

**成本**：M。

---

### 4.4 代码质量与可维护性

#### M1【P2】死代码清理

| 位置 | 内容 | 说明 |
|------|------|------|
| [utils.py#L91-L121](../utils.py#L91-L121) | `write_to_csv_file()` | 已被 `BufferedCsvWriter` 取代，无任何调用方 |
| [config.py#L77-L82](../config.py#L77-L82) | `LOG_LEVEL` / `LOG_FORMAT` / `LOG_DATE_FORMAT` | 全项目无 `basicConfig`，mitmproxy 自管日志，这三个配置从未生效 |
| [main.py#L29](../main.py#L29) | `self._options = None` | 赋值后从未读取 |
| [pusher/data_push_service.py#L30-L54](../pusher/data_push_service.py#L30-L54) | `push_from_csv()` | 生产链路未调用（仅测试）——二选一：删除并同步删测试，或保留并在 docstring 注明"手动补推工具" |

**操作指引**：逐项确认无调用后删除（`Grep` 验证），同步删除 `tests/test_data_push_service.py` 中对应用例。`config.get_env_int` 中的 `print` 顺手改为 `logging.warning`。

**成本**：S。

#### M2【P2】`__import__('json')` 反模式

**位置**：[main.py#L90](../main.py#L90)

**操作指引**：文件顶部 `import json`，改为 `json.loads(content)`。

**成本**：S。

#### M3【P2】接口类型注解失实

**现象**：`DataSource.extract_field_value(...) -> str`，但贝壳/我爱我家的"图片链接"返回 `list`，兔博士返回原始对象（int 等）。下游用 `isinstance(val, list)` 专门兼容——类型系统形同虚设。

**操作指引**：将注解改为 `-> Any`（诚实），或引入 `Union[str, list, Any]`；更彻底的方案是拆分出 `extract_images()` 之类的专用方法（可与 A1 声明化一起做）。`mypy`（D3）上线后此类问题会被自动暴露。

**成本**：M。

#### M4【P2】魔法字符串收敛

**现象**：`"在售"` / `"成交"` 状态、中文列名（`"房源ID"`、`"挂牌价"` 等）在 sources/services/pusher 至少 6 个文件中重复。

**操作指引**：新建 `constants.py`：

```python
from enum import Enum

class HouseStatus(str, Enum):
    ON_SALE = "在售"
    DEALT = "成交"

class Field:
    SOURCE = "数据源"
    HOUSE_ID = "房源ID"
    ...
```

分批替换，先改状态枚举（涉及判断逻辑，收益最高）。

**成本**：M。

#### M5【P2】测试基建统一

**现象**：12 个测试文件均以 `sys.path.append(...)` hack 导入；风格为 unittest 类 + pytest 运行器混用；无 `conftest.py`。

**操作指引**：

1. `pyproject.toml` 添加：

   ```toml
   [tool.pytest.ini_options]
   pythonpath = ["."]
   testpaths = ["tests"]
   ```

2. 删除所有测试文件头部的 `sys.path.append` 两行（pytest ≥ 7 支持 `pythonpath` 选项）
3. 新增公共 fixture（如临时 CSV、样例响应）到 `tests/conftest.py`，逐步迁移 unittest 类为 pytest 函数式（可渐进，不必一次改完）

**成本**：M（第 1、2 步仅 S）。

#### M6【P2】数据源实现一致性

- [rabbit.py#L40](../sources/rabbit.py#L40)：target path `"rabbit/v1/deal/searchDeal"` 缺前导 `/`，与其他源不一致（当前靠子串匹配侥幸工作，一旦改为严格匹配即出错）
- [sources/\_\_init\_\_.py](../sources/__init__.py) 导入子模块触发注册，而 [pusher/\_\_init\_\_.py](../pusher/__init__.py)、[services/\_\_init\_\_.py](../services/__init__.py) 一个是注释、一个是空文件——建议统一为空文件或统一 `__all__` 导出

**成本**：S。

#### M7【P2】`PushResult.has_errors()` 语义

**位置**：[pusher/push_result.py#L22-L23](../pusher/push_result.py#L22-L23) —— `has_errors()` 实际返回 `failed > 0`。`errors` 列表与 `failed` 数量可能不一致（见 R1）。建议语义对齐：要么改名为 `has_failed()`，要么以 `len(self.errors) > 0` 为准。

**成本**：S。

---

### 4.5 性能

#### P1【P2】推送子进程按批次冷启动

**现象**：`ApiPusher._run_push_subprocess` 每次推送 spawn 一个新 Python 解释器（Windows 冷启动约 200~500ms + certifi 读取）。当前批大小 1000，一次捕获通常仅 1 个子进程，量级可接受；但若调小批次或数据源增多，开销线性放大。

**操作指引**（按需采用）：

1. **低成本**：`enqueue` 前在 worker 中做小批次合并（如 200ms 窗口聚合），减少 spawn 次数
2. **中成本**：常驻 worker 子进程，通过 stdin 持续接收任务、stdout 回传结果（协议与现在一致，只是进程不退出）；需处理子进程崩溃重启

**收益**：高频小批量场景推送延迟降低 50%+。
**成本**：M。

#### P2【P2】主线程内解析开销

**现象**：`response()` 在 mitmproxy 事件循环线程内完成 JSON 解析、字段提取、记录构建。单批数百条时约几毫秒~几十毫秒，多数场景无感；但代理转发的长尾延迟会叠加。

**操作指引**：如观测到代理卡顿，可将"解析 + 提取 + 去重"整体移入推送 worker（主线程仅入队 `(data_source_name, raw_houses)`）。建议先测量再优化：在 `response()` 首尾计时，日志输出超阈值（如 >10ms）的耗时。

**成本**：M。

#### P3【P3】响应体大小防护

**现象**：[main.py#L89](../main.py#L89) 对匹配路径的响应全量 `decode`，无大小上限。正常 API 响应小，但配合 R3（host 过滤缺失）时，异常大响应可能造成内存尖峰。

**操作指引**：解析前检查 `len(flow.response.content)`，超过阈值（如 10MB）跳过并告警。

**成本**：S。

---

### 4.6 架构演进（长期）

#### A1【P3】数据源声明化

现状是"field_mapping 部分声明 + extract_field_value 大量 if/elif 硬编码"。演进方向：每个字段声明为 `(路径表达式, 类型转换器)` 元组，`BaseDataSource` 提供通用提取循环，`extract_field_value` 仅保留特例。新增数据源从"写一个类"降为"填一张表"。建议在新增第 5 个数据源之前评估实施。

#### A2【P3】去重存储 SQLite 化

与 R4 步骤 2 合并。收益：持久化、无容量上限、可人工查询核对。`sqlite3` 为标准库，无新依赖。注意 BoundedSet 保留为内存缓存层，SQLite 做落盘。

#### A3【P3】两端数据契约统一

chrome.js 的 `convertDetailToPushFormat/convertToPushFormat`（1100~1210 行）与 Python 端 `field_converter` 存在重复的日期规范化、数字清洗逻辑，两端规则漂移时服务端数据质量劣化且难定位。演进：定义一份 JSON Schema（字段名、类型、必填规则），Python 端用于推送前校验、chrome.js 用于采集端校验（或至少作为文档基准）。

#### A4【P3】工程化门禁

仓库已有 GitHub remote，建议：

1. GitHub Actions：`uv sync` → `ruff check` → `uv run pytest`，PR 必过
2. pre-commit（ruff + 基础钩子），本地快速反馈

---

## 5. 迭代路线图

### 第一批：止血（合计约 1.5~2 小时）

| 顺序 | 项 | 优先级 |
|------|-----|--------|
| 1 | D1 测试依赖声明 + 环境归位 | P0 |
| 2 | R1 失败记录配对错位修复（含测试） | P0 |
| 3 | S2 移除 git 跟踪的 `.coverage`；`.gitignore` 去重 | P1 |
| 4 | D2 依赖清单校正 | P1 |
| 5 | M2 `__import__('json')`、M6 前导斜杠、M7 命名语义 —— 三个 S 级小修 | P2 |

### 第二批：加固（约 0.5~1 天）

| 顺序 | 项 | 优先级 |
|------|-----|--------|
| 1 | R2 重试键业务化 | P1 |
| 2 | S1 `.env.example` + 密钥轮换（如需） | P1 |
| 3 | S3 chrome.js 收紧 `@connect` | P1 |
| 4 | R3 Host 过滤 | P1 |
| 5 | R4 步骤 1：启动时从历史 CSV 预热去重集 | P1 |
| 6 | D3 ruff + mypy 上线（渐进清理存量） | P1 |
| 7 | M5 pytest 配置（pythonpath + conftest） | P2 |

### 第三批：优化（约 1~2 天，按需）

- R5 配置热更新、R4 步骤 2 / A2 SQLite 持久化去重
- M1 死代码清理、M3 类型注解修正、M4 常量收敛
- P1 推送子进程合并/常驻、P2 主线程耗时测量
- D4 README 与文档补全、A4 CI + pre-commit

### 长期演进

- A1 数据源声明化、A3 两端契约统一（JSON Schema）
- M8（P3）：将平铺根模块 + 包的混合结构规范为标准包布局——涉及全部 import 改写，建议独立分支专项进行

---

## 6. 附录：审查方法与范围

**审查范围**：全部 Python 源码（main/config/interfaces/base_source/data_source_manager/utils + sources/services/pusher 三包共 15 个业务文件）、测试套件（12 文件）、chrome.js（结构层）、构建配置（pyproject/uv.lock/.gitignore/start 脚本）、git 历史（全量提交中密钥与敏感文件核查）。

**验证手段**：

- 测试全量运行：`229 passed in 57.23s`（注：经查证运行于全局 Anaconda Python 3.12 环境，见 D1）
- 环境核查：`uv pip list`、`Get-Command pytest`、`uv run python -c "import pytest"`
- Git 核查：`git log --all --full-history -- .env`（确认 .env 从未提交）、`git grep` 历史密钥扫描（确认无真实密钥入库，chrome.js 中仅为占位符样式文本）
- 每项发现均给出文件与行号定位，便于复核

**未覆盖范围**：远端 API 服务端逻辑（本项目外）；chrome.js 的逐行审查（仅结构与安全面）；实际抓包运行验证（避免影响运行中业务）。

**优先级与成本评估口径**：收益按"对数据正确性 / 可复现性 / 安全性的影响"排序；成本为单人熟悉本项目后的估计工时，仅供参考。
