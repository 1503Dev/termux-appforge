# 上传到 GitHub

本文按“把 `termux-appforge/` 作为你自己的 GitHub 项目”来写。两种方式选一种即可：

- **网页上传**：不用命令行，适合第一次用 GitHub。
- **Git 命令行**：适合后续持续更新，推荐。

---

## 0. 上传前检查

在项目目录中确认：

```bash
cd termux-appforge
ls
```

你应该看到：

```text
appforge/  tests/  docs/  install.sh  README.md  LICENSE  pyproject.toml ...
```

不要上传：

- `/storage/emulated/0/1503Dev/appforge/config.json`（API Key；本来就不在项目里）
- `.appforge/`（会话日志、构建中间文件）
- `dist/`（APK / zip；用 GitHub Releases 发布）
- `.test-tmp/`
- `__pycache__/`、`*.pyc`

项目的 `.gitignore` 已经排除了这些。

---

## 方式 A：网页上传（最简单）

1. 打开 <https://github.com/new>。
2. 填写：
   - **Repository name**：`termux-appforge`（或你喜欢的名字）
   - **Description**：`Use a DeepSeek agent to build and package apps on Android/Termux.`
   - 选择 **Public** 或 **Private**
   - **不要**勾选 “Add a README file”“Add .gitignore”“Choose a license”，因为项目里已经有了。
3. 点击 **Create repository**。
4. 在空仓库页面点击 **uploading an existing file**。
5. 解压 `AppForge-1.1.2.zip`，打开解压后的 `termux-appforge/` 文件夹。
6. 把里面的**内容**（`appforge/`、`tests/`、`docs/`、`README.md`、`install.sh` 等）拖进上传框。
   - 不要只上传 zip；zip 放到 Releases。
   - 保持目录结构，GitHub 会保留子目录。
7. 填写提交信息，例如 `Initial commit: AppForge`。
8. 点击 **Commit changes**。

上传完成后，仓库首页应该能直接看到 `README.md` 的渲染内容。

---

## 方式 B：Git 命令行（推荐）

### 1. 安装 Git

**Termux：**

```bash
pkg install -y git
```

**Windows：**

安装 [Git for Windows](https://git-scm.com/download/win)，然后在 Git Bash 或 PowerShell 中操作。

### 2. 配置身份

把名字和邮箱换成你的 GitHub 信息：

```bash
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

邮箱建议使用 GitHub 账号里已验证的邮箱，这样提交会关联到你的头像和贡献图。

### 3. 在本地初始化并提交

```bash
cd termux-appforge
git init -b main
git add .
git status
git commit -m "Initial commit: AppForge Termux DeepSeek agent"
```

如果 `git init -b main` 报错（旧版 Git）：

```bash
git init
git branch -M main
```

提交前用 `git status` 确认没有出现：

```text
.test-tmp/
dist/
__pycache__/
config.json
```

如果出现了，说明 `.gitignore` 没生效，先不要提交，检查路径。

### 4. 在 GitHub 创建空仓库

打开 <https://github.com/new>：

- 名称：`termux-appforge`
- 可见性：Public / Private
- **不要**初始化 README、.gitignore、license

创建后页面会显示仓库地址，例如：

```text
https://github.com/<你的用户名>/termux-appforge.git
```

### 5. 关联远程仓库并推送

```bash
git remote add origin https://github.com/<你的用户名>/termux-appforge.git
git push -u origin main
```

如果提示 `remote origin already exists`：

```bash
git remote set-url origin https://github.com/<你的用户名>/termux-appforge.git
git push -u origin main
```

### 6. GitHub 认证

GitHub 不支持用账号密码直接 push。二选一：

#### 方案 1：Personal Access Token（HTTPS，最容易）

1. GitHub → 右上角头像 → **Settings**
2. 左侧最下 → **Developer settings**
3. **Personal access tokens** → **Tokens (classic)**
4. **Generate new token (classic)**
5. 勾选 `repo`（fine-grained token 则给 Contents 读写权限）
6. 生成后复制 token（只显示一次）

push 时：

```text
Username: 你的 GitHub 用户名
Password: 粘贴 token（不是账号密码）
```

想避免每次输入：

```bash
git config --global credential.helper store
```

注意：这会把 token 明文保存在 `~/.git-credentials`，手机上要权衡安全。也可以只在当前仓库使用：

```bash
git config credential.helper store
```

#### 方案 2：SSH Key（更安全，推荐长期使用）

```bash
pkg install -y openssh        # Termux 需要
ssh-keygen -t ed25519 -C "you@example.com"
cat ~/.ssh/id_ed25519.pub
```

把输出的公钥添加到：

GitHub → Settings → SSH and GPG keys → New SSH key

测试：

```bash
ssh -T git@github.com
```

看到 `Hi <username>! You've successfully authenticated` 即可。

然后使用 SSH 地址：

```bash
git remote set-url origin git@github.com:<你的用户名>/termux-appforge.git
git push -u origin main
```

### 7. 使用 GitHub CLI（可选）

如果 Termux 软件源里能安装 `gh`：

```bash
pkg install -y gh
gh auth login
gh repo create termux-appforge --public --source=. --remote=origin --push
```

`gh auth login` 按提示选 GitHub.com、HTTPS、浏览器/设备码登录即可。没有 `gh` 就用上面的 Git 方式。

---

## 发布 zip / APK：用 GitHub Releases

`dist/` 已被 `.gitignore` 忽略，所以不要把 APK 或 zip 直接提交进仓库。正确做法：

1. 先在本地准备发布文件：

```bash
# 源码 zip（项目根目录）
zip -r AppForge-1.1.2.zip termux-appforge \
  -x "termux-appforge/.test-tmp/*" \
  -x "termux-appforge/dist/*" \
  -x "termux-appforge/**/__pycache__/*"
```

或者直接使用你已有的 `AppForge-1.1.2.zip`。

2. 提交并打标签：

```bash
git add .
git commit -m "Release v1.1.2"
git tag v1.1.2
git push origin main
git push origin v1.1.2
```

3. 打开仓库页面 → **Releases** → **Draft a new release**：
   - Tag：`v1.1.2`
   - Title：`AppForge v1.1.2`
   - 描述：写功能、安装方式、已知限制
   - 上传 `AppForge-1.1.2.zip`
   - 如果构建了 APK，也可以作为附加资产上传
4. 点击 **Publish release**。

用户下载 zip 后：

```bash
unzip AppForge-1.1.2.zip
cd termux-appforge
bash install.sh --yes
```

---

## 后续更新流程

每次改完代码：

```bash
cd termux-appforge
git status
git diff
git add .
git commit -m "feat: ..."
git push
```

常用提交信息：

```text
feat: add ...
fix: ...
docs: ...
test: ...
chore: ...
```

---

## 建议补充的仓库信息

在 GitHub 仓库页面右上角 **About** 里填写：

- Description：`DeepSeek-powered autonomous app builder for Android/Termux.`
- Website：暂时不填
- Topics：`termux`、`android`、`deepseek`、`ai-agent`、`apk`、`webview`、`python`

README 里已经有安装、使用、架构、限制说明。也可以加 CI 徽章：

```markdown
![tests](https://github.com/<你的用户名>/termux-appforge/actions/workflows/tests.yml/badge.svg)
```

项目已经附带 `.github/workflows/tests.yml`，push 后会在 GitHub Actions 里跑单元测试。

---

## 常见问题

### `git push` 报 `Support for password authentication was removed`

你输入了账号密码。请改用 Personal Access Token 或 SSH。

### `failed to push some refs` / `non-fast-forward`

远程仓库不是空的（可能创建时勾选了 README）：

```bash
git pull --rebase origin main
git push -u origin main
```

或者删掉远程仓库重新创建一个空仓库。

### 上传后中文文件名/内容乱码

GitHub 使用 UTF-8。确认文件本身是 UTF-8；本项目源码和文档都是 UTF-8。Windows 的旧编辑器另存为 GBK 会导致乱码。

### `install.sh` 在 Termux 报 `$'\r': command not found`

文件被保存成了 CRLF。项目附带 `.gitattributes` 强制 `.sh` 使用 LF；如果仍然出现：

```bash
sed -i 's/\r$//' install.sh uninstall.sh bin/appforge
```

或重新从 GitHub 下载。

### 不想公开 API Key

API Key 本来就不在项目里。不要为了“方便”把 `/storage/emulated/0/1503Dev/appforge/config.json` 复制进仓库，也不要把 Key 写进 README、脚本或示例。

### 想改仓库名

GitHub 仓库 Settings → Rename；本地更新远程地址：

```bash
git remote set-url origin https://github.com/<用户名>/<新仓库名>.git
```
