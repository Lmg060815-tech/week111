# stock1-app

输入一个股票代码（例如 `AAPL`），查看它的每日价格走势。

数据来自 **nasdaq.com**，当 Nasdaq 不可用时自动回退到 Yahoo Finance。

---

## 目录

- [功能](#功能)
- [环境要求](#环境要求)
- [快速开始](#快速开始)
- [项目结构](#项目结构)
- [工作原理](#工作原理)
- [API 说明](#api-说明)
- [数据源](#数据源)
- [常见问题](#常见问题)
- [实现说明与限制](#实现说明与限制)

---

## 功能

- 输入框填写股票代码，回车或点按钮查询（代码大小写不敏感，`aapl` 与 `AAPL` 等价）
- 显示最新价、当日涨跌额与涨跌幅（涨绿跌红）
- **K 线图（蜡烛图）**：每根蜡烛代表一个交易日，含开盘价、最高价、最低价、收盘价；涨为绿、跌为红，右侧带价格刻度
- 表格列出区间内的**全部**每日收盘价（可滚动，表头吸顶，不是只显示最近几条）
- 支持切换区间：5 天 / 1 个月 / 3 个月 / 6 个月 / 1 年 / 2 年 / 全部

## 环境要求

- **Python 3.7+**（仅用标准库，无需 `pip install`）
- 一个能访问 `api.nasdaq.com` 的网络
- 一个现代浏览器（需要联网加载 React，见下方说明）

## 快速开始

```bash
cd stock1-app
python3 server.py
```

启动后终端会打印：

```
stock1-app running at http://127.0.0.1:8001
```

在浏览器打开 <http://127.0.0.1:8001> 即可。停止服务按 `Ctrl+C`。

> **注意：** 启动服务后**这个终端窗口要保持开着**。关掉终端或按 `Ctrl+C`，页面就会打不开 —— 这属于正常现象，不是程序坏了。

## 项目结构

```
stock1-app/
├── server.py          # 后端：取数 + 静态文件服务（标准库，零依赖）
├── README.md
└── frontend/          # 前端：无需构建，浏览器直接运行
    ├── index.html     #   HTML 外壳，从 CDN 引入 React / Babel
    ├── app.jsx        #   界面逻辑（JSX，浏览器内实时编译）
    └── styles.css     #   样式（深色主题）
```

## 工作原理

```
浏览器  ──GET /api/stock?symbol=AAPL──►  server.py  ──►  api.nasdaq.com
   ▲                                         │
   └──────────  JSON 数据  ◄─────────────────┘
```

1. 浏览器加载 `frontend/index.html`，用 CDN 上的 React + Babel 现场编译 `app.jsx`。
2. 用户查询时，前端请求本机的 `/api/stock`。
3. `server.py` 代为请求 Nasdaq —— **浏览器不能直接调 Nasdaq，会被 CORS 拦截**，所以必须由服务端中转。
4. 服务端把上游数据整理成统一格式的 JSON 返回，前端渲染价格、图表和表格。

服务端同时兼任静态文件服务器：基于 `SimpleHTTPRequestHandler`，把 `frontend/` 目录作为网站根目录。

## API 说明

```
GET /api/stock?symbol=AAPL&range=1mo
```

**参数**

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `symbol` | 是 | 股票代码，校验规则 `^[A-Za-z0-9.^=-]{1,15}$`，会自动转为大写 |
| `range` | 否 | 区间，取值 `5d` / `1mo` / `3mo` / `6mo` / `1y` / `2y` / `all`，默认 `1mo`；非法值会回落到 `1mo` |

**成功响应**

```jsonc
{
  "symbol": "AAPL",
  "name": "Apple Inc.",
  "currency": "USD",
  "exchange": "Nasdaq",
  "source": "Nasdaq",        // 实际命中的数据源
  "price": 229.87,
  "previousClose": 227.30,
  "change": 2.57,
  "changePercent": 1.13,
  "range": "1mo",
  "history": [
    // 每个交易日一条，按时间从旧到新排列
    {
      "date": "2025-09-09",
      "open": 227.30,
      "high": 231.05,
      "low": 226.88,
      "close": 229.87
    }
  ]
}
```

**错误响应**：统一为 `{ "error": "..." }`，配合 4xx/5xx 状态码。

| 状态码 | 含义 |
| --- | --- |
| 400 | 代码为空或格式非法 |
| 404 | 查无此代码 |
| 502 | 所有数据源都请求失败 |

**用 curl 试一下**

```bash
curl "http://127.0.0.1:8001/api/stock?symbol=aapl&range=1mo"
```

## 数据源

按顺序尝试，**第一个成功的即被采用**：

| 顺序 | 数据源 | 端点 |
| --- | --- | --- |
| 1（主） | **Nasdaq** | `https://api.nasdaq.com/api/quote/{SYMBOL}/historical?assetclass=stocks&fromdate=...&todate=...` |
| 2（备） | Yahoo Finance | `https://query1.finance.yahoo.com/v8/finance/chart/{SYMBOL}?range={RANGE}&interval=1d` |

Yahoo 会对部分网络和地区直接返回 **403**，所以它只作为兜底。取到数据后，返回体中会带上 `source` 字段，界面也会显示 `via Nasdaq` 之类的来源，方便确认实际用了哪个源。

如果 Yahoo 需要走代理，可以覆盖它的域名：

```bash
YAHOO_BASE_URL=https://my-proxy.example.com python3 server.py
```

## 常见问题

### 网址打不开 / 浏览器显示「无法连接」

这是**本地应用**，不是托管在公网的网站。`127.0.0.1` 是本机回环地址，只有当 `server.py` 正在运行时才能访问。

| 现象 | 原因 | 解决 |
| --- | --- | --- |
| 无法连接 / 连接被拒绝 | 服务没启动，或已经停止 | 重新运行 `python3 server.py` |
| 上一秒能开、下一秒打不开 | 终端被关闭或按了 `Ctrl+C` | 保持终端窗口开着 |
| `Address already in use` | 8001 端口被占用 | `pkill -f server.py` 后再启动 |
| 手机或别的电脑打不开 | `127.0.0.1` 只对本机有效 | 需改为监听局域网 IP |

### 页面能打开，但查询一直失败

| 报错 | 原因 |
| --- | --- |
| `Nasdaq: HTTP 4xx/5xx` | Nasdaq 临时不可用或屏蔽了当前网络，程序会自动改试 Yahoo |
| `Yahoo Finance: HTTP 403` | Yahoo 屏蔽了当前网络或地区（因此 Nasdaq 才是主源） |
| `Could not reach ...` | 没有网络，或 DNS / SSL 被拦截 |
| `No data found for 'XYZ'` | 代码不存在。Nasdaq 只覆盖美股（`AAPL`、`BRK-B`） |

### 终端出现 `WARNING: no CA bundle found - skipping TLS verification.`

你的 Python 缺少 CA 根证书（python.org 的 macOS 安装包比较常见）。程序会自动重试一次并跳过证书校验，功能不受影响，但安全性略降。彻底解决可执行：

```bash
open "/Applications/Python 3.x/Install Certificates.command"
```

### 页面一片空白

界面需要联网从 CDN 加载 React。若网络不通，可换网络或把 `index.html` 里的三个 `<script>` 改为本地文件。

## 实现说明与限制

- **零依赖**：后端只用 Python 标准库，没有 `requirements.txt`，也不需要虚拟环境。
- **前端免构建**：React 18 与 Babel 从 CDN 引入，由浏览器现场编译 JSX，改完 `app.jsx` 刷新页面即可，无需打包。
- **只监听本机**：`HOST = "127.0.0.1"`，默认不对外网开放。
- **图表是纯 SVG**：蜡烛图由 `<line>`（上下影线）与 `<rect>`（实体）手绘，没有引入图表库。容器宽度用 `ResizeObserver` 实测真实像素后再绘制，避免 `viewBox` 缩放导致蜡烛变形、价格文字被拉伸。
- **蜡烛图读法**：收盘价 ≥ 开盘价为绿（涨），否则为红（跌）；实体上下沿分别是开盘价与收盘价，影线两端是当日最高价与最低价。区间较长（如「全部」约 2,500 个交易日）时蜡烛会变密，属正常现象，缩小到 1 个月左右最清晰。
- **OHLC 数据**：`history` 中每条的 `open` / `high` / `low` 来自上游；若某个数据源缺字段则为 `null`，前端会退化成用收盘价画一根水平蜡烛，不会导致图表崩掉。
- **代码校验**：符号在发往上游前先用 `^[A-Za-z0-9.^=-]{1,15}$` 校验，避免拼接出意外的 URL。
- **Nasdaq 的局限**：只覆盖美股，`currency` 与 `exchange` 固定为 `USD` / `Nasdaq`；公司名需要额外一次请求获取（失败时退化为直接显示代码）。
- **历史长度上限**：Nasdaq 只保留约 **10 年**的日线数据，因此 `all` 区间实际能拿到约 2,500 个交易日（以 AAPL 为例：2016-09-16 至今）。再往前的数据上游没有。
- **不再截断**：早期版本用 `limit=400` 请求 Nasdaq，会把 `2y`（约 500 条）这类区间的最老数据截掉；现在改为 `NASDAQ_MAX_ROWS = 5000`，各区间都能拿全。
