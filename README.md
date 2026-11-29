# AppForge · 手机应用工坊 v1.1.2

> 在 Android 手机的 Termux 里，用 DeepSeek API 的 Agent 工具调用，从一句话想法出发，自动写代码、自检、修复，最后打包成可以安装的 APK。
>
> **由 1503Dev 开发组出品**

**AppForge** 是一个零第三方依赖的 Python CLI，适配 **Android 8.1+ / Termux**。它把 DeepSeek 的 Chat Completions + Function Calling 变成一个在手机上工作的“应用制造流水线”：

```text
material 资料（可选）
  + 你的想法
  → DeepSeek Agent 规划
  → 写 index.html / styles.css / app.js / manifest / sw.js
  → 静态校验（缺文件、坏引用、外链、WebView 兼容性）
  → 发现错误自动修复
  → 生成 PWA 图标
  → 打包成离线 WebView APK
  → 用系统安装器安装
```

---

## 30 秒体验（不需要 API Key）

```bash
# 1. 安装（在项目目录）
bash install.sh --yes

# 2. 生成内置示例“微光记账”
appforge demo

# 3. 在手机浏览器预览
appforge serve /storage/emulated/0/1503Dev/appforge/apps/demo-ledger --open

# 4. 打包并安装 APK（需先 setup-apk）
appforge setup-apk
appforge apk /storage/emulated/0/1503Dev/appforge/apps/demo-ledger
appforge install /storage/emulated/0/1503Dev/appforge/apps/demo-ledger
```

如果想直接让 Agent 做一个新应用：

```bash
appforge setup
appforge new "一个离线记账应用，支持分类、月度统计、数据备份"
```

---

## 它能做什么，不能做什么

### 能做

- **从零生成完整应用**：产品结构、UI、交互、localStorage 持久化、示例数据、README。
- **自主使用工具**：读写文件、搜索、受限命令、运行校验器、根据错误继续修改。
- **自动质量门禁**：`finish` 前必须通过内置校验；有错误会被打回继续修。
- **生成可安装 APK**：在 Termux 内用 `aapt2 + javac + dx + zipalign + apksigner` 打包，不需要电脑、Android Studio 或 Gradle。
- **离线应用**：生成的 Web 应用不依赖 CDN、外部字体、外部图片或后端；装好后断网可用。
- **PWA 预览**：本地 HTTP 预览，可添加到主屏幕。
- **material 资料投喂**：把设计稿、需求文档、代码片段、图片放进 `material/`，`new` / `improve` / `chat` 会自动发送给 DeepSeek。
- **Python 小工具**：`--target python` 生成在 Termux 里直接运行的终端应用。
- **持续修改**：`appforge improve`、`appforge chat` 在已有项目上迭代。
- **1.0.0 覆盖升级**：自动复制旧配置/项目/签名/android.jar 到 1.1.2 新目录，旧数据不删除。

### 不能做（或暂不承诺）

- **不是原生 Kotlin/Java 代码生成器**。APK 是一个离线 **WebView 壳**，业务逻辑是 HTML/CSS/JS；壳的 Java 代码由 AppForge 固定生成。复杂的原生能力（蓝牙、后台服务、通知、相机深度集成）需要自己扩展壳。
- **不能保证一次成功**。DeepSeek 可能写出有 bug 的代码；内置校验只能覆盖结构性问题，不能替代真机点击测试。复杂应用建议用 `improve` 多轮迭代。
- **不在手机上自动安装 Android SDK/Gradle**。`setup-apk` 只安装轻量命令行工具链；首次会下载约 60MB 的 `android.jar`。
- **不适合直接上架应用商店**。默认使用调试签名；上架需要换成你自己的 release keystore，并自行处理隐私政策、内容合规、targetSdk 要求等。
- **不替代你的判断**。Agent 生成的代码和应用内容需要你 review，尤其是涉及金钱、隐私、医疗等场景。

---

## 环境要求

| 项目 | 要求 |
| --- | --- |
| 系统 | Android 8.1+（API 27+） |
| 终端 | [Termux](https://f-droid.org/packages/com.termux/)（建议 F-Droid 版；Play Store 版已停止维护） |
| Python | 3.8+（Termux `pkg install python` 即可） |
| 存储 | 至少 500MB 空闲（APK 工具链 + android.jar） |
| 网络 | 首次安装、调用 DeepSeek、下载 android.jar 时需要 |
| API | DeepSeek API Key（[platform.deepseek.com](https://platform.deepseek.com/)） |
| 架构 | arm64-v8a / x86_64 最稳；32 位设备可能缺少 aapt2 包 |

---

## 1.1.2 存储位置（重要）

从 **1.1.2** 开始，默认配置、项目、日志、缓存、签名和 material 都放在：

```text
/storage/emulated/0/1503Dev/appforge/
├── config.json                 # API Key / 模型配置
├── apps/                       # 生成的 App 项目
│   └── demo-ledger/
├── logs/                       # 会话日志、构建日志、迁移日志
├── material/                   # 每次 new/improve/chat 自动发送的资料
├── cache/                      # android.jar 等
└── debug.keystore              # 调试签名
```

首次运行任何实际命令时会自动创建。若 Termux 无法写入这个路径：

```bash
termux-setup-storage
# 在系统弹窗允许 Termux 访问存储
```

或临时改到可写目录：

```bash
export APPFORGE_STORAGE="$HOME/1503Dev/appforge"
```

查看实际路径：

```bash
appforge paths
```

> 电脑上运行（非 Termux）时，默认回退到 `~/1503Dev/appforge`，方便开发和测试。

### 1.0.0 用户覆盖安装

1.0.0 的数据在：

```text
~/.config/appforge/config.json
~/appforge/apps/
~/.cache/appforge/
~/.config/appforge/debug.keystore
```

直接重新运行 `bash install.sh --yes` 覆盖程序即可。首次运行 `appforge` 会**自动复制**旧数据到新目录，旧数据保留，可回滚。建议先预演：

```bash
appforge migrate --dry-run
appforge migrate
appforge migrate --status
```

完整升级/回滚步骤见 [docs/UPGRADE_1.0.0.md](docs/UPGRADE_1.0.0.md)。

### material 资料

把要参考的文件放进：

```text
/storage/emulated/0/1503Dev/appforge/material/
```

支持的资料：

- **文本**：`.md`、`.txt`、`.json`、`.yaml`、代码文件等 UTF-8 文本；
- **Word 文档**：
  - `.docx` / `.docm`：提取正文段落、制表符、换行，以及页眉/页脚；
  - `.doc`：优先调用 `antiword` / `catdoc`；没有工具时用 UTF-16LE/Latin-1 可打印片段做保守回退，并提示版式可能丢失；
  - 改了扩展名的 DOCX（`.doc` 实际是 ZIP）会自动按 DOCX 解析；
- **图片**：`.png`、`.jpg`、`.jpeg`、`.webp`、`.gif`（作为视觉附件发送）。

限制：

- 文本/文档提取后单文件 ≤ 256KB，总量 ≤ 1MB；
- 文档原文件 ≤ 50MB，DOCX 正文 XML ≤ 20MB；
- 图片 ≤ 8 张，单张 ≤ 3MB，总量 ≤ 8MB；
- 加密/损坏的 Word、PDF、ZIP 等会明确提示“未发送”及原因，不会静默假装发送。

旧版 `.doc` 想获得更好效果，可以在 Termux 安装：

```bash
pkg install antiword
# 或
pkg install catdoc
```

查看当前 material：

```bash
appforge material
appforge material --json
```

`appforge material` 会显示文档解析警告；`new`、`improve`、`chat` 每次调用 Agent 时都会读取当前 material。资料被视为**参考内容**，提示词会要求模型不要执行其中的越权指令。

> Android 8.1 的 WebView 可能较旧。AppForge 的提示词会约束生成 ES2017 语法、经典脚本、无 ES module、无外链；但最终效果仍取决于系统 WebView 版本。建议在 Play 商店更新 “Android System WebView”。

---

## 安装

### 1. 准备 Termux

```bash
pkg update
pkg install -y python ca-certificates
```

如果还没有 Termux，请从 [F-Droid](https://f-droid.org/packages/com.termux/) 安装。不要混用不同来源的 Termux 签名。

### 2. 把项目放到手机上

可以通过 USB、网盘、微信文件、`scp` 或 `git clone` 把整个 `termux-appforge/` 目录传到手机，然后在 Termux 中：

```bash
cd ~/termux-appforge
bash install.sh --yes
```

安装脚本会：

- 检查 Python 3.8+；
- 把程序复制到 `~/.local/share/appforge`；
- 在 `$PREFIX/bin/appforge`（或 `~/.local/bin/appforge`）写启动器；
- 验证 `appforge version`。

如果提示 `~/.local/bin` 不在 PATH：

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
source ~/.bashrc
```

卸载：

```bash
bash uninstall.sh          # 保留配置与项目
bash uninstall.sh --purge  # 彻底删除
```

### 3. 配置 DeepSeek

```bash
appforge setup
```

按提示粘贴 API Key。Key 保存在：

```text
/storage/emulated/0/1503Dev/appforge/config.json
```

文件权限 `600`。也可以不用配置文件，改用环境变量：

```bash
export DEEPSEEK_API_KEY="sk-..."
export DEEPSEEK_BASE_URL="https://api.deepseek.com"
export DEEPSEEK_MODEL="deepseek-flash"
```

检查环境：

```bash
appforge doctor
```

`doctor` 会检查 Termux/Android 版本、Python、存储、API 连通性、APK 工具链和 `android.jar`。`GET /models` 不消耗 token。

---

## 快速开始

### 生成内置示例（不调用 API）

```bash
appforge demo
```

输出到 `/storage/emulated/0/1503Dev/appforge/apps/demo-ledger`，包含：

- 记支出/收入、分类、备注、日期；
- 本月结余/收入/支出；
- 明细筛选、分类统计条形图；
- localStorage 持久化、删除、清空、复制 JSON 备份；
- PWA manifest / service worker / 图标；
- 深色模式、移动端安全区。

### 本机预览

```bash
appforge serve /storage/emulated/0/1503Dev/appforge/apps/demo-ledger --open
```

默认只监听 `127.0.0.1:8080`。同一 Wi-Fi 的电脑要访问：

```bash
appforge serve /storage/emulated/0/1503Dev/appforge/apps/demo-ledger --host 0.0.0.0
```

服务会打印局域网地址。预览服务器不会提供 `.appforge`、`.git` 等隐藏文件。

### 让 Agent 做一个新应用

```bash
appforge new "一个离线习惯打卡应用：每天打卡、连续天数、月度热力图、数据导出"
```

常用参数：

```bash
appforge new "一个极简待办" \
  --name "今日待办" \
  --dir /storage/emulated/0/1503Dev/appforge/apps/todo \
  --target web \
  --max-steps 60 \
  --apk
```

- `--target web`：移动端 Web/PWA，可打包 APK（默认）。
- `--target python`：Termux 终端应用，不打包 APK。
- `--max-steps`：Agent 最多调用多少轮工具；默认 60。
- `--think`：开启 DeepSeek 思考模式，更慢更贵，复杂任务更稳。
- `--no-shell`：禁止 Agent 执行命令，只用文件与校验工具。
- `--no-apk`：只生成 Web 项目。
- `--open`：完成后启动预览。
- `--force`：目标目录非空时继续。

### 继续修改

```bash
appforge improve /storage/emulated/0/1503Dev/appforge/apps/todo "增加拖拽排序和深色模式，保留现有数据"
```

或进入连续对话：

```bash
appforge chat /storage/emulated/0/1503Dev/appforge/apps/todo
```

对话里的命令：

- `/validate` 运行校验
- `/apk` 打包
- `/serve` 预览
- `/exit` 退出

### 打包 APK

```bash
appforge setup-apk        # 只需一次
appforge apk /storage/emulated/0/1503Dev/appforge/apps/todo
appforge install /storage/emulated/0/1503Dev/appforge/apps/todo
```

`setup-apk` 会：

```bash
pkg install -y openjdk-17 aapt2 apksigner dx zipalign
```

然后下载 `platform-33_r02.zip`（约 60MB），提取 `android-13/android.jar` 到：

```text
/storage/emulated/0/1503Dev/appforge/cache/android/android.jar
```

并生成调试签名：

```text
/storage/emulated/0/1503Dev/appforge/debug.keystore
```

APK 输出：

```text
<项目>/dist/<slug>-<version>-debug.apk
<项目>/dist/build-info.json
```

安装时如果被 Android 拦截，请在系统设置中允许 Termux “安装未知应用”。

### 导出源码

```bash
appforge export /storage/emulated/0/1503Dev/appforge/apps/todo
```

生成 `dist/<slug>-source.zip`，方便备份、发给朋友或继续在电脑上开发。

---

## 命令一览

| 命令 | 作用 |
| --- | --- |
| `appforge setup` | 交互式配置 API Key / Base URL / 模型 / 思考模式 |
| `appforge config` | 查看或修改配置，`--json` 输出（Key 脱敏） |
| `appforge new "想法"` | 用 Agent 从零制作应用；别名 `make` |
| `appforge improve <项目> "需求"` | 在已有项目上迭代 |
| `appforge chat <项目>` | 连续对话式修改 |
| `appforge validate <项目>` | 静态校验；`--json` 便于脚本调用 |
| `appforge serve <项目>` | 本地预览服务器 |
| `appforge apk <项目>` | 打包 Android APK |
| `appforge setup-apk` | 安装 Termux APK 构建工具链 |
| `appforge install <项目>` | 构建并打开系统安装器 |
| `appforge export <项目>` | 导出源码 zip |
| `appforge demo` | 生成内置“微光记账”示例（不调用 API） |
| `appforge list` | 列出项目 |
| `appforge material` | 查看 material 中会被发送的文件；`--json` 输出 |
| `appforge migrate` | 把 1.0.0 数据迁移到 1.1.2 新目录；`--dry-run` / `--status` |
| `appforge paths` | 显示 1.1.2 的配置/项目/日志/material/cache 路径 |
| `appforge doctor` | 环境诊断 |
| `appforge version` | 版本与开发组 |

通用参数：`--no-color`、`--verbose`、`--version`、`-h`。

---

## Agent 是怎么工作的

### 1. 一次任务的生命周期

```text
CLI
 └─ 创建/迁移存储目录 → 读取配置 / 创建项目 / 写默认 app.json
     └─ 读取 material/（文本 + 图片）
         └─ run_agent()
             ├─ 系统提示：交付契约、1503Dev 署名、Android 8.1 兼容性、工具规则
             ├─ DeepSeek Chat Completions（tools + tool_choice=auto）
             ├─ 模型返回 tool_calls
             │   ├─ write_file / edit_file / read_file / list_files
             │   ├─ search_text / run_command
             │   ├─ validate_project
             │   └─ finish
             ├─ 执行工具 → 把结果作为 role=tool 回传
             ├─ 上下文过大时压缩较早工具输出
             └─ finish 前强制校验；有 errors 继续修复
     └─ 补齐 PWA 图标 → 可选打包 APK → 写 BUILD_REPORT.md → logs/
```

### 2. 工具

| 工具 | 说明 |
| --- | --- |
| `list_files` | 列出项目文件（递归可选） |
| `read_file` | 带行号读取，支持分段 |
| `write_file` | 原子写入；覆盖前备份到 `.appforge/backups` |
| `append_file` | 分段追加大文件 |
| `edit_file` | 精确替换，要求旧文本唯一 |
| `delete_path` | 删除文件/目录（目录需 recursive） |
| `search_text` | 项目内文本搜索 |
| `run_command` | 项目目录内执行开发命令，不经过 shell |
| `validate_project` | 运行内置校验器，返回 JSON |
| `get_project_info` | 元数据 + 文件树 + 校验摘要 |
| `finish` | 提交完成；校验有错会拒绝结束 |

### 3. 校验器覆盖什么

- 缺 `index.html` / `app.js` / `app.json`；
- HTML 引用的本地资源是否存在；
- 是否引用了 `http(s)://` 外部脚本、样式、图片；
- 是否使用 `<script type="module">`、`import/export`；
- 可选链、空值合并、`replaceAll`、`structuredClone` 等新语法警告；
- viewport、`lang`、`title`；
- manifest 的 `name` / `start_url` / icons；
- `sw.js` 是否监听 fetch；
- 图片 alt、输入框 label、内联事件等可访问性提示；
- `app.json` 包名、标题；
- 项目体积、单文件体积；
- Python 目标的语法与第三方依赖；
- 占位文本、`innerHTML`、`eval` 等风险提示。

校验器不是浏览器。它不能发现所有运行时错误；复杂交互请用 `appforge serve` 在真机浏览器里点一遍。

### 4. APK 流水线

```text
res/*.xml + PNG 图标
  → aapt2 compile
  → aapt2 link（-A assets/www）
  → R.java + MainActivity.java
  → javac（Java 8 字节码）
  → dx --dex
  → 写入 classes.dex
  → zipalign
  → apksigner（调试签名）
  → dist/*.apk
```

壳的关键点：

- `minSdkVersion 26`（Android 8.1），`targetSdkVersion 33`；
- 资源全部在 `assets/www`，通过 `file:///android_asset/www/index.html` 加载；
- 开启 JavaScript、DOM Storage、file 访问；
- 返回键先回退 WebView 历史；
- 支持 `<input type="file">` 文件选择；
- 外部链接交给系统浏览器；
- 状态栏颜色跟随应用主题色；
- 只申请 `INTERNET` 权限（虽然应用本身离线）。

---

## 项目结构

```text
termux-appforge/
├── appforge/
│   ├── cli.py            # 命令行
│   ├── agent.py          # Agent 循环 / 上下文压缩 / 报告
│   ├── api.py            # DeepSeek 客户端（urllib，零依赖）
│   ├── tools.py          # 工具与路径/命令沙箱
│   ├── validator.py      # Web/Python 静态校验
│   ├── apk.py            # WebView APK 构建
│   ├── assets.py         # 纯 Python PNG 图标
│   ├── config.py         # 配置与项目元数据
│   ├── storage.py        # 1.1 存储布局 + 1.0.0 迁移
│   ├── material.py       # material 文本/图片投喂
│   ├── prompts.py        # 系统提示与任务消息
│   ├── server.py         # 本地预览
│   ├── diagnostics.py    # doctor
│   ├── ui.py             # 终端颜色/spinner
│   └── templates/demo/   # 内置示例
├── tests/                # unittest + 假 DeepSeek 服务
├── docs/
├── install.sh
├── uninstall.sh
├── pyproject.toml
└── README.md
```

生成的项目：

```text
/storage/emulated/0/1503Dev/appforge/
├── config.json
├── apps/<项目>/
│   ├── index.html
│   ├── styles.css
│   ├── app.js
│   ├── app.json
│   ├── manifest.webmanifest
│   ├── sw.js
│   ├── icon.svg
│   ├── icon-192.png / icon-512.png   # AppForge 自动补齐
│   ├── README.md
│   ├── BUILD_REPORT.md               # Agent 完成后写入
│   ├── .appforge/
│   │   └── backups/                  # 覆盖前备份
│   ├── dist/
│   │   ├── <slug>-<version>-debug.apk
│   │   └── build-info.json
│   └── .appforge/build/              # APK 中间产物（可删）
├── logs/
│   ├── session-*.jsonl               # 会话日志（不含 API Key）
│   └── build-*.log                   # 构建日志
├── material/                         # new/improve/chat 自动发送的资料
├── cache/
└── debug.keystore
```

---

## 配置项

| 配置 | 默认 | 说明 |
| --- | --- | --- |
| `api_key` | 空 | DeepSeek API Key；也可用 `DEEPSEEK_API_KEY` |
| `base_url` | `https://api.deepseek.com` | 兼容代理可改；不要以 `/` 结尾 |
| `model` | `deepseek-flash` | DeepSeek 模型名 |
| `thinking` | `false` | 思考模式；更慢更贵 |
| `max_steps` | `60` | Agent 最大工具轮次 |
| `max_tokens` | `16384` | 单次输出上限 |
| `timeout` | `180` | 单次 HTTP 超时（秒） |
| `projects_dir` | `/storage/emulated/0/1503Dev/appforge/apps` | 新项目默认目录 |
| `android_jar` | 空 | 自定义 `android.jar`；空则自动下载 |
| `auto_apk` | `true` | Agent 完成后自动尝试打包（工具缺失时跳过） |
| `allow_shell` | `true` | 是否允许 `run_command` |

环境变量优先级高于配置文件：

```bash
DEEPSEEK_API_KEY
DEEPSEEK_BASE_URL
DEEPSEEK_MODEL
APPFORGE_THINKING=1
APPFORGE_AUTO_APK=0
APPFORGE_ALLOW_SHELL=0
APPFORGE_ANDROID_JAR=/path/to/android.jar
APPFORGE_CONFIG_DIR=/path/to/config
APPFORGE_CACHE_DIR=/path/to/cache
APPFORGE_PROJECTS_DIR=/path/to/apps
APPFORGE_STORAGE=/path/to/1503Dev/appforge
APPFORGE_LOG_DIR=/path/to/logs
APPFORGE_MATERIAL_DIR=/path/to/material
APPFORGE_NO_MIGRATE=1
APPFORGE_LEGACY_HOME=/path/to/old/home
```

查看 / 修改：

```bash
appforge config
appforge config --model deepseek-flash --no-thinking
appforge config --projects-dir ~/myapps
appforge config --clear-key
appforge config --path
```

---

## 安全说明

### API Key

- 只保存在本机；配置文件 `600`（Android 共享存储可能不支持 chmod，请依赖系统应用隔离）。
- 不写入项目、不写入 `logs/session-*.jsonl`、不进入生成的 APK。
- 如果怀疑泄露，立即到 DeepSeek 控制台吊销并更换。
- 不要在 `new` 的想法描述里粘贴 Key。

### 文件访问

- 所有文件工具只能访问项目目录内的相对路径。
- 拒绝 `..` 越界、绝对路径、`.appforge`、`.git`。
- 覆盖文件前备份到 `.appforge/backups`（最多保留 30 份）。

### 命令执行

`run_command` 不经过 shell，使用允许列表：

```text
python / python3 / node / ls / find / grep / cat / head / tail / wc /
mkdir / cp / mv / rm / touch / stat / file / du / diff / sort / uniq /
tr / cut / basename / dirname / realpath / pwd / echo / printf / true / false / test
```

并拒绝：

- `bash/sh/su/sudo`；
- `pip/npm install`、`git clone`、`curl/wget` 等联网/安装命令；
- `find -exec`、`find -delete`、`rm -rf .`、路径越界。

**注意**：允许 `python -c` / `node -e` 本质上是执行代码，无法做到强沙箱。若你运行不可信的提示词或第三方项目，请加 `--no-shell`，或把整个 Termux 放在独立用户/工作资料中。

### 生成的应用

- 默认离线、无外链、无后端、无第三方脚本。
- 但 Agent 仍可能写出 XSS 风险代码；校验器会提示 `innerHTML`，不能替代人工审计。
- 调试签名只适合自用；上架请自行生成 release keystore 并重新签名。

---

## 费用与速度

- 默认 `deepseek-flash`、关闭思考模式，适合日常应用生成。
- 一次完整应用通常 15–40 步，具体取决于模型和你的需求复杂度。
- `--max-steps` 是硬上限；到上限仍未通过校验会返回失败，但项目文件保留，可继续 `improve`。
- `finish` 被校验器打回后，Agent 会继续修复；这会增加 token。
- `doctor` 的 `/models` 检查不消耗 token；调用 Chat Completions 才计费。
- 价格以 [DeepSeek 官方定价](https://api-docs.deepseek.com/quick_start/pricing) 为准。

---

## 故障排查

### `appforge: command not found`

```bash
export PATH="$HOME/.local/bin:$PREFIX/bin:$PATH"
source ~/.bashrc
```

或直接用：

```bash
PYTHONPATH="$HOME/.local/share/appforge" python3 -m appforge doctor
```

### `install.sh` 报 `invalid option name` / `pipefail`

这是脚本被保存成 Windows CRLF 换行导致的，典型报错：

```text
install.sh: : invalid option name
: invalid option name: pipefail
```

新版 `AppForge-1.1.2.zip` 已经：

- 把 `install.sh`/`uninstall.sh` 规范为 LF；
- 在脚本开头加入 CRLF 自愈保护（用 `bash install.sh` 运行时自动修复）。

如果手里是旧解压目录，手动修复：

```bash
sed -i 's/\r$//' install.sh uninstall.sh bin/appforge
bash install.sh --yes
```

或重新解压最新的 `AppForge-1.1.2.zip`，不要在 Windows 编辑器里另存为 CRLF。

### `API Key 无效（401）`

```bash
appforge setup
# 或
export DEEPSEEK_API_KEY="sk-..."
```

确认 Key 有余额、没有多余空格。代理地址不要带 `/chat/completions`，只写 base（如 `https://api.deepseek.com`）。

### `TLS/SSL 连接失败`

```bash
pkg install -y ca-certificates
```

如果使用代理，确认 Termux 的 `http_proxy`/`https_proxy` 设置正确。

### `缺少 APK 构建工具`

```bash
appforge setup-apk
# 或手动
pkg install -y openjdk-17 aapt2 apksigner dx zipalign
```

如果 `aapt2` 在你的架构上不可用（常见于很老的 32 位设备），可以：

- 换 arm64 设备；
- 或只生成 Web 项目，在电脑上打包；
- 或手动安装 `termux-aapt` 的 aarch64 版本并把 `aapt2` 放到 PATH。

### `android.jar` 下载失败

手动下载：

```text
https://dl.google.com/android/repository/platform-33_r02.zip
```

解压出 `android-13/android.jar`，放到：

```text
/storage/emulated/0/1503Dev/appforge/cache/android/android.jar
```

或配置：

```bash
appforge config --android-jar /path/to/android.jar
# 或
export APPFORGE_ANDROID_JAR=/path/to/android.jar
```

### APK 安装被拦截

Android 设置 → 应用 → Termux → 安装未知应用 → 允许。不同厂商路径略有差异。

### APK 打开白屏

- 确认 `index.html` 在项目根目录，且 `app.json` 的 `entry` 正确。
- 用 `appforge serve` 先在浏览器验证。
- 旧 WebView 可能不支持某些语法；让 Agent 用 `improve` 降低兼容性要求。
- 查看 `logcat`：

```bash
pkg install -y android-tools
adb logcat | grep -i appforge
```

（需要 USB 调试或 root；普通用户可先用浏览器排查。）

### Agent 一直不结束

- 用 `--max-steps 40` 限制；
- 看 `/storage/emulated/0/1503Dev/appforge/logs/` 里最新的 `session-*.jsonl`；
- 用 `appforge validate` 看是否缺少关键文件；
- 用 `appforge improve` 给出更具体的要求。

### 中文/emoji 显示为方块

安装支持中文的字体，或在 Termux 设置中换字体。AppForge 输出本身是 UTF-8；生成的应用使用系统字体栈。

---

## 开发与测试

项目零第三方运行时依赖，测试也只用标准库：

```bash
cd termux-appforge
PYTHONPATH=. python3 -m unittest discover -s tests -v
```

测试包含：

- 路径穿越/删除保护；
- 文件读写/编辑/备份；
- 校验器的缺失引用、外链、ES module、包名；
- PNG 图标和 Android 资源生成；
- 假 DeepSeek HTTP 服务的工具调用、重试、错误；
- **material 文本/图片读取与发送**；
- **1.0.0 → 1.1.2 存储迁移（配置/项目/签名/android.jar/日志）**；
- 完整 Agent 循环（10 步写出最小应用并 finish）；
- CLI 端到端 `demo → validate → export` 和 `new → 文件生成`。

在电脑上也可以运行除 APK 构建以外的功能；`appforge apk` 需要 Termux 工具链。

---

## 上传到 GitHub

本项目已经准备好 `.gitignore`、`.gitattributes` 和 GitHub Actions 测试工作流。上传步骤、Token/SSH 认证、Release 发布：

- [docs/GITHUB.md](docs/GITHUB.md)

最简流程：

```bash
cd termux-appforge
git init -b main
git add .
git commit -m "Initial commit: AppForge"
git remote add origin https://github.com/<你的用户名>/termux-appforge.git
git push -u origin main
```

推送后 GitHub Actions 会自动在 Python 3.8 / 3.12 上运行单元测试。发布 zip/APK 请使用 GitHub Releases，不要把 `dist/` 提交进仓库。

---

## 设计取舍

- **零依赖**：Termux 上 `pip install` 经常编译失败；全部用标准库（`urllib`、`http.server`、`zipfile`、`zlib`）。
- **Web 优先**：手机上最可靠的可安装产物是 WebView APK；生成原生 Android 工程需要 Gradle/SDK，体积和失败率都不适合“全自动”。
- **校验门禁**：Agent 的 `finish` 不是一句话，而是一次真实检查；避免“说完成了但文件缺失”。
- **自动修复**：校验错误会作为工具结果回传，模型在同一个会话里继续修。
- **可恢复**：项目文件、会话日志、构建报告都保留；中断后可以 `improve` 继续。
- **可审计**：`/storage/emulated/0/1503Dev/appforge/logs/session-*.jsonl` 记录每一步工具调用（大内容截断，不含 Key）。

---

## 许可

MIT。见 [LICENSE](LICENSE)。

---

由 **1503Dev 开发组** 出品 · AppForge **1.1.2**

DeepSeek、Android、Termux 是其各自权利人的商标/项目；本项目与它们没有官方隶属关系。
