# ai-knowledge-parser

独立的文档解析服务：接收上传的 PDF、Word、Excel、CSV/TSV、Markdown、纯文本（以及可选的扫描件 OCR / 版面理解），
把内容转换为**统一的结构化 JSON**，供上层知识库 / 后端服务消费。

服务只负责“文档 → 结构化内容块”这一步：

- ✅ 保留标题层级、1 基页码、表格二维结构与基础元信息
- ✅ 统一错误体、文件类型与大小校验、解析超时保护
- ✅ 可选启用 [Docling](https://github.com/docling-project/docling) 增强复杂版面 / 扫描件解析
- ❌ 不做用户管理、鉴权、多租户
- ❌ 不做向量化、向量存储与检索
- ❌ 不做 RAG 问答

API 契约详见 [docs/api-contract.md](docs/api-contract.md)。

## 目录结构

```text
app/
  main.py               FastAPI 应用工厂、中间件、控制台入口
  config.py             pydantic-settings 配置
  errors.py             统一业务异常
  logging_config.py     JSON 结构化日志
  api/
    routes.py           /api/v1/health、/api/v1/parse
    errors.py           统一异常处理器
  parsers/
    base.py             解析器协议 / 注册表 / 扩展名分发
    pdf.py              pypdf（可选 pdfplumber 表格）
    docx.py             python-docx
    xlsx.py             openpyxl
    csv.py              标准库 csv（自动识别分隔符与编码）
    markdown.py         markdown-it-py
    text.py             纯文本
    docling_adapter.py  docling 可选适配与回退
  schemas/
    models.py           Pydantic v2 契约模型
tests/                  pytest 测试（PDF 由测试内代码生成）
docs/api-contract.md    服务契约
Dockerfile              python:3.12-slim，非 root 运行
```

## 快速开始

要求 Python 3.9+（本地开发验证使用 3.9；容器使用 3.12）。

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8090
# 或使用控制台入口（读取 PARSER_HOST / PARSER_PORT）
.venv/bin/ai-knowledge-parser
```

健康检查与解析 smoke：

```bash
curl -s http://127.0.0.1:8090/api/v1/health
# {"status":"ok"}

curl -s -F file=@README.md http://127.0.0.1:8090/api/v1/parse
```

响应示例：

```json
{
  "document": {
    "filename": "a.pdf",
    "file_type": "pdf",
    "page_count": 3,
    "size_bytes": 12345,
    "parser": "pypdf",
    "warnings": []
  },
  "blocks": [
    {"type": "heading", "level": 1, "page": 1, "text": "第一章", "table": null, "meta": {}},
    {"type": "paragraph", "level": 0, "page": 1, "text": "正文……", "table": null, "meta": {}},
    {
      "type": "table",
      "level": 0,
      "page": 2,
      "text": "",
      "table": {"rows": [["列A", "列B"], ["1", "2"]]},
      "meta": {}
    }
  ]
}
```

交互式文档：`http://127.0.0.1:8090/docs`。

## Docker

```bash
docker build -t ai-knowledge-parser .
docker run --rm -p 8090:8090 ai-knowledge-parser
```

镜像基于 `python:3.12-slim`，以非 root 用户 `app` 运行，并内置 `/api/v1/health` 健康检查。

## 环境变量

所有配置均支持 `PARSER_` 前缀的环境变量（也可写入 `.env`，示例见 `.env.example`）。

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `PARSER_HOST` | `0.0.0.0` | 监听地址（控制台入口 / uvicorn 直接启动时） |
| `PARSER_PORT` | `8090` | 服务端口 |
| `PARSER_MAX_FILE_SIZE_MB` | `50` | 单文件大小上限（MB） |
| `PARSER_ALLOWED_EXTENSIONS` | `pdf,docx,xlsx,xlsm,csv,tsv,md,markdown,txt` | 允许的扩展名，逗号分隔 |
| `PARSER_ENABLE_DOCLING` | `false` | 是否优先使用 docling 解析 |
| `PARSER_TEMP_DIR` | 系统临时目录 | docling / 临时文件目录，留空使用系统默认 |
| `PARSER_PARSE_TIMEOUT_SECONDS` | `120` | 单次解析超时，超时返回 504 |
| `PARSER_LOG_LEVEL` | `INFO` | 日志级别 |

## 支持的格式与能力边界

| 格式 | 解析器 | 标题层级 | 页码 | 表格 | 主要限制 |
| --- | --- | --- | --- | --- | --- |
| PDF | `pypdf` | 启发式（`第X章`、`1.2 标题`） | ✅ | 可选 `pdfplumber` | 不内置 OCR；扫描件需 docling；启发式可能误判 |
| DOCX | `python-docx` | 按 Word 样式（Heading 1-6 / 标题） | ❌ | ✅ | Word 无可靠页码；复杂浮动版式不还原 |
| XLSX / XLSM | `openpyxl` | 每个工作表一个一级标题 | ❌ | ✅ | 读取公式缓存值；未计算过的公式为空 |
| Markdown | `markdown-it-py` | ATX `#` 1-6 | ❌ | ✅ | 行内加粗/链接被拍平成纯文本 |
| TXT | `text` | ❌（全部为段落 / 列表） | ❌ | ❌ | 按空行分段，UTF-8 / GB18030 自动识别 |

无页码信息的格式会把 `page` 置为 `null`，并在 `document.warnings` 与 block 的 `meta.page_available=false`
中说明，符合契约要求。

表格统一为 `{"rows": [["列A", "列B"], ["1", "2"]]}`，单元格一律为字符串，空单元格为 `""`。

### PDF 表格（可选）

```bash
.venv/bin/pip install -e '.[pdf]'
```

未安装 `pdfplumber` 时不会报错，只会在 `document.warnings` 中提示已跳过表格抽取。

## 可选启用 Docling

Docling 对复杂排版、扫描件 OCR、图片理解更强，但**体积大、首次运行会下载模型、并依赖额外的系统库**，
且要求 **Python 3.10+**（本地 3.9 环境无法安装），因此默认不安装、不启用。

```bash
.venv/bin/pip install -e '.[docling]'
PARSER_ENABLE_DOCLING=true .venv/bin/uvicorn app.main:app --port 8090
```

启用后，PDF / DOCX / XLSX / Markdown 会优先调用 docling；任何 docling 异常都会**自动回退**到对应基础解析器，
并在 `document.warnings` 中记录原因，请求仍然成功返回。Docker 镜像默认不包含 docling，如需使用请自行扩展镜像。

## 错误契约

所有错误统一为：

```json
{"error": {"code": "unsupported_file_type", "message": "不支持的文件类型：.exe"}}
```

| HTTP | code | 场景 |
| --- | --- | --- |
| 400 | `invalid_file` | 上传文件为空 |
| 400 | `invalid_request` | 请求参数不合法 |
| 413 | `file_too_large` | 超过 `PARSER_MAX_FILE_SIZE_MB` |
| 415 | `unsupported_file_type` | 扩展名不在允许列表 |
| 422 | `parse_failed` | 文档损坏 / 无法解析 |
| 422 | `invalid_request` | multipart 缺少 `file` 字段等校验失败 |
| 504 | `parse_timeout` | 解析超过 `PARSER_PARSE_TIMEOUT_SECONDS` |
| 500 | `internal_error` | 未预期异常（日志中带堆栈） |

## 设计与运行特性

- `POST /api/v1/parse` 使用 `multipart/form-data`，字段名固定为 `file`。
- 上传内容**分块读取**并在超限时立即中止，不会把超大文件整体读入内存。
- 解析在**受控线程池**中执行（`run_in_threadpool`），避免阻塞事件循环；超时由 `asyncio.wait_for` 兜底。
- 每个请求生成 `X-Request-ID`（或沿用调用方传入值）并回传；日志为单行 JSON，包含
  `request_id`、耗时、文件名、解析器、块数量等字段。
- 明确不支持用户管理、向量存储与 RAG，服务保持无状态。

## 测试与质量

```bash
.venv/bin/ruff check .
.venv/bin/pytest -q
```

测试覆盖 Markdown 标题层级 / 列表 / 表格 / 图片、TXT 段落与编码回退、XLSX 多工作表、DOCX 样式与表格、
PDF 文本与页码（测试内动态生成最小 PDF）、docling 回退，以及不支持类型、空文件、超限大小等错误场景。

CI（`.github/workflows/ci.yml`）在 Python 3.9 与 3.12 上执行 ruff 与 pytest。
