# Termux / Android 8.1+ 使用指南

> AppForge 1.1.2 · 1503Dev 开发组

## 1. 安装 Termux

从 **F-Droid** 安装：

<https://f-droid.org/packages/com.termux/>

不要使用 Google Play 的旧版 Termux（已停止维护），也不要混装不同签名来源的 Termux 插件，否则 `termux-open` 等命令可能无法通信。

打开 Termux 后先更新：

```bash
pkg update
pkg upgrade -y
pkg install -y python ca-certificates
```

检查：

```bash
python3 --version    # 需要 3.8+
getprop ro.build.version.sdk
```

Android 8.1 对应 SDK 27。AppForge 的 APK `minSdkVersion` 是 26，因此 Android 8.0 也能安装；本项目的目标环境是 8.1+。

## 2. 存储权限

1.1.2 默认把配置、项目、日志、material、缓存写到 Android 共享存储：

```text
/storage/emulated/0/1503Dev/appforge/
```

首次使用前运行：

```bash
termux-setup-storage
```

系统弹出“允许 Termux 访问文件？”时点允许。部分 Android 版本需要重启 Termux 才生效。

如果实在无法写入共享存储，可以临时改用私有目录：

```bash
export APPFORGE_STORAGE="$HOME/1503Dev/appforge"
```

写入 `~/.bashrc` 可持久化：

```bash
echo 'export APPFORGE_STORAGE="$HOME/1503Dev/appforge"' >> ~/.bashrc
source ~/.bashrc
```

## 3. 安装 AppForge 1.1.2

把项目目录传到手机，例如：

```bash
cd ~/storage/shared/Download/termux-appforge
bash install.sh --yes
```

如果是从 Git 仓库获取：

```bash
pkg install -y git
git clone <你的仓库地址> ~/termux-appforge
cd ~/termux-appforge
bash install.sh --yes
```

安装后检查：

```bash
appforge version
# AppForge 1.1.2
# 开发组：1503Dev 开发组

appforge paths
appforge doctor
```

安装脚本只替换程序文件和启动器：

```text
~/.local/share/appforge/
$PREFIX/bin/appforge        # 或 ~/.local/bin/appforge
```

不删除旧 1.0.0 的配置、项目、缓存。

### 从 1.0.0 覆盖安装

检测到旧数据时，安装脚本会提示。首次运行 `appforge` 会自动复制旧数据到新目录；也可手动：

```bash
appforge migrate --dry-run
appforge migrate
appforge migrate --status
```

详细步骤见 [UPGRADE_1.0.0.md](UPGRADE_1.0.0.md)。

## 4. 配置 API

```bash
appforge setup
```

- Base URL：默认 `https://api.deepseek.com`。
- 模型：默认 `deepseek-flash`。
- 思考模式：默认关闭。开启后更慢、更贵，复杂任务更稳。

Key 存在：

```text
/storage/emulated/0/1503Dev/appforge/config.json
```

文件权限 600（共享存储可能不支持 chmod，请依赖系统应用隔离）。也可以用环境变量：

```bash
export DEEPSEEK_API_KEY="sk-..."
export DEEPSEEK_MODEL="deepseek-flash"
```

写入 `~/.bashrc` 可持久化：

```bash
echo 'export DEEPSEEK_API_KEY="sk-..."' >> ~/.bashrc
source ~/.bashrc
```

> 不要把 Key 提交到 Git，也不要在应用想法里粘贴 Key。

## 5. material 资料

在共享存储创建：

```text
/storage/emulated/0/1503Dev/appforge/material/
```

放入：

- 文本：`.md`、`.txt`、`.json`、`.yaml`、代码文件等 UTF-8 文本；
- Word：`.docx` / `.docm`（提取正文、页眉页脚）；`.doc`（优先 `antiword`/`catdoc`，没有工具时用保守回退）；
- 图片：`.png`、`.jpg`、`.jpeg`、`.webp`、`.gif`。

旧版 `.doc` 建议安装解析工具：

```bash
pkg install antiword
# 或
pkg install catdoc
```

`new`、`improve`、`chat` 每次调用 Agent 时都会读取并发送。查看：

```bash
appforge material
appforge material --json
```

限制：

- 文本/文档提取后单文件 ≤ 256KB，总量 ≤ 1MB；
- 文档原文件 ≤ 50MB；DOCX 正文 XML ≤ 20MB；
- 图片 ≤ 8 张，单张 ≤ 3MB，总量 ≤ 8MB；
- 加密/损坏的 Word、PDF、ZIP 等会明确提示未发送及原因。

## 6. 生成与预览

```bash
appforge demo
appforge serve /storage/emulated/0/1503Dev/appforge/apps/demo-ledger --open
```

`--open` 会优先使用 `termux-open-url` 打开浏览器。若没有，使用 Python 的 `webbrowser`。

同 Wi-Fi 的电脑访问：

```bash
appforge serve /storage/emulated/0/1503Dev/appforge/apps/demo-ledger --host 0.0.0.0
```

Termux 会打印类似：

```text
http://192.168.1.23:8080/
```

电脑浏览器打开即可调试。注意这是局域网 HTTP，**不要**把它暴露到公网。

## 7. 构建 APK

### 自动安装工具链

```bash
appforge setup-apk
```

它会执行：

```bash
pkg install -y openjdk-17 aapt2 apksigner dx
pkg install -y zipalign   # 可选
```

并下载：

```text
https://dl.google.com/android/repository/platform-33_r02.zip
```

提取：

```text
android-13/android.jar → /storage/emulated/0/1503Dev/appforge/cache/android/android.jar
```

生成调试签名：

```text
/storage/emulated/0/1503Dev/appforge/debug.keystore
```

### 手动安装

```bash
pkg install -y openjdk-17 aapt2 apksigner dx zipalign
```

如果 `aapt2` 包在你的 CPU 架构上不可用（旧 32 位设备），可以尝试：

- `termux-aapt` 项目提供的 aarch64/arm 预编译二进制；
- 或改用 arm64 设备；
- 或只生成 Web 项目，在电脑上用 Android Studio/Cordova 打包。

### 构建

```bash
appforge apk /storage/emulated/0/1503Dev/appforge/apps/demo-ledger
```

输出：

```text
/storage/emulated/0/1503Dev/appforge/apps/demo-ledger/dist/demo-ledger-1.0.0-debug.apk
```

### 安装

```bash
appforge install /storage/emulated/0/1503Dev/appforge/apps/demo-ledger
```

或手动：

```bash
cp /storage/emulated/0/1503Dev/appforge/apps/demo-ledger/dist/*.apk ~/storage/shared/
termux-open ~/storage/shared/demo-ledger-1.0.0-debug.apk
```

首次安装需要允许 Termux “安装未知应用”：

```text
设置 → 应用 → 特殊权限 → 安装未知应用 → Termux → 允许
```

不同厂商（MIUI、ColorOS、EMUI）的菜单名称不同。

## 8. Android 8.1 兼容性说明

- APK `minSdkVersion 26`、`targetSdkVersion 33`。
- 启动图标使用 PNG mipmap，不依赖 adaptive icon。
- 主题使用 `Theme.Material.Light.NoActionBar`（API 21+）。
- 状态栏颜色跟随 `app.json` 的 `theme_color`。
- 文件选择使用 `WebChromeClient.onShowFileChooser`，兼容 API 21+。
- 外部链接交给系统浏览器；`file://` 留在应用内。
- 返回键：先回退 WebView 历史，再退出。

### WebView 版本

Android 8.1 出厂 WebView 可能较旧。建议：

```text
Play 商店 → Android System WebView → 更新
```

生成应用的提示词强制：

- 经典脚本，无 `type="module"`；
- 无 `import/export`；
- 无 `?.` / `??` / `replaceAll` / `structuredClone`；
- 无外链、无 CDN；
- 不使用需要较新 Chrome 的 API。

如果仍有白屏，用 `appforge improve` 要求“降低到 Android 8.1 旧 WebView 兼容”，或查看 `logcat`。

## 9. 常见错误

### `pkg: command not found`

你不在 Termux 中，或使用了残缺的终端模拟器。请在 Termux 内运行。

### `install.sh` 报 `invalid option name: pipefail`

这是脚本被 Windows 保存成 CRLF 换行导致的。新版 zip 已使用 LF，并带 CRLF 自愈保护。旧解压目录可以手动修复：

```bash
sed -i 's/\r$//' install.sh uninstall.sh bin/appforge
bash install.sh --yes
```

### 无法创建 `/storage/emulated/0/1503Dev/appforge`

```bash
termux-setup-storage
```

允许存储权限，重启 Termux 后重试。或：

```bash
export APPFORGE_STORAGE="$HOME/1503Dev/appforge"
appforge paths
```

### `aapt2: cannot execute binary file`

CPU 架构不匹配。确认：

```bash
uname -m
```

`aarch64` 需要 aarch64 的 aapt2；x86_64 需要 x86_64 版本。Termux 官方包通常会匹配，但旧设备/第三方源可能不匹配。

### `javac: invalid target release: 1.8`

JDK 版本过新且参数不兼容。本项目在 `javac` 中使用 `-source 1.8 -target 1.8`；如果未来 JDK 移除该选项，可改用：

```bash
javac --release 8 ...
```

但 `--release 8` 会使用 JDK 8 的 API 签名，和 `android.jar` 的类路径组合可能需要调整；请优先使用 Termux 的 `openjdk-17`。

### `apksigner` 报 `Failed to load signer`

确认 `/storage/emulated/0/1503Dev/appforge/debug.keystore` 存在且未损坏。删除后重新 `appforge apk` 会自动生成：

```bash
rm /storage/emulated/0/1503Dev/appforge/debug.keystore
appforge apk <项目>
```

### `INSTALL_FAILED_UPDATE_INCOMPATIBLE`

手机上已安装同包名但签名不同的旧版本。先卸载旧应用，或修改 `app.json` 的 `package`。

### 安装后打开白屏

- `index.html` 是否在项目根目录；
- `app.json` 的 `entry` 是否为 `index.html`；
- 浏览器预览是否正常；
- WebView 是否支持生成代码使用的语法；
- 用 `adb logcat` 查看 `chromium` 错误。

### 构建很慢 / 存储不足

- 首次下载 android.jar 约 60MB；
- `openjdk-17` 安装包数百 MB；
- 构建中间文件在 `.appforge/build`，可删除；
- `pkg clean` 可清理 Termux 包缓存（会重新下载）。

## 10. 目录与清理

```bash
# 1.1.2 数据
/storage/emulated/0/1503Dev/appforge/
  config.json
  apps/<项目>/
    .appforge/backups/
    .appforge/build/
    dist/
  logs/
    session-*.jsonl
    build-*.log
  material/
  cache/android/android.jar
  debug.keystore
  .migrated-1.0.0.json   # 迁移后才有

# 1.0.0 旧数据（迁移后仍保留）
~/.config/appforge/
~/.cache/appforge/
~/appforge/apps/
```

删除单个项目的构建中间文件：

```bash
rm -rf "/storage/emulated/0/1503Dev/appforge/apps/<项目>/.appforge/build"
```

保留 `dist/*.apk` 即可安装。

## 11. 卸载

```bash
bash uninstall.sh
```

默认保留数据。彻底删除：

```bash
bash uninstall.sh --purge --yes
```

这会删除 1.1.2 数据目录以及旧 1.0.0 的配置、缓存、项目，不可恢复。
