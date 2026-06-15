# Checklist

## Phase 1: 安全与稳定性修复
- [ ] API Key 不再硬编码在源码中，默认值为空字符串
- [ ] API_KEY 为空且推送启用时，日志输出 WARNING 而非崩溃
- [ ] BoundedSet 实现正确，容量限制生效，FIFO 淘汰行为正确
- [ ] main.py 中 processed_ids 已替换为 BoundedSet
- [ ] 推送操作不阻塞 mitmproxy 主线程（主线程延迟 <1ms）
- [ ] 推送队列满时记录 WARNING 并丢弃数据，不阻塞
- [ ] 程序退出时推送队列优雅关闭（flush + join）

## Phase 2: 接口统一与代码去重
- [ ] DataSource 为 ABC 抽象基类，非 Protocol
- [ ] BaseDataSource 继承 DataSource
- [ ] RabbitDataSource 继承 BaseDataSource
- [ ] 未实现抽象方法的数据源实例化时抛出 TypeError
- [ ] field_converter.py 提供 to_int/to_float/clean_value/parse_date
- [ ] HouseService 和 DataPushService 均引用 field_converter，无重复转换代码
- [ ] pyproject.toml 中无 pandas 依赖
- [ ] 全项目无 import pandas
- [ ] DataSourceManager 使用编译正则进行路径匹配
- [ ] 路径匹配基准测试验证正则方式优于线性扫描

## Phase 3: 可扩展性与规范化
- [ ] 数据源使用 @register_source 装饰器注册
- [ ] DataSourceManager 通过 get_all_sources() 获取数据源，无硬编码列表
- [ ] 新增数据源只需创建文件 + 添加装饰器，无需修改 Manager
- [ ] BufferedCsvWriter 实现正确，缓冲区满时自动 flush
- [ ] 程序退出时 BufferedCsvWriter.close() 被调用
- [ ] 无模块级全局可变状态（_addon_instance 已移除）
- [ ] 使用 mitmproxy 标准 addons 列表注册 addon
- [ ] sources/__init__.py 和 pusher/__init__.py 已添加
- [ ] beike.py 中无 logging.basicConfig 调用
- [ ] 所有模块使用 logging.getLogger(__name__)

## Phase 4: 测试覆盖
- [ ] BeikeDataSource 单元测试通过
- [ ] WoaiwojiaDataSource 单元测试通过
- [ ] PacificDataSource 单元测试通过
- [ ] ApiPusher mock 测试通过（重试/超时/认证失败场景）
- [ ] DataPushService 批处理逻辑测试通过
- [ ] DataSourceManager 路径匹配测试通过
- [ ] coverage report 覆盖率 >80%

## 质量指标验证
- [ ] 主线程推送延迟 <1ms（推送网络延迟不阻塞）
- [ ] BoundedSet 内存占用在 100K 条目时 <50MB
- [ ] 路径匹配 10K 次耗时 < 线性扫描的 20%
- [ ] CSV 写入 1000 条时 I/O 调用 ≤20 次
- [ ] 重复转换代码行数为 0
- [ ] 源码中无 API Key 硬编码
- [ ] 新增数据源仅需修改 1 个文件
