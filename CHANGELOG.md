# Changelog

## 1.1.2 — 2026-11-29

### 安装修复

- 修复 Windows/压缩工具把 `install.sh` 转成 CRLF 后运行报错：
  - `install.sh: : invalid option name`
  - `: invalid option name: pipefail`
- `install.sh` / `uninstall.sh` / `bin/appforge` 规范为 LF。
- 在脚本开头加入 CRLF 自愈保护：用 `bash install.sh` 运行时会自动 `sed` 修复并重新执行。
- 重新打包发布 zip，避免再次出现换行问题。

## 1.1.1 — 2026-11-29

### material：Word 文档支持

- `.docx` / `.docm`：用标准库 `zipfile + ElementTree` 提取 `word/document.xml` 的段落、制表符、换行，以及页眉/页脚文本。
- `.doc`：
  - 若实际是改了扩展名的 DOCX，自动按 DOCX 解析；
  - 若 Termux 安装了 `antiword` 或 `catdoc`，优先调用它们；
  - 否则使用 UTF-16LE / Latin-1 可打印片段做保守回退，并在 material 提示中注明“版式/表格可能丢失，建议另存为 .docx”。
- 文档文本同样受单文件 256KB、总量 1MB 限制；超限或加密/损坏会明确跳过并给出原因。
- `material` 命令、Agent 启动提示都会显示文档解析警告。
- 测试增加 DOCX、伪 DOC、旧版 DOC 回退用例（总计 38 项）。

## 1.1.0 — 2026-11-29

### 存储

- 默认配置、项目、日志、缓存、签名和 material 统一放到：
  `/storage/emulated/0/1503Dev/appforge`
- 首次运行自动创建目录；Termux 无权限时提示 `termux-setup-storage`。
- 新增 `appforge paths` 查看实际路径。
- 新增 `appforge migrate`、`--dry-run`、`--status`，自动/手动迁移 1.0.0 数据：
  - `~/.config/appforge/config.json`
  - `~/appforge/apps/`
  - `~/.cache/appforge/`
  - `~/.config/appforge/debug.keystore`
  - 旧项目 `.appforge/session.jsonl`
- 迁移只复制，不删除旧数据，支持回滚。
- 会话日志从项目内 `.appforge/session.jsonl` 改为集中到 `logs/session-*.jsonl`。
- APK 构建日志额外写入 `logs/build-*.log`。

### material

- 新增 `/storage/emulated/0/1503Dev/appforge/material/`。
- `new`、`improve`、`chat` 每次调用 Agent 时自动发送 material 中的 UTF-8 文本和图片。
- 支持单文件/总量/图片数量限制，超限明确报错；PDF/DOCX/ZIP 等二进制会提示未发送。
- 新增 `appforge material` / `--json` 查看资料。
- 资料被标记为“参考内容”，提示词要求模型不要执行其中的越权指令。
- 模型不支持图片时自动降级为只发送文本。

### 署名

- 工具、README、构建报告、生成应用、APK build-info 均署名 **1503Dev 开发组**。
- 系统提示要求生成应用的 README/关于页保留该署名。

### 其他

- 版本号升级到 1.1.0。
- 安装脚本检测 1.0.0 数据并提示迁移；卸载脚本支持新存储目录。
- 新增 1.0.0 → 1.1.0 升级文档。
- 测试增加到 35 项，覆盖存储迁移、material 文本/图片、Agent 实际发送 material。

## 1.0.0 — 2026-11-28

首个版本。

### 功能

- Termux / Android 8.1+ CLI `appforge`，零第三方 Python 依赖。
- DeepSeek Chat Completions + Function Calling Agent。
- 自主文件工具：list/read/write/append/edit/delete/search。
- 受限命令执行（无 shell、允许列表、项目内路径校验）。
- 内置 Web 应用校验器：缺文件、坏引用、外链、ES module、新语法、manifest、service worker、可访问性、体积。
- `finish` 前强制校验；错误回传自动修复。
- 上下文压缩，控制长任务 token。
- 会话日志 `.appforge/session.jsonl` 与 `BUILD_REPORT.md`。
- 纯 Python PNG 图标生成（PWA + Android mipmap）。
- 内置“微光记账”示例，不调用 API 即可体验完整流程。
- 本地预览服务器，支持 `--host 0.0.0.0` 和 `termux-open-url`。
- WebView APK 构建：`aapt2 + javac + dx + zipalign + apksigner`。
- `setup-apk` 自动安装 Termux 工具链并下载 `android.jar`。
- 调试签名自动生成。
- `doctor` 环境诊断。
- `improve` / `chat` 迭代；`export` 源码 zip；`install` 调系统安装器。
- 中文文档、安装/卸载脚本、unittest 测试（含假 DeepSeek 服务）。

### 已知限制

- APK 是离线 WebView 壳，不生成原生 Kotlin/Java 业务代码。
- 旧 32 位设备可能没有可用的 `aapt2`。
- 调试签名不适合上架。
- 静态校验不能替代真机交互测试。
- `android.jar` 下载没有校验和。
