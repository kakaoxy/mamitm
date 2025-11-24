# iFlow CLI 项目上下文

## 项目概述

这是一个基于 mitmproxy 的多渠道房源数据抓取工具，用于实时捕获和分析房产平台的房源数据。项目通过拦截 HTTP 请求，从多个房产平台（我爱我家、贝壳找房、太平洋房产等）提取房源信息，并提供数据去重、CSV 保存和 API 推送功能。

## 技术栈

- **语言**: Python 3.13+
- **核心框架**: mitmproxy (HTTP 代理框架)
- **HTTP 客户端**: requests
- **数据格式**: CSV, JSON
- **构建工具**: uv (现代 Python 包管理器)

## 项目结构

```
mamitm/
├── main.py                      # 主入口，mitmproxy 插件实现
├── data_source_manager.py       # 数据源管理器
├── interfaces.py                # 数据源接口协议定义
├── base_source.py              # 数据源抽象基类
├── config.py                   # 配置管理
├── utils.py                    # 工具函数（CSV 操作、数据转换）
├── pyproject.toml              # 项目依赖配置
├── pusher/                     # 数据推送模块
│   ├── data_push_service.py    # 数据推送服务
│   ├── api_pusher.py          # API 推送客户端
│   └── push_result.py         # 推送结果模型
└── sources/                    # 数据源实现
    ├── woaiwojia.py           # 我爱我家数据源
    ├── beike.py               # 贝壳找房数据源
    └── pacific.py             # 太平洋房产数据源
```

## 核心功能

### 1. 多数据源支持
- **我爱我家**: 拦截 `/appapi/v2/search/outcome` 接口
- **贝壳找房**: 拦截 `/api/list` 接口
- **太平洋房产**: 拦截 `/api/esf/list` 接口

### 2. 数据处理能力
- **智能解析**: 自动识别不同数据源的响应格式
- **全局去重**: 基于房源 ID 进行全局去重
- **字段标准化**: 统一不同数据源的字段格式
- **数据清洗**: 处理空值、类型转换、布尔值归一化

### 3. 数据输出
- **CSV 保存**: 实时保存抓取数据到 CSV 文件（带 BOM 支持 Excel）
- **API 推送**: 支持批量推送到外部 API
- **推送策略**: 可配置重试机制、批量大小、超时时间

### 4. 配置管理
通过环境变量或配置文件控制：
- `API_PUSH_URL`: API 推送地址
- `ENABLE_PUSH`: 是否启用推送
- `MAX_BATCH_SIZE`: 批量推送大小
- `PUSH_TIMEOUT`: 推送超时时间
- `PUSH_RETRY_TIMES`: 推送重试次数

## 运行方式

### 开发环境启动

1. **安装依赖**:
```bash
uv sync
```

2. **启动 mitmproxy**:
```bash
# 交互式界面
mitmproxy -s main.py

# 或者后台运行
mitmdump -s main.py

# 指定自定义 CSV 文件名
mitmdump -s main.py --set csv_file=custom_name.csv

# 禁用 API 推送
mitmdump -s main.py --set enable_push=false

# 指定 API 地址
mitmdump -s main.py --set api_url=http://your-api.com/push
```

### 配置 HTTPS 解密

1. **安装证书**:
```bash
# 启动 mitmproxy 后，访问 http://mitm.it 下载并安装证书
```

2. **配置系统代理**:
```bash
# 设置系统代理为 127.0.0.1:8080
```

### 数据推送测试

```bash
# 推送已有 CSV 文件
python -c "
from pusher.data_push_service import DataPushService
service = DataPushService()
result = service.push_from_csv('your_data.csv')
print(f'推送结果: 成功 {result.success}, 失败 {result.failed}')
"
```

## 数据字段

### 标准字段（CSV 表头）
```
数据源,房源ID,状态,小区名,室,厅,卫,朝向,楼层,面积,套内面积,
挂牌价,上架时间,成交价,成交时间,物业类型,建筑年代,建筑结构,
装修情况,电梯,产权性质,产权年限,上次交易,供暖方式,房源描述,城市ID,行政区,商圈
```

### 状态类型
- **在售**: 正在销售的房源
- **成交**: 已成交的房源

## 开发规范

### 添加新数据源

1. **创建数据源类**（继承 `BaseDataSource`）:
```python
from base_source import BaseDataSource

class NewDataSource(BaseDataSource):
    def get_source_name(self) -> str:
        return "新数据源名称"
    
    def extract_houses(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        # 实现房源提取逻辑
        pass
    
    def get_field_mapping(self) -> Dict[str, str]:
        # 定义字段映射
        pass
    
    def get_target_paths(self) -> List[str]:
        # 返回需要监听的 API 路径
        pass
```

2. **注册数据源**（在 `data_source_manager.py`）:
```python
from sources.new_source import NewDataSource

# 在 _initialize_data_sources 方法中添加
sources = [
    # ... 现有数据源
    NewDataSource(),  # 添加新数据源
]
```

### 代码风格

- **类型提示**: 所有函数和方法必须包含类型提示
- **文档字符串**: 公共方法和类需要文档字符串
- **日志规范**: 使用结构化日志，包含 emoji 标识不同类型的消息
- **异常处理**: 捕获具体异常，提供有意义的错误信息
- **配置优先**: 硬编码值应移到 `config.py`

### 日志级别使用

- `DEBUG`: 详细调试信息
- `INFO`: 正常运行信息（带 ✅ 📊 📤 等 emoji）
- `WARNING`: 警告信息（带 ⚠️ emoji）
- `ERROR`: 错误信息（带 ❌ emoji）
- `CRITICAL`: 严重错误

## 环境要求

- **Python**: 3.13+
- **操作系统**: Windows 10+/Linux/macOS
- **网络**: 需要配置 HTTP 代理
- **权限**: 需要安装 CA 证书（HTTPS 解密）

## 常见问题

### 1. HTTPS 流量无法解密
- 确保已安装 mitmproxy CA 证书
- 检查系统代理设置
- 验证证书是否受信任

### 2. 数据源无法识别
- 检查 API 路径是否在 `get_target_paths()` 中
- 验证响应格式是否匹配 `extract_houses()` 逻辑
- 查看日志确认数据源是否加载成功

### 3. API 推送失败
- 检查网络连接和 API 地址
- 验证推送数据格式是否符合 API 要求
- 查看推送日志了解具体错误原因

### 4. CSV 文件乱码
- 文件使用 UTF-8 with BOM 编码，确保 Excel 正确识别
- 如使用其他工具打开，选择 UTF-8 编码

## 性能优化建议

1. **批量推送**: 调整 `MAX_BATCH_SIZE` 优化网络使用
2. **日志级别**: 生产环境使用 `WARNING` 或 `ERROR` 级别
3. **去重集合**: 长时间运行可考虑持久化 `processed_ids`
4. **内存管理**: 大文件处理时使用生成器模式

## 安全注意事项

- **敏感信息**: 日志中避免输出敏感数据
- **API 认证**: 生产环境应添加 API 认证机制
- **证书管理**: 妥善保管 CA 证书私钥
- **网络隔离**: 建议在隔离环境运行，避免影响正常网络
