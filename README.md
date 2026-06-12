# best-stocker 🏦

**全能A股研究助手** — All-purpose A-share Research Assistant

基于公开数据的A股研究命令行工具。覆盖个股深度分析、多条件智能选股、消息面监控等场景。

> ⚠️ **风险声明**: 本工具基于公开数据生成分析，仅供学习研究，**不构成投资建议**。市场有风险，投资须谨慎。

## 功能模块

| 模块 | 能力 |
|---|---|
| **个股深度分析** (`analyze`) | 十维框架：公司概览、财务基本面、估值、股东资金、技术面、资金面、消息面、行业竞争、风险扫描、综合评估 |
| **多条件智能选股** (`screen`) | 行业/估值/基本面/市场多条件筛选 + 五维评分模型排名 |
| **消息监控** (`watchlist` + `news`) | 自选股管理、消息扫描、标签分类、每日简报、事件告警 |
| **拒绝规则** | 自动拦截预测/内幕/操纵/保证收益等违规请求 |

## 快速开始

### 环境要求

- Python >= 3.11
- [uv](https://github.com/astral-sh/uv) (推荐)

### 安装

```bash
# 克隆项目
cd best-stocker

# 安装依赖
uv sync

# 验证安装
uv run best-stocker config check
```

### 基本使用

```bash
# 个股十维深度分析
uv run best-stocker analyze 600519              # 终端输出
uv run best-stocker analyze 600519 --output md  # 导出Markdown报告

# 多条件选股
uv run best-stocker screen --roe-min 15 --pe-max 30 --top 20
uv run best-stocker screen --industry 医药 --market-cap-min 100

# 自选股 / 监控列表
uv run best-stocker watchlist add 600519 000858 300750
uv run best-stocker watchlist list
uv run best-stocker watchlist remove 000858

# 消息扫描与简报
uv run best-stocker news scan
uv run best-stocker news scan 600519 --days 3
uv run best-stocker news briefing

# 配置查看
uv run best-stocker config show
```

## 项目结构

```
src/
├── main.py                      # Typer CLI 入口
├── config.py                    # 配置管理 (YAML + .env)
├── core/
│   ├── intents.py               # 意图识别 (中文NL → ParsedIntent)
│   ├── router.py                # 模块路由分发
│   ├── refusal.py               # 安全拒绝引擎
│   └── exceptions.py            # 领域异常
├── data/
│   ├── client.py                # HTTP客户端 (限速/重试/UA轮换)
│   ├── cache.py                 # 缓存管理 (diskcache + TTL)
│   ├── pipeline.py              # 数据管道编排
│   ├── symbols.py               # 代码标准化 (600519↔sh600519↔600519.SH)
│   ├── models.py                # Pydantic数据模型
│   └── providers/
│       ├── base.py              # DataProvider抽象接口
│       └── akshare_provider.py  # akshare封装 (东财/同花顺)
├── engines/
│   ├── fundamentals.py          # 基本面计算 (ROE/杜邦/CAGR/负债率)
│   ├── technical.py             # 技术指标 (MA/MACD/RSI/KDJ/布林带)
│   ├── valuation.py             # 估值分析 (PE/PB分位/PEG)
│   ├── screening.py             # 选股引擎 (排除+五维评分)
│   └── news_tagging.py          # 消息标签 (利多/利空+★1-5)
├── modules/
│   ├── stock_analysis.py        # 模块一：十维深度分析
│   ├── screening.py             # 模块二：多条件选股
│   └── news_monitor.py          # 模块三：消息监控
├── reports/
│   ├── templates/analysis.md.j2 # 分析报告Jinja2模板
│   ├── builders.py              # 报告构建器
│   ├── formatters.py            # Rich终端渲染
│   └── exporters.py             # .md/.json导出
└── storage/
    ├── database.py              # SQLAlchemy引擎
    ├── models.py                # ORM模型 (Watchlist/News/Alert)
    └── repository.py            # CRUD操作
```

## 技术栈

| 层 | 技术 |
|---|---|
| 语言 | Python >=3.11 |
| CLI | Typer + Rich |
| 数据源 | akshare (东财/同花顺/新浪) |
| 计算 | pandas + numpy (纯Python技术指标) |
| HTTP | httpx (异步+限速+重试) |
| 缓存 | diskcache (TTL文件缓存) |
| 存储 | SQLite + SQLAlchemy 2.0 |
| 报告 | Jinja2模板 |
| 配置 | YAML + .env + pydantic-settings |

## 数据源

所有数据通过 [akshare](https://github.com/akfamily/akshare) 获取，来源包括：
- 东方财富 (行情、财务、资金流向)
- 同花顺 (财务摘要)
- 交易所公告

数据截至抓取时刻，可能存在延迟。关键结论建议交叉验证一手来源（巨潮资讯、交易所公告）。

## 安全规则

自动拒绝以下类型的请求：
- 短期股价预测 / 目标价
- 内幕消息 / 庄股推荐
- 市场操纵协助
- 保证收益承诺
- 明确买卖指令
- 杠杆/借贷投机

## 配置

编辑 `config/default.yaml` 自定义：
- 选股评分权重 (`screening.scoring_weights`)
- 缓存TTL (`cache.ttl_seconds`)
- 技术指标参数 (`technical.*`)
- 数据源限速 (`sources.*.rate_limit_rps`)

可选：创建 `.env` 文件配置 `TUSHARE_TOKEN` 作为备用数据源。

## 开发

```bash
uv sync --dev                # 安装开发依赖
uv run pytest                # 运行测试
uv run ruff check src/       # 代码检查
```

## License

MIT
