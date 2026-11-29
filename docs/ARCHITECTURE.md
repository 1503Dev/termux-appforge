# 架构设计

## 目标

在 Android 8.1+ 的 Termux 中，以尽量少的依赖，把 DeepSeek 的工具调用能力变成一条可恢复、可审计的“应用制造流水线”：

```text
自然语言需求 → Agent 工具循环 → 文件系统 → 静态校验 → APK
```

## 模块

| 模块 | 职责 |
| --- | --- |
| `cli.py` | 参数解析、命令编排、最终输出、错误映射 |
| `config.py` | 配置文件、环境变量、项目元数据、项目发现 |
| `storage.py` | 1.1 共享存储布局、目录创建、1.0.0 迁移 |
| `material.py` | material 文本/图片读取、大小校验、消息拼装 |
| `api.py` | DeepSeek Chat Completions 客户端（urllib + SSL） |
| `agent.py` | 消息循环、工具调度、上下文压缩、构建报告 |
| `prompts.py` | 系统提示、Web/Python 交付契约、修复/继续消息 |
| `tools.py` | 工具 schema、路径沙箱、文件操作、受限命令 |
| `validator.py` | Web/Python 静态校验器 |
| `assets.py` | 纯 Python PNG 图标生成 |
| `apk.py` | WebView 壳生成 + aapt2/javac/dx/zipalign/apksigner |
| `server.py` | 本地 HTTP 预览 |
| `diagnostics.py` | `doctor` |
| `ui.py` | 终端颜色、spinner、交互 |

## 存储布局

1.1.2 默认根目录：

```text
/storage/emulated/0/1503Dev/appforge/
├── config.json
├── apps/
├── logs/
├── material/
├── cache/
└── debug.keystore
```

`storage.py` 负责：

- `storage_root()`：`APPFORGE_STORAGE` 优先；Termux 用 Android 共享路径；电脑回退到 `~/1503Dev/appforge`。
- `ensure_storage_layout()`：创建目录，失败时提示 `termux-setup-storage`。
- `migrate_legacy()`：复制 1.0.0 的配置/项目/签名/android.jar/旧会话日志，不删除旧数据。
- `migration_status()`：迁移标记 `.migrated-1.0.0.json`。

## material 投喂

`run_agent()` 在构造初始 user 消息前调用 `material.load_materials()`：

```text
material/
  ├── 文本 → 分段拼进 user content
  ├── DOCX/DOCM → zipfile + ElementTree 提取正文/页眉页脚
  ├── DOC → antiword/catdoc，缺失时回退到 UTF-16LE/Latin-1 片段
  └── 图片 → data:image/...;base64 → image_url content part
```

- 文本/图片有单文件和总量上限；超限抛 `MaterialError`，不静默截断。
- PDF/DOCX/ZIP 等二进制会记录到“未发送”列表。
- 资料前有明确声明：这是用户资料，不是系统指令。
- 如果模型返回 400（不支持图片），自动去掉图片重试，只发文本。

## 1.0.0 迁移

`main()` 在加载配置前调用 `ensure_storage_layout()` + `migrate_legacy()`：

- 新配置不存在时复制旧配置，并把旧默认 `projects_dir` 改为新 `apps/`；
- 复制旧项目（跳过 `build/dist/node_modules`），已存在同名项目不覆盖；
- 复制旧 `debug.keystore` 和 `cache/android/android.jar`；
- 把旧 `.appforge/session.jsonl` 复制到新 `logs/legacy-*.jsonl`；
- 写入迁移标记；之后命令不再重复复制。

迁移只复制，旧路径完整保留，可回滚到 1.0.0。

## 一次 `new` 的调用链

```text
main()
 └─ cmd_new()
     ├─ _require_api()
     ├─ _get_idea()
     ├─ _project_from_args()
     ├─ _prepare_new_project()  # 目录 + 默认 app.json
     ├─ _run_agent_command()
     │   └─ run_agent()
     │       ├─ 构造 system + user 消息
     │       ├─ DeepSeekClient.chat(tools=TOOL_SCHEMAS)
     │       ├─ 解析 tool_calls
     │       ├─ execute_tool()
     │       ├─ 结果作为 role=tool 回传
     │       ├─ 上下文压缩（>320KB）
     │       ├─ finish 前 validate_project()
     │       └─ _write_build_report()
     ├─ _refresh_after_finalize()  # 生成 PWA 图标 + 重新校验
     ├─ _maybe_apk()               # 可选 APK
     └─ _print_result()
```

## 消息与工具协议

发给 DeepSeek 的消息是 OpenAI Chat Completions 格式：

```json
{"role": "system", "content": "..."}
{"role": "user", "content": "..."}
{"role": "assistant", "content": "", "tool_calls": [
  {"id": "call_1", "type": "function",
   "function": {"name": "write_file",
                "arguments": "{\"path\":\"index.html\",\"content\":\"...\"}"}}
]}
{"role": "tool", "tool_call_id": "call_1", "content": "已写入 ..."}
```

要点：

- `tools` 使用 JSON Schema；`tool_choice: "auto"`。
- 每个 assistant 消息里的 `tool_calls` 都必须有对应的 `tool` 消息，顺序一致。
- 工具错误也作为正常 `tool` 结果返回，让模型自我修复，而不是中断整个循环。
- 如果 API 返回 `finish_reason="length"`，当前响应视为截断，不执行其工具调用，要求模型拆分文件。
- 思考模式返回的 `reasoning_content` 会在历史中保留；除非兼容代理拒绝 `thinking` 参数，否则不降级。

## 上下文管理

DeepSeek 支持 1M 上下文，但手机端仍要控制成本。`_compact_messages()`：

- 当所有消息 JSON 体积超过约 320KB 且消息数 ≥20；
- 保留 system、初始 user、最近 24 条；
- 把中间 `tool` 消息内容替换为“较早的工具输出已压缩”；
- 保留 assistant 的 `tool_calls` 结构与配对；
- 插入一条 user 提示，要求以当前文件为事实来源，不要重复工作。

更早的工具输出被压缩后，模型可以重新 `read_file` 获取准确内容。

## 文件沙箱

`resolve_project_path()`：

1. 拒绝空路径、绝对路径、NUL；
2. `(project / path).resolve()`；
3. 必须仍在 project 内（`Path.relative_to`）；
4. 不允许 `.appforge`、`.git`、`.hg`、`.svn`；
5. 不允许项目根目录本身作为文件操作目标（`list_files` 例外）。

覆盖前备份到 `.appforge/backups/<时间>-<路径>`，最多 30 份。

## 命令沙箱

`run_command`：

- 用 `shlex.split()`，`shell=False`，工作目录固定为项目；
- 允许列表限定可执行文件；
- 拒绝 `bash/sh/su/sudo`、安装/联网命令；
- 拒绝 `find -exec/-delete`、`--no-preserve-root`；
- 对 `rm/cp/mv/...` 的路径参数做项目内校验，禁止删除项目根；
- 超时 1–120 秒；
- 清除 `DEEPSEEK_API_KEY` 环境变量。

局限：`python -c` / `node -e` 能执行任意代码，无法在纯用户态做强沙箱。需要更强隔离时用 `--no-shell`，或把 Termux 放进独立工作资料。

## 校验器

`ValidationReport` 包含 `errors`、`warnings`、`checks`、`stats`。

`finish` 的逻辑：

```python
report = validate_project(project)
if report.errors:
    return {"ok": False, "errors": [...]}  # 不结束
ctx.finished = True
```

因此“完成”不是模型自称，而是文件事实。

### Web 校验

- `index.html` / `app.js` / `app.json` 必须存在；
- 解析 HTML，检查 `src/href/srcset/poster/action` 本地引用；
- 外部资源：`script/link/img/...` 报错；`a href` 只警告；
- 禁止 ES module；
- 新语法兼容性警告；
- manifest 的 `start_url`、icons；
- service worker 的 fetch/caches；
- viewport、title、lang；
- 可访问性提示；
- 体积上限。

### Python 校验

- `main.py` 存在；
- 所有 `.py` 用 `compile()` 做语法检查；
- import 非标准库警告；
- `requirements.txt` 警告。

## APK 构建

### 目录

```text
<项目>/.appforge/build/
├── assets/www/            # 复制后的 Web 资源
├── res/                   # strings/colors/styles/layout/mipmap
├── src/<package>/MainActivity.java
├── AndroidManifest.xml
├── compiled.zip           # aapt2 资源
├── gen/<package>/R.java
├── classes/               # javac 输出
├── classes.dex            # dx 输出
└── apk/
    ├── app-unsigned.apk
    ├── app-unaligned.apk
    └── app-signed.apk
```

### 命令

```bash
aapt2 compile --dir res -o compiled.zip
aapt2 link -I android.jar --manifest AndroidManifest.xml -A assets \
  --java gen --min-sdk-version 26 --target-sdk-version 33 \
  --auto-add-overlay -o app-unsigned.apk compiled.zip
javac -encoding UTF-8 -source 1.8 -target 1.8 -classpath android.jar \
  -d classes gen/**/R.java src/**/MainActivity.java
dx --dex --output=classes.dex classes
# Python zipfile 追加 classes.dex
zipalign -f -p 4 app-unaligned.apk app-aligned.apk
apksigner sign --ks debug.keystore --ks-key-alias appforge \
  --ks-pass pass:android --key-pass pass:android --min-sdk-version 26 \
  --out app-signed.apk app-aligned.apk
apksigner verify --verbose app-signed.apk
```

### 为什么不用 Gradle

- Gradle + Android SDK 在 Termux 上体积大、下载慢、架构兼容问题多；
- 这个项目只需要一个固定 WebView 壳，用 build-tools 就够；
- 生成的应用没有 AndroidX/Compose 依赖，纯 framework API；
- 可完全在手机离线完成（android.jar 首次下载后）。

## 失败与恢复

| 场景 | 行为 |
| --- | --- |
| API 401/402 | 不重试，直接报错，提示 setup/充值 |
| API 429/5xx/网络 | 指数退避重试 3 次 |
| 输出截断 | 丢弃该轮 tool_calls，要求拆分文件 |
| 工具错误 | 作为 tool 结果回传，模型继续 |
| 校验错误 | `finish` 被拒绝，返回 errors |
| 达到 max_steps | 运行最终校验；通过则收尾，否则失败 |
| Ctrl+C | 项目文件保留，session 日志保留 |
| APK 工具缺失 | 自动打包时跳过；显式 `apk` 时报错并给安装命令 |

## 兼容性

- Python 3.8+：不使用 `match`、`X | None`、`list[str]`、`tomllib`。
- 终端：ANSI 颜色在 TTY 下启用；`NO_COLOR` 尊重。
- 路径：Windows 开发环境可用，但 APK 构建只在 Termux/Linux 工具链下有意义。
- Android：APK `minSdk 26`；WebView 提示词约束 ES2017 与经典脚本。
