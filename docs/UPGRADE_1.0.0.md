# AppForge 1.0.0 → 1.1.2 覆盖安装与迁移

1.1.2 把默认数据目录从 Termux 私有目录迁到 Android 共享存储：

```text
1.0.0                                     1.1.2
~/.config/appforge/config.json     →      /storage/emulated/0/1503Dev/appforge/config.json
~/appforge/apps/                   →      /storage/emulated/0/1503Dev/appforge/apps/
~/.cache/appforge/                 →      /storage/emulated/0/1503Dev/appforge/cache/
~/.config/appforge/debug.keystore  →      /storage/emulated/0/1503Dev/appforge/debug.keystore
项目/.appforge/session.jsonl       →      /storage/emulated/0/1503Dev/appforge/logs/legacy-*.jsonl
```

**迁移只复制，不删除旧数据。** 1.0.0 的配置、项目和签名会原样保留，方便回滚。

---

## 1. 升级前备份（建议）

```bash
# 配置和调试签名
cp -a ~/.config/appforge ~/appforge-backup-config-$(date +%Y%m%d)

# 项目
cp -a ~/appforge/apps ~/appforge-backup-apps-$(date +%Y%m%d)

# 可选：缓存里的 android.jar（约 60MB）
cp -a ~/.cache/appforge ~/appforge-backup-cache-$(date +%Y%m%d)
```

如果空间紧张，至少备份 `~/.config/appforge/config.json` 和 `~/appforge/apps`。

检查旧版本：

```bash
appforge version
# AppForge 1.0.0
```

---

## 2. 覆盖安装 1.1.2

把 1.1.2 的 `AppForge-1.1.2.zip` 解压到 Termux 后：

```bash
cd ~/storage/shared/Download/termux-appforge
bash install.sh --yes
```

安装脚本只会替换：

```text
~/.local/share/appforge/       # 程序文件
$PREFIX/bin/appforge           # 启动器（或 ~/.local/bin/appforge）
```

不会删除：

```text
~/.config/appforge/
~/appforge/apps/
~/.cache/appforge/
```

安装完成后验证：

```bash
appforge version
# AppForge 1.1.2
# 开发组：1503Dev 开发组
```

---

## 3. 授予存储权限

1.1.2 默认写到 `/storage/emulated/0/1503Dev/appforge`，需要 Termux 有共享存储权限：

```bash
termux-setup-storage
```

在系统弹窗点“允许”。如果路径仍不可写，可以临时改：

```bash
export APPFORGE_STORAGE="$HOME/1503Dev/appforge"
```

或在 `~/.bashrc` 中持久化。

---

## 4. 迁移：先预演，再执行

### 自动迁移

首次运行任何实际命令时（`setup`、`demo`、`new`、`doctor`、`paths` 等），1.1.2 会自动检测旧数据并复制：

```bash
appforge paths
```

看到“存储迁移”段落即表示已处理。

### 手动预演

```bash
appforge migrate --dry-run
```

只显示将要复制什么，不创建目录、不写文件。

### 正式迁移

```bash
appforge migrate
```

会复制：

1. **配置**：旧 `config.json` → 新 `config.json`；
   - 旧的默认 `projects_dir` 会改成新 `apps/`；
   - 如果旧配置使用自定义项目目录，则保留自定义路径并提示。
2. **项目**：旧 `~/appforge/apps/*` → 新 `apps/*`；
   - 已存在同名项目会跳过，不覆盖；
   - 跳过 `build/`、`dist/`、`node_modules/` 等可重建内容。
3. **调试签名**：旧 `debug.keystore` → 新 `debug.keystore`；
4. **android.jar**：旧缓存 → 新 `cache/android/android.jar`（约 60MB）；
5. **旧会话日志**：每个旧项目的 `.appforge/session.jsonl` → 新 `logs/legacy-*.jsonl`。

完成后写入迁移标记：

```text
/storage/emulated/0/1503Dev/appforge/.migrated-1.0.0.json
```

查看：

```bash
appforge migrate --status
```

---

## 5. 迁移后验证

```bash
appforge paths
appforge doctor
appforge list
```

`doctor` 会显示：

- 存储根目录、配置、项目、日志、material、缓存路径；
- material 文件数量；
- 1.0.0 迁移状态；
- API Key / 模型 / APK 工具链。

打开一个旧项目：

```bash
appforge validate "/storage/emulated/0/1503Dev/appforge/apps/<旧项目名>"
appforge serve "/storage/emulated/0/1503Dev/appforge/apps/<旧项目名>" --open
```

继续改：

```bash
appforge improve "/storage/emulated/0/1503Dev/appforge/apps/<旧项目名>" "增加深色模式"
```

---

## 6. 回滚到 1.0.0

因为迁移只复制，旧数据还在，回滚很简单：

1. 卸载/覆盖 1.1.2 的程序文件：

```bash
bash uninstall.sh          # 默认保留所有数据
```

2. 重新安装 1.0.0 的 zip：

```bash
cd ~/storage/shared/Download/termux-appforge-1.0.0
bash install.sh --yes
```

3. 1.0.0 会继续读取旧路径：

```text
~/.config/appforge/config.json
~/appforge/apps/
```

1.1.2 新建的 `/storage/emulated/0/1503Dev/appforge` 不会被 1.0.0 使用，可以保留或手动删除。

> 注意：如果你在 1.1.2 里继续修改了新项目，回滚后这些新项目不会出现在 1.0.0 的默认项目列表中；可以用 `--dir` 指定路径，或手动复制到 `~/appforge/apps`。

---

## 7. 常见问题

### `termux-setup-storage` 后仍无法创建目录

确认系统设置里 Termux 有“文件和媒体”权限。部分 Android 版本需要重启 Termux。也可以：

```bash
export APPFORGE_STORAGE="$HOME/1503Dev/appforge"
```

### 迁移时提示“检测到迁移标记，跳过”

表示之前已经执行过迁移。旧项目如果有新增，不会自动再次复制。需要重新迁移：

```bash
rm /storage/emulated/0/1503Dev/appforge/.migrated-1.0.0.json
appforge migrate
```

删除标记前请确认新目录里的数据没有丢失。

### 配置迁移了，但提示“保留旧配置中的自定义项目目录”

说明 1.0.0 的 `projects_dir` 不是默认路径。1.1.2 尊重你的自定义路径，没有强行改。如果希望使用新默认：

```bash
appforge config --projects-dir /storage/emulated/0/1503Dev/appforge/apps
```

然后手动复制项目。

### 旧项目同名已存在，迁移跳过

不会覆盖新目录中的同名项目。先备份/改名新项目，再删除迁移标记重新运行。

### 不想自动迁移

```bash
export APPFORGE_NO_MIGRATE=1
```

这会只创建新目录，不复制旧数据；之后仍可手动 `appforge migrate`。

### 卸载 1.1.2 时如何彻底删除数据

```bash
bash uninstall.sh --purge --yes
```

会删除：

```text
/storage/emulated/0/1503Dev/appforge
~/.config/appforge
~/.cache/appforge
~/appforge/apps
```

不可恢复，请先备份。

---

## 8. 迁移映射速查

| 1.0.0 | 1.1.2 |
| --- | --- |
| `~/.config/appforge/config.json` | `/storage/emulated/0/1503Dev/appforge/config.json` |
| `~/appforge/apps/` | `/storage/emulated/0/1503Dev/appforge/apps/` |
| `~/.cache/appforge/android/android.jar` | `/storage/emulated/0/1503Dev/appforge/cache/android/android.jar` |
| `~/.config/appforge/debug.keystore` | `/storage/emulated/0/1503Dev/appforge/debug.keystore` |
| `<项目>/.appforge/session.jsonl` | `/storage/emulated/0/1503Dev/appforge/logs/legacy-*.jsonl` |
| `<项目>/.appforge/backups/` | 随项目复制，仍在 `<项目>/.appforge/backups/` |
| `<项目>/.appforge/build/` | 跳过（可重新构建） |
| `<项目>/dist/` | 跳过（可重新构建） |
