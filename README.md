<div align="center">

# 🧊 黏黏 ClipCache

**一款可爱的 Windows 浮动剪贴板历史管理器**

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/PySide6-6.10+-41CD52?logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Version](https://img.shields.io/badge/Version-3.0.0-orange)](https://github.com/Tongbeimingya/ClipCache/releases)

[English](#english) · [中文](#中文)

</div>

---

## 中文

### ✨ 功能特性

- **剪贴板监控** — 实时捕获文本、图片、文件复制内容，支持截图、浏览器复制图片、微信图片等
- **无限本地历史** — 文本、图片、文件历史默认永久保存在本机，突破系统 Win+V 条数限制
- **历史搜索** — 基于 FTS5 全文索引的即时搜索，支持中英文混合查询
- **收藏/锁定** — 重要文本一键收藏，自动清理不会覆盖或删除收藏内容
- **截图层持续唤出** — 使用微信、飞书、系统截图等第三方截图编辑时，可按快捷键把黏黏面板强制浮到最上层，并持续保留到手动关闭
- **常用语库** — 支持搜索、新增、编辑、删除和一行一句批量导入，常用语格式会按多行文本保留
- **拖拽粘贴** — 可将历史文本或常用语拖到接受文本拖放的窗口
- **悬浮球模式** — 一键收起为可爱悬浮球，不占桌面空间
- **自动清理** — 可配置永久保存或保留 1/3/5 天，数据仅保存在本地
- **开机自启** — 支持 Windows 开机自动启动
- **全局快捷键** — 默认 `Alt+\`` 唤出剪贴板面板、`Ctrl+\`` 唤出常用语库，可在设置中修改
- **多款主题** — 4 款配色方案 + 4 款可爱皮肤
  - 🩷 猫猫粉蓝 · 🦊 狐狸橙棕 · 🩵 阿拉斯加冰蓝 · 🐶 狗狗暖棕

### 📦 下载安装

前往 [Releases](https://github.com/Tongbeimingya/ClipCache/releases) 下载最新版本。

**免安装版（推荐）：**
1. 下载 `ClipCache.zip`
2. 解压到任意目录
3. 双击 `ClipCache.exe` 运行

> 首次运行会在同目录下创建 `clipcache_data/` 文件夹，存放数据库和设置。

### 🚀 使用方法

| 操作 | 方式 |
|------|------|
| 打开/关闭窗口 | 左键点击系统托盘图标 |
| 搜索历史 | 在搜索框输入关键词 |
| 复制内容 | 单击历史卡片 |
| 截图时唤出面板 | 在微信/飞书等截图编辑中按 `Alt+\`` |
| 截图时唤出常用语库 | 在截图编辑中按 `Ctrl+\`` |
| 连续复制到截图窗口 | 热键唤出后连续单击文本历史或常用语，再在截图文字工具中粘贴 |
| 拖拽文本 | 按住历史卡片或常用语，拖到接受文本拖放的窗口 |
| 收藏/取消收藏 | 点击卡片上的 📌 按钮 |
| 删除记录 | 点击卡片上的 🗑 按钮 |
| 打开常用语库 | 点击标题栏 💬 |
| 收起为悬浮球 | 点击标题栏 ▁ 按钮 |
| 设置 | 点击标题栏 ⚙ 按钮 |

### 🖼 第三方截图工作流

1. 先用微信、飞书、QQ 或系统截图进入截图编辑状态。
2. 按 `Alt+\``，黏黏会像 `Win+V` 一样把历史面板浮到截图层上方；也可以按 `Ctrl+\`` 只唤出常用语库。
3. 面板会持续停留，并用不抢焦点的方式保持在截图层上方；你可以继续操作截图工具。
4. 连续单击历史文本或常用语，会反复复制内容，面板不会关闭或退场。
5. 如果目标窗口接受文本拖放，也可以按住历史文本卡片或常用语拖过去。
6. 如果截图工具不接受文本拖放，使用截图工具的文字功能后手动粘贴。
7. 点击面板关闭按钮或再次从托盘隐藏面板，会结束本次截图粘贴会话。
8. 常用语库是通用文本库，不限定使用场景，可批量导入回复模板、批注话术、客服话术等。

### 🔧 从源码构建

**环境要求：**
- Python 3.10+
- Windows 10/11

**步骤：**

```bash
# 1. 克隆仓库
git clone https://github.com/Tongbeimingya/ClipCache.git
cd ClipCache

# 2. 安装依赖
pip install -r requirements.txt

# 3. 直接运行（开发模式）
python -m clipcache.main

# 4. 构建 exe
python build.py
```

构建完成后，`dist/` 目录下会生成 `ClipCache.exe`。

### 📦 部署说明

- 开发运行：安装依赖后执行 `python -m clipcache.main`。
- 便携打包：执行 `python build.py`，将 `dist/ClipCache.exe` 发给 Windows 10/11 用户即可运行。
- 本地数据：首次运行会创建 `clipcache_data/`，其中包含数据库、设置和常用语库 JSON。
- 隐私说明：项目不包含云同步、联网上传、广告 SDK；剪贴板历史和常用语库都仅保存在本机。
- 快捷键冲突：如默认快捷键被其他软件占用，可在设置中分别修改“唤出面板”和“唤出常用语”，例如 `Alt+Q`、`Ctrl+F8`。

### 📁 项目结构

```
ClipCache/
├── clipcache/                  # 主程序包
│   ├── main.py                 # 程序入口 & 初始化
│   ├── main_window.py          # 主浮动窗口
│   ├── clipboard_monitor.py    # 剪贴板监控引擎
│   ├── history_store.py        # SQLite + 文件系统持久化
│   ├── history_card.py         # 历史记录卡片组件
│   ├── search_bar.py           # 防抖搜索框
│   ├── settings_manager.py     # JSON 设置管理
│   ├── system_tray.py          # 系统托盘
│   ├── auto_cleanup.py         # 自动清理
│   ├── phrase_library.py       # 常用语库
│   ├── hotkey_manager.py       # Windows 全局快捷键
│   ├── palettes.py             # 主题配色
│   ├── utils.py                # 工具函数
│   └── resources/              # 图标和样式
├── updater/                    # 自动更新模块
├── build.py                    # 构建脚本
├── build_update.py             # 更新包构建脚本
├── requirements.txt            # 依赖列表
└── test_bugfix.py              # 测试套件
```

### 🛠 技术栈

| 组件 | 技术 |
|------|------|
| 语言 | Python 3.10+ |
| GUI | PySide6 (Qt 6) |
| 数据库 | SQLite3 + FTS5 全文索引 |
| 打包 | PyInstaller |
| 平台 | Windows 10/11 |

### 🤝 贡献

欢迎提交 Issue 和 Pull Request！

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/amazing-feature`)
3. 提交更改 (`git commit -m 'Add amazing feature'`)
4. 推送到分支 (`git push origin feature/amazing-feature`)
5. 创建 Pull Request

### 📄 许可证

本项目采用 [MIT License](LICENSE) 开源协议。

---

## English

### ✨ Features

- **Clipboard Monitoring** — Real-time capture of text, images, and file copies from any app
- **Unlimited Local History** — Save clipboard history locally without Win+V's small history limit
- **Instant Search** — FTS5-powered full-text search with CJK support
- **Pin Important Items** — Keep important clips locked forever
- **Summon Over Screenshots** — Bring the floating panel above WeChat, Feishu, or system screenshot editors with a global hotkey
- **Phrase Library** — Import reusable snippets in bulk and paste them from the floating panel
- **Drag to Paste** — Drag history cards directly into any application
- **Floating Ball Mode** — Collapse to a cute draggable ball that stays on top
- **Auto Cleanup** — Configurable forever/1/3/5-day retention
- **Auto Start** — Windows startup support
- **Global Hotkeys** — Default `Alt+\`` summons the panel and `Ctrl+\`` summons the phrase library
- **4 Themes** — 🩷 Cat Pink · 🦊 Fox Orange · 🩵 Alaskan Blue · 🐶 Dog Brown

### 📦 Download

Download the latest release from [Releases](https://github.com/Tongbeimingya/ClipCache/releases).

Just extract and run `ClipCache.exe` — no installation needed.

### 🔧 Build from Source

```bash
git clone https://github.com/Tongbeimingya/ClipCache.git
cd ClipCache
pip install -r requirements.txt
python build.py
```

### 📄 License

[MIT License](LICENSE)

---

<div align="center">

Made with ❤️ by [彤子酱](https://github.com/Tongbeimingya)

</div>
