# ai-knowledge-parser API 契约

- 版本：v1
- 基础路径：`/api/v1`
- 传输：HTTP/1.1，JSON（`application/json; charset=utf-8`）
- 上传：`multipart/form-data`，字段名固定为 `file`
- 认证：无（服务本身不做用户管理 / 鉴权）

## 1. 健康检查

```http
GET /api/v1/health
```

响应 `200`：

```json
{"status": "ok"}
```

## 2. 解析文档

```http
POST /api/v1/parse
Content-Type: multipart/form-data

file=<二进制文件>
```

`file` 为必填，且必须带扩展名。扩展名、大小在读取内容前/读取过程中校验。
解析在线程池中执行，单次超时由 `PARSER_PARSE_TIMEOUT_SECONDS` 控制。

### 2.1 成功响应 `200`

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
    },
    {
      "type": "image",
      "level": 0,
      "page": 2,
      "text": "图注",
      "table": null,
      "meta": {"caption": "图注"}
    }
  ]
}
```

### 2.2 `ParseResult`

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `document` | `ParsedDocument` | 是 | 文档级元信息 |
| `blocks` | `Block[]` | 是 | 按阅读顺序排列的内容块，可为空数组 |

### 2.3 `ParsedDocument`

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `filename` | string | 是 | 调用方提供的文件名（仅保留 basename） |
| `file_type` | string | 是 | 小写扩展名，如 `pdf`、`docx`、`xlsx`、`csv`、`tsv`、`md`、`txt` |
| `page_count` | integer \| null | 是 | 页数；格式无页码信息时为 `null` |
| `size_bytes` | integer | 是 | 上传内容字节数 |
| `parser` | string | 是 | 实际使用的解析器：`pypdf` / `python-docx` / `openpyxl` / `markdown-it` / `text` / `docling` |
| `warnings` | string[] | 是 | 非致命问题；无问题时为 `[]` |

### 2.4 `Block`

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `type` | `heading` \| `paragraph` \| `list` \| `table` \| `image` | 是 | 内容块类型 |
| `level` | integer (0-6) | 是 | 标题层级；`heading` 为 1-6，其它类型固定为 0 |
| `page` | integer \| null | 是 | **1 基**页码；无页码信息时 `null`（不使用 0） |
| `text` | string | 是 | 文本内容；`table` 通常为 `""`，`image` 为图注（可能为空） |
| `table` | `{"rows": string[][]}` \| null | 是 | 仅 `type=table` 时非空，否则为 `null` |
| `meta` | object | 是 | 附加信息；无附加信息时为 `{}` |

规则：

1. `type` 仅允许上述 5 个取值。
2. `level` 对非标题必须为 0；标题层级限制在 1-6。
3. `page` 为 1 基页码。格式本身不含页码时（DOCX / XLSX / Markdown / TXT），统一为 `null`，
   并在 `meta.page_available = false` 与 `document.warnings` 中说明。
4. `table.rows` 为行优先二维数组，单元格一律为字符串，空单元格为 `""`；各行会对齐到相同列数。
5. `meta` 为可扩展对象，当前可能出现的键：
   - `page_available`：该块是否具备页码信息
   - `empty_page`：PDF 该页无文本
   - `source`：表格来源（`pdfplumber` / `docling` / `markdown`）
   - `style`：DOCX 段落样式名
   - `sheet`：Excel 工作表名
   - `table_index`：DOCX 表格序号
   - `ordered`：列表是否有序
   - `list_depth`：Markdown 列表嵌套层级
   - `caption` / `src`：图片图注 / 来源
6. `blocks` 按阅读顺序输出；跨页内容不合并。

### 2.5 不同格式的块结构

- **PDF**：按页输出 `heading`（`第X章` / `1.2 标题` 启发式）、`paragraph`、`list`；若启用
  `pdfplumber`，每页表格以 `table` 块追加在该页文本之后。扫描件无文本时返回空文本页面并给出 warning。
- **DOCX**：`Heading N` / `标题 N` 样式映射为 `heading`；`List Bullet` / `List Number` 映射为 `list`；
  表格映射为 `table`；含图片的段落映射为 `image`，`text` 为图注（段落文字）。
- **XLSX / XLSM**：每个工作表先输出一个 `level=1` 的 `heading`（工作表名），再输出该表的 `table`；
  空工作表只输出 heading 并记录 warning。
- **Markdown**：`#` 至 `######` 映射为 `heading`；列表项为 `list`；管道表格为 `table`；
  纯图片段落为 `image`；其它段落为 `paragraph`。
- **TXT**：按空行分段为 `paragraph`；整段皆为项目符号 / 编号行时输出 `list`。

### 2.6 docling（可选）

当 `PARSER_ENABLE_DOCLING=true` 且格式属于 PDF / DOCX / XLSX / Markdown 时，服务优先使用 docling。
docling 调用失败会自动回退到基础解析器，响应仍为 `200`，并在 `document.warnings` 中写入回退原因；
`document.parser` 会反映实际使用的解析器。

## 3. 错误响应

所有错误均为：

```json
{"error": {"code": "unsupported_file_type", "message": "不支持的文件类型：.exe"}}
```

| HTTP | `error.code` | 触发条件 |
| --- | --- | --- |
| 400 | `invalid_file` | 上传文件为空 |
| 400 | `invalid_request` | 请求不合法（预留） |
| 413 | `file_too_large` | 超过 `PARSER_MAX_FILE_SIZE_MB` |
| 415 | `unsupported_file_type` | 无扩展名 / 扩展名不在允许列表 |
| 422 | `invalid_request` | 缺少 `file` 字段等 FastAPI 校验失败 |
| 422 | `parse_failed` | 文档损坏、加密或解析器内部失败 |
| 504 | `parse_timeout` | 解析超时 |
| 500 | `internal_error` | 未预期异常 |
| 404 | `not_found` | 路径不存在 |
| 405 | `method_not_allowed` | 方法不允许 |

校验顺序：

1. `file` 字段存在（否则 422 `invalid_request`）
2. 文件名非空且带扩展名（否则 415）
3. 扩展名在允许列表（否则 415）
4. 分块读取过程中检查大小（超限 413；空文件 400 `invalid_file`）
5. 调用解析器（失败 422；超时 504）

## 4. 兼容性约定

- 现有字段名、类型与 `type` 枚举为**稳定契约**，后端按此实现，不应被破坏性修改。
- 新增能力优先通过 `meta` 中的可选键或 `document.warnings` 表达，不改变既有字段语义。
- 响应头包含 `X-Request-ID`，便于与结构化日志关联；调用方也可传入同名请求头复用该 ID。
