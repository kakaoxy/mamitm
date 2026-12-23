# 北新泾商圈接口 Demo

这是一个独立的 `uv` 演示项目，用来最小化验证：

> 输入商圈名称和成交日期，由主机直连接口取得对应的兔博士“网签”成交数据并导出 CSV。

运行时不经过模拟器、mitmproxy 或抓包；但要使用你已经登录的 App 会话（保存在本地 `.env`，不打日志、不提交 Git）。本项目与根目录现有采集代码隔离，未修改根项目代码。

## 运行

```powershell
cd api-demo
uv sync
uv run python main.py --area 北新泾 --date 2026-10-31
```

在根目录也可以用：

```powershell
uv run --directory api-demo python main.py --area 北新泾 --date 2026-10-31
```

默认输出到 `api-demo/output/北新泾_2026-10-31.csv`（UTF-8 BOM，Excel 可直接打开）。

## 本地配置

复制 `.env.example` 为 `.env`，填入当前登录态的三个值：

| 环境变量 | 用途 |
|---|---|
| `RABBIT_TBS_TOKEN` | App 会话的 `TBSAccessToken` |
| `RABBIT_CLIENT_ID` | 同一会话所用的 `clientId` |
| `RABBIT_CUSTOMER_ID` | 同一会话所用的 `customerId` |

`RABBIT_APP_VERSION` 可选，默认 `12.11.29`。本工作区已生成一个被 `.gitignore` 排除的 `api-demo/.env` 用于本次验证。令牌和标识属于凭据，不要提交、截图或粘贴到 issue；失效时需按自己的授权重新获取。

## 最小流程

1. `GET /estimate/customer/house/areaList`：按名称查上海商圈 ID。例如“北新泾”解析为长宁区的 `targetId=5486`。
2. `GET /rabbit/v1/deal/searchDeal`：从第 1 页按日期倒序读取，校验 `resultCode=0`、`hasPermission=true` 且价格/面积未打码。
3. 客户端按目标日期筛选；整页最早日期早于目标日期后才停止，因为同一天的记录可能跨页。
4. 对命中记录按 `bargainId` 去重，按现有网签字段口径整理（面积优先用成交价 / 签约单价计算）。
5. 写出 CSV。

## CSV 字段

`数据源`、`房源ID`、`状态`、`小区名`、`室`、`楼层`、`面积`、`成交价`、`成交时间`、`房源描述`、`城市ID`、`行政区`、`商圈`。

## 验证样例与边界

- 本次实测（2026-12-23）：`--area 北新泾 --date 2026-10-31` 扫描 5 页、接口返回 150 条，当前接口在目标日期有 8 条唯一记录，已导出到 `output/北新泾_2026-10-31.csv`。
- 根目录 2026-12-17 的旧采集快照在同一日期有 18 行；当前 8 个房源 ID 都能在旧快照找到，其中 5 条的 13 列完全一致，另 3 条的 `室` 在旧快照为 2、当前接口原值为 1。旧快照另有 10 行旧编号记录未在当前接口出现。接口数据会变化，不能用旧文件行数作为本次验收标准。
- 这是单人单商圈的最小演示，不是生产爬虫：不含登录续期、定时任务、并发/限流、历史全量对账。
- 接口是私有 App 接口，可能变更、限流，仅在账号和业务规则允许时使用；遇到无权限、打码或超过最大页数会报错退出，不写部分结果。
- 不依赖根目录模块或 `.venv`，只使用本目录的 `pyproject.toml`、`uv.lock` 与 `.venv`。
