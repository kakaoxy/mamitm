# Tasks

## Phase 1: 安全与稳定性修复 (P0)

- [ ] Task 1: 移除 API Key 硬编码默认值
  - [ ] 1.1: 修改 `config.py`，将 `API_KEY` 默认值改为空字符串
  - [ ] 1.2: 在 `ApiPusher.__init__` 中添加 API_KEY 缺失时的 WARNING 日志
  - [ ] 1.3: 编写测试验证 API_KEY 为空时推送返回认证失败结果

- [ ] Task 2: 实现有界去重集合 BoundedSet
  - [ ] 2.1: 在 `utils.py` 中创建 `BoundedSet` 类，支持 `__contains__`、`add`、`__len__`
  - [ ] 2.2: 编写 BoundedSet 单元测试（容量限制、FIFO淘汰、重复检测）
  - [ ] 2.3: 修改 `main.py`，将 `processed_ids: Set[str]` 替换为 `BoundedSet`

- [ ] Task 3: 推送异步化
  - [ ] 3.1: 在 `pusher/` 下创建 `async_push_worker.py`，实现基于 `queue.Queue` + `threading.Thread` 的后台推送工作器
  - [ ] 3.2: 修改 `main.py`，将 `self.push_service.push_records()` 替换为 `self.push_worker.enqueue()`
  - [ ] 3.3: 编写异步推送测试（队列满丢弃、后台线程正常推送）
  - [ ] 3.4: 添加程序退出时的优雅关闭逻辑（flush 队列 + join 线程）

## Phase 2: 接口统一与代码去重 (P1)

- [ ] Task 4: 统一 DataSource 接口为 ABC
  - [ ] 4.1: 修改 `interfaces.py`，将 `DataSource(Protocol)` 改为 `DataSource(ABC)`，保留所有 `@abstractmethod`
  - [ ] 4.2: 修改 `base_source.py`，`BaseDataSource` 继承 `DataSource`（而非仅 `ABC`）
  - [ ] 4.3: 修改 `sources/rabbit.py`，`RabbitDataSource` 继承 `BaseDataSource`
  - [ ] 4.4: 编写测试验证未实现抽象方法时实例化抛出 TypeError

- [ ] Task 5: 抽取公共字段转换模块
  - [ ] 5.1: 创建 `services/field_converter.py`，提取 `to_int`、`to_float`、`clean_value`、`parse_date` 函数
  - [ ] 5.2: 修改 `services/house_service.py`，删除内部 `_to_int`/`_to_float`/`_clean_value`/`_parse_date`，改为引用 `field_converter`
  - [ ] 5.3: 修改 `pusher/data_push_service.py`，删除内部 `_parse_int`/`_parse_float`/`_clean_value`/`_format_datetime`，改为引用 `field_converter`
  - [ ] 5.4: 编写 `field_converter` 单元测试，确保行为与原实现一致

- [ ] Task 6: 移除 pandas 冗余依赖
  - [ ] 6.1: 从 `pyproject.toml` 的 dependencies 中移除 `pandas>=2.3.3`
  - [ ] 6.2: 全局搜索确认无 `import pandas` 引用

- [ ] Task 7: 路径匹配优化为编译正则
  - [ ] 7.1: 修改 `data_source_manager.py`，在 `_initialize_data_sources` 末尾调用 `_build_path_pattern()` 编译正则
  - [ ] 7.2: 修改 `get_data_source_by_path`，优先精确匹配，其次正则匹配
  - [ ] 7.3: 编写路径匹配基准测试，验证正则方式优于线性扫描

## Phase 3: 可扩展性与规范化 (P2)

- [ ] Task 8: 实现数据源注册器
  - [ ] 8.1: 创建 `sources/registry.py`，实现 `register_source` 装饰器和 `get_all_sources` 函数
  - [ ] 8.2: 为 `WoaiwojiaDataSource`、`BeikeDataSource`、`PacificDataSource`、`RabbitDataSource` 添加 `@register_source` 装饰器
  - [ ] 8.3: 修改 `DataSourceManager._initialize_data_sources`，改为调用 `get_all_sources()`
  - [ ] 8.4: 编写注册器测试

- [ ] Task 9: CSV 缓冲写入器
  - [ ] 9.1: 在 `utils.py` 中创建 `BufferedCsvWriter` 类，支持 `write`、`flush`、`close` 方法
  - [ ] 9.2: 修改 `main.py`，将 `write_to_csv_file` 调用替换为 `BufferedCsvWriter.write`
  - [ ] 9.3: 添加程序退出时 `BufferedCsvWriter.close()` 调用
  - [ ] 9.4: 编写缓冲写入器测试

- [ ] Task 10: 消除全局状态，改用 mitmproxy 标准 addon 注册
  - [ ] 10.1: 将 `load` 函数改为 `MultiChannelHouseDataAddon.load` 实例方法
  - [ ] 10.2: 将模块级 `response` 函数和 `_addon_instance` 全局变量替换为 `addons = [MultiChannelHouseDataAddon()]`
  - [ ] 10.3: 调整 `__init__` 参数，支持从 mitmproxy options 延迟获取配置
  - [ ] 10.4: 编写测试验证 addon 注册方式正确

- [ ] Task 11: 包结构规范化与日志统一
  - [ ] 11.1: 添加 `sources/__init__.py`（导入注册器）
  - [ ] 11.2: 添加 `pusher/__init__.py`
  - [ ] 11.3: 移除 `sources/beike.py` 末尾的 `logging.basicConfig`
  - [ ] 11.4: 确认所有模块使用 `logging.getLogger(__name__)` 而非 `logging.basicConfig`

## Phase 4: 测试补充 (P2)

- [ ] Task 12: 补充单元测试
  - [ ] 12.1: 编写 `BeikeDataSource` 测试
  - [ ] 12.2: 编写 `WoaiwojiaDataSource` 测试
  - [ ] 12.3: 编写 `PacificDataSource` 测试
  - [ ] 12.4: 编写 `ApiPusher` mock 测试（重试、超时、认证失败）
  - [ ] 12.5: 编写 `DataPushService` 批处理逻辑测试
  - [ ] 12.6: 编写 `DataSourceManager` 路径匹配测试
  - [ ] 12.7: 运行 `coverage report`，确认覆盖率 >80%

# Task Dependencies

- Task 4 (ABC统一) → Task 8 (注册器，依赖 ABC 基类)
- Task 5 (字段转换抽取) 无强依赖，可与 Task 4 并行
- Task 2 (BoundedSet) 无强依赖，可独立实施
- Task 3 (异步推送) 无强依赖，可独立实施
- Task 7 (路径匹配优化) 无强依赖，可独立实施
- Task 9 (CSV缓冲) 无强依赖，可独立实施
- Task 10 (全局状态消除) 应在 Task 3 之后（推送异步化后 addon 结构变化）
- Task 12 (测试补充) 应在所有功能任务完成后执行
