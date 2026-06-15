# 架构重构 Spec

## Why
项目存在接口设计不一致（Protocol/ABC混用）、全局状态反模式、去重集合内存无限增长、推送阻塞主线程、重复转换逻辑、API Key硬编码、冗余依赖等系统性问题，影响安全性、性能、可维护性和可扩展性。

## What Changes
- **BREAKING**: 统一 `DataSource` 接口为 `ABC` 继承体系，移除 `Protocol` 声明；`RabbitDataSource` 必须继承 `BaseDataSource`
- **BREAKING**: 移除模块级全局变量 `_addon_instance`，改用 mitmproxy 标准 addon 注册方式
- 移除 `pandas` 冗余依赖
- 移除 `config.py` 中 API Key 硬编码默认值，改为启动时校验
- 将 `processed_ids: Set[str]` 替换为有界去重集合 `BoundedSet`
- 将路径匹配从 O(n) 线性扫描优化为编译正则匹配
- 将推送操作从同步阻塞改为异步队列 + 后台线程
- 将 CSV 写入从逐次开关文件改为缓冲写入器
- 抽取 `HouseService` 和 `DataPushService` 中重复的字段转换逻辑为公共模块 `services/field_converter.py`
- 引入数据源注册器模式，替代 `DataSourceManager` 中的硬编码数据源列表
- 添加 `sources/__init__.py` 和 `pusher/__init__.py`
- 统一日志配置，移除 `beike.py` 中的 `logging.basicConfig`
- 补充单元测试，目标覆盖率 >80%

## Impact
- Affected specs: 数据源接口协议、配置管理、去重策略、推送机制、CSV写入策略
- Affected code:
  - `interfaces.py` — 接口定义重写
  - `base_source.py` — 继承关系调整
  - `sources/rabbit.py` — 需继承 BaseDataSource
  - `main.py` — 全局状态消除、推送异步化、去重集合替换
  - `config.py` — API Key 默认值移除、启动校验
  - `data_source_manager.py` — 路径匹配优化、注册器模式
  - `utils.py` — CSV 缓冲写入器
  - `services/house_service.py` — 转换逻辑抽取
  - `pusher/data_push_service.py` — 转换逻辑抽取
  - `pyproject.toml` — 移除 pandas
  - `sources/beike.py` — 移除重复日志配置

## ADDED Requirements

### Requirement: 统一数据源接口为 ABC 继承体系
系统 SHALL 将 `DataSource` 定义为 `ABC` 抽象基类，所有数据源实现（包括 `RabbitDataSource`）MUST 继承 `BaseDataSource`，缺失抽象方法时在实例化阶段即抛出 `TypeError`。

#### Scenario: 数据源未实现必需方法
- **WHEN** 创建一个未实现 `extract_houses` 的数据源子类实例
- **THEN** 抛出 `TypeError`，提示缺少抽象方法

#### Scenario: 正常数据源实例化
- **WHEN** 创建完整实现所有抽象方法的数据源子类实例
- **THEN** 实例化成功，可正常调用所有接口方法

### Requirement: 有界去重集合
系统 SHALL 使用 `BoundedSet` 替代无限增长的 `Set[str]`，默认容量 100,000 条，超出时按 FIFO 淘汰最旧条目，内存占用稳定可控。

#### Scenario: 超出容量时自动淘汰
- **WHEN** 已存储 100,000 个 ID 后新增第 100,001 个
- **THEN** 最旧的 ID 被淘汰，集合大小保持 100,000

#### Scenario: 重复 ID 检测
- **WHEN** 收到已存在的房源 ID
- **THEN** 该条目被正确识别为重复，不重复处理

### Requirement: 异步推送机制
系统 SHALL 将 API 推送操作从主线程移至后台工作线程，通过线程安全队列传递待推送记录，主线程处理延迟 <1ms（推送网络延迟不阻塞流量处理）。

#### Scenario: 推送服务延迟 500ms
- **WHEN** API 推送响应耗时 500ms
- **THEN** 主线程 mitmproxy response 回调耗时 <1ms

#### Scenario: 推送队列满
- **WHEN** 队列已达 max_queue_size 上限
- **THEN** 记录警告日志，丢弃当前批次数据，不阻塞主线程

### Requirement: 编译正则路径匹配
系统 SHALL 在初始化时将所有数据源路径编译为单一正则表达式，路径匹配时间复杂度从 O(n·log n) 降至 O(1)（正则引擎内部优化）。

#### Scenario: 10000 次路径匹配
- **WHEN** 对 10000 次路径查找做基准测试
- **THEN** 正则方式耗时 < 线性扫描耗时的 20%

### Requirement: CSV 缓冲写入
系统 SHALL 使用缓冲写入器，累积到 flush_interval（默认 50 条）或程序退出时批量写入文件，I/O 调用次数减少 50x 以上。

#### Scenario: 单条数据写入
- **WHEN** 仅收到 1 条新房源
- **THEN** 数据暂存缓冲区，不立即写盘

#### Scenario: 缓冲区满
- **WHEN** 缓冲区累积 50 条数据
- **THEN** 自动 flush 到磁盘

### Requirement: 公共字段转换模块
系统 SHALL 在 `services/field_converter.py` 中提供统一的 `to_int`、`to_float`、`clean_value`、`parse_date` 函数，`HouseService` 和 `DataPushService` 均引用此模块，消除重复代码。

#### Scenario: HouseService 使用公共转换
- **WHEN** HouseService 需要将字符串转为整数
- **THEN** 调用 `field_converter.to_int()`，行为与原 `_to_int` 一致

### Requirement: 数据源注册器
系统 SHALL 提供装饰器 `@register_source(name)` 用于自动注册数据源，`DataSourceManager` 通过 `get_all_sources()` 获取所有已注册数据源，新增数据源无需修改 Manager 代码。

#### Scenario: 新增数据源
- **WHEN** 开发者在新文件中创建类并添加 `@register_source("新源")`
- **THEN** DataSourceManager 自动发现并加载该数据源

### Requirement: API Key 安全配置
系统 SHALL 不在源码中包含 API Key 默认值，启动时若 `API_KEY` 环境变量未设置则发出警告日志（不阻止启动，因推送功能可禁用）。

#### Scenario: API_KEY 未设置且推送启用
- **WHEN** 环境变量 API_KEY 为空且 ENABLE_PUSH=True
- **THEN** 记录 WARNING 日志，推送时返回认证失败

#### Scenario: API_KEY 已正确设置
- **WHEN** 环境变量 API_KEY 有值
- **THEN** 正常推送，无警告

## MODIFIED Requirements

### Requirement: mitmproxy addon 注册方式
原方式：模块级全局变量 `_addon_instance` + 顶层 `response()` 函数延迟初始化。
修改为：类方法 `load()` + 模块级 `addons` 列表，符合 mitmproxy 标准 addon 注册协议。

### Requirement: 依赖管理
移除 `pandas>=2.3.3` 依赖，项目无任何代码使用 pandas。

### Requirement: 日志配置
仅在 `main.py` 入口点调用 `logging.basicConfig`，其他模块统一使用 `logging.getLogger(__name__)`，移除 `beike.py` 中的重复配置。

## REMOVED Requirements

### Requirement: DataSource Protocol 声明
**Reason**: Protocol 适用于跨库隐式接口，本项目所有数据源均在项目内，ABC 更合适且能在实例化时检查完整性。
**Migration**: 将 `interfaces.py` 中 `DataSource(Protocol)` 改为 `DataSource(ABC)`，所有抽象方法保留 `@abstractmethod` 装饰器。

### Requirement: 无界 Set 去重
**Reason**: 长时间运行导致内存无限增长，存在 OOM 风险。
**Migration**: 替换为 `BoundedSet`，接口兼容 `__contains__` 和 `add`，`__len__` 语义不变。

## 重构前后代码质量指标对比

| 指标 | 重构前 | 重构后目标 | 验证方法 |
|------|--------|-----------|---------|
| 主线程推送延迟 | 等于网络延迟 (100-2000ms) | <1ms | 计时断言测试 |
| 去重集合内存上限 | 无上限 | ~50MB (100K条) | 内存监控 |
| 路径匹配性能 (10K次) | ~50ms (线性扫描) | <10ms (正则) | `timeit` 基准 |
| CSV I/O 调用次数 (1000条) | 1000次 | ≤20次 | I/O 计数 |
| 重复转换代码行数 | ~80行 (2处) | 0行 (抽取为1处) | 代码行统计 |
| 测试覆盖率 | ~30% | >80% | `coverage report` |
| 冗余依赖 | pandas (~30MB) | 0 | `pip list` |
| API Key 泄露风险 | 高 (硬编码) | 无 (环境变量) | 源码扫描 |
| 数据源扩展需修改文件数 | 2 (新源+Manager) | 1 (仅新源) | 代码审查 |
| 全局可变状态 | 1处 (_addon_instance) | 0 | 静态分析 |
