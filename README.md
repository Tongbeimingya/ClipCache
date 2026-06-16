<div align="center">

# 🧊 黏黏 ClipCache

**一款可爱的 Windows 浮动剪贴板历史管理器**

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/PySide6-6.10+-41CD52?logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Version](https://img.shields.io/badge/Version-2.1.0-orange)](https://github.com/Tongbeimingya/ClipCache/releases)

[English](#english) · [中文](#中文)

</div>

---

## 中文

### ✨ 功能特性

- **剪贴板监控** — 实时捕获文本、图片、文件复制内容，支持截图、浏览器复制图片、微信图片等
- **历史搜索** — 基于 FTS5 全文索引的即时搜索，支持中英文混合查询
- **置顶功能** — 重要内容一键置顶，永不过期
- **拖拽粘贴** — 直接将历史记录拖拽到任意应用中粘贴
- **悬浮球模式** — 一键收起为可爱悬浮球，不占桌面空间
- **自动清理** — 可配置保留天数（1/3/5 天）和存储上限（默认 200MB）
- **开机自启** — 支持 Windows 开机自动启动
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
| 拖拽粘贴 | 按住卡片拖拽到目标应用 |
| 置顶/取消置顶 | 点击卡片上的 📌 按钮 |
| 删除记录 | 点击卡片上的 🗑 按钮 |
| 收起为悬浮球 | 点击标题栏 ▁ 按钮 |
| 设置 | 点击标题栏 ⚙ 按钮 |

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
- **Instant Search** — FTS5-powered full-text search with CJK support
- **Pin Important Items** — Keep important clips pinned forever
- **Drag to Paste** — Drag history cards directly into any application
- **Floating Ball Mode** — Collapse to a cute draggable ball that stays on top
- **Auto Cleanup** — Configurable retention (1/3/5 days) and storage cap (default 200MB)
- **Auto Start** — Windows startup support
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
