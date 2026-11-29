# AppForge · 手机应用工坊 v1.1.2

在 Termux 里用 DeepSeek Agent 从一句话生成可安装的离线 WebView APK。零第三方依赖。

**能做什么**

· 一句话生成完整应用：UI、交互、localStorage 持久化、PWA 图标、README。
· Agent 自主读写文件、搜索、跑校验器，finish 前强制通过静态校验，出错自动打回修复。
· 在 Termux 内打包可安装 APK：aapt2 + javac + dx + zipalign + apksigner，不需要电脑、Android Studio 或 Gradle。
· 生成应用完全离线，不依赖 CDN、外部字体、图片或后端。
· improve / chat 在已有项目上持续迭代。
· --target python 可生成 Termux 直接运行的终端应用。

**不能做什么**

· 不是原生 Kotlin/Java 生成器。APK 是固定 Java 壳 + HTML/CSS/JS 业务逻辑。蓝牙、后台服务、通知等需自己扩展壳。
· 不保证一次成功。校验器只覆盖结构性问题，复杂交互需 improve 多轮迭代或真机测试。
· 不在手机上自动装 Android SDK/Gradle。setup-apk 只装轻量工具链，首次下载约 60MB android.jar。
· 不适合直接上架。默认调试签名；上架需自备 release keystore 并处理合规。
· 不替代人工审查。生成代码需自行 review，尤其涉及金钱、隐私、医疗。

**环境**

Android 8.1+ · Termux（F-Droid 版）· Python 3.8+ · 至少 500MB 空闲 · DeepSeek API Key。

```bash
pkg update && pkg install -y python ca-certificates
```

**安装**

```bash
cd ~/termux-appforge
bash install.sh --yes
appforge setup          # 粘贴 DeepSeek API Key
appforge doctor         # 环境诊断；GET /models 不消耗 token
```

存储默认在 /storage/emulated/0/1503Dev/appforge/（配置、项目、日志、material、缓存、签名）。无法写入时先 termux-setup-storage，或：

```bash
export APPFORGE_STORAGE="$HOME/1503Dev/appforge"
```

**快速开始**

```bash
appforge demo                                      # 内置示例，不调用 API
appforge serve <项目> --open                        # 浏览器预览
appforge new "离线习惯打卡：打卡、连续天数、热力图、导出"  # Agent 生成
appforge improve <项目> "加拖拽排序和深色模式"           # 迭代
appforge chat <项目>                                # 对话式修改
```

**打包 APK**（只需一次准备）：

```bash
appforge setup-apk
appforge apk <项目>        # 输出 <项目>/dist/<slug>-<version>-debug.apk
appforge install <项目>    # 构建并打开系统安装器
```

**命令**

命令 作用
setup / config 配置 API Key / 模型 / 路径
new / improve / chat 生成、迭代、对话修改
validate 静态校验，--json 可脚本调用
serve 本地预览（默认 127.0.0.1:8080）
apk / install 打包 / 构建并安装
setup-apk 安装 Termux APK 工具链
demo 生成内置“微光记账”示例
export 导出源码 zip
material 查看会发送给 DeepSeek 的资料
doctor 环境诊断

**material 资料**

把需求文档、设计稿、代码片段放进 /storage/emulated/0/1503Dev/appforge/material/，new / improve / chat 每次调用自动发送。

· 文本/文档：.md .txt .json 代码等，单文件 ≤ 256KB，总量 ≤ 1MB；.docx 提取正文，.doc 优先 antiword/catdoc。
· 图片：.png .jpg .webp .gif，≤ 8 张，单张 ≤ 3MB，总量 ≤ 8MB。
· 加密/损坏文件会明确提示“未发送”，不会静默跳过。

**安全要点**

· API Key 只存本机 config.json（600），不写入项目、日志或 APK。
· 文件工具限制在项目目录内，拒绝 ..、绝对路径、.appforge、.git。
· run_command 白名单执行，不经过 shell；拒绝 bash/su/sudo、联网安装命令。
· python -c / node -e 本质是执行代码，不可信场景加 --no-shell。

**故障速查**

· command not found → export PATH="$HOME/.local/bin:$PREFIX/bin:$PATH"
· 401 → appforge setup 检查 Key 和 base URL（不要带 /chat/completions）
· TLS 失败 → pkg install -y ca-certificates
· 缺 APK 工具 → appforge setup-apk
· android.jar 下载失败 → 手动下载 platform-33_r02.zip，解压 android-13/android.jar 到 cache/android/，或 appforge config --android-jar <路径>
· APK 白屏 → 先 appforge serve 在浏览器验证；旧 WebView 用 improve 降兼容性要求
· 安装被拦截 → 系统设置允许 Termux “安装未知应用”

**开发**

零第三方运行时依赖，测试只用标准库：

```bash
PYTHONPATH=. python3 -m unittest discover -s tests -v
```

电脑上可运行除 apk 构建外的全部功能。

**许可**

MIT。DeepSeek、Android、Termux 是各自权利人商标；本项目与其无官方隶属关系。
本项目 AI 工作量 >99%，人工工作量 <1%。