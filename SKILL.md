---
name: pc-exe-to-apk
description: '将本地 Windows PC 游戏或 EXE（尤其是 Electron/CEF 网页壳）转换为可安装的 Android APK。当用户要求把电脑上的 exe 做成 apk、手机运行 PC 游戏、WebView 打包、解密 Electron payload、修复 Android 横屏左右布局时使用。'
agent_created: true
---

# PC EXE 转 Android APK

## Overview

把本地 Windows 程序改造成 Android APK 前，先判断它是否真的是“网页套壳”。Electron/CEF 应用通常把游戏本体放在 `resources/app` 或 `resources/app/payload` 里，本质是 HTML/JS/CSS。把资源还原为静态网页后，用 Android WebView 壳加载，即可得到一个不依赖 Windows EXE 的 APK。

该方法只适用于用户合法拥有、且资源可还原为网页的程序。不要用它绕过授权、DRM 或绕过商业软件的保护机制。原生 Unity/Unreal/DirectX 游戏不能用 WebView 打包，应改用 Wine 模拟器方案（如盖世游戏），并在判断阶段明确告知用户。

## Workflow Decision Tree

```text
用户提供 PC 游戏目录 / EXE
  │
  ├─ 运行 scripts/detect_electron.py 检查目录
  │
  ├─ 发现 resources/app/package.json 或 app.asar
  │    └─ Electron/CEF 网页壳 → 继续
  │
  ├─ 发现 payload 中 CHESS001 等加密文件
  │    └─ 用 scripts/decrypt_chess001.js 解密 → 静态网页
  │
  ├─ 未发现网页结构，只有原生 dll/so/游戏引擎资源
  │    └─ 停止 WebView 方案，改走 Wine/模拟器方案
  │
  ├─ 静态网页验证：无 app:// 硬编码、无 electron IPC 依赖
  │
  ├─ 用 scripts/create_android_project.py 生成 Android 项目
  │
  ├─ 配置 JDK 21 + Gradle 8.9 + Android SDK 34
  │
  ├─ assembleRelease 构建并验证 APK
  │
  └─ 如需横屏左右布局，应用 assets/android-landscape.css
```

## Step 1: 判断 EXE 是否可 WebView 化

运行检测脚本，输出 JSON 报告：

```bash
python scripts/detect_electron.py "<PC游戏目录>"
```

重点看：

- `resources/app/package.json` 是否存在，且包含 `main` 字段或 `electron` 依赖。
- `resources/app.asar` 是否存在。
- `payload` 目录是否有 `CHESS001` 文件头。
- 是否有 `icon.ico` 可作为 Android 启动图标。

若报告显示是原生游戏，直接说明 WebView 方案不适用，不要继续强行拆分资源。

## Step 2: 还原静态网页资源

若资源未加密，直接把网页目录复制到 Android 项目的 `assets/game`。

若资源是 `CHESS001` 加密格式，使用解密脚本：

```bash
node scripts/decrypt_chess001.js "<payload目录>" "<输出目录>" \
  --enc-hex <material.js中的enc数组> \
  --xor-hex <material.js中的xor数组> \
  --label "Chess desktop asset store v1\u0000"
```

若已知 AES key，也可直接传 `--key-hex <64位十六进制>`。

详细算法与定位 seed 的方法见 `references/workflow.md`。

## Step 3: 验证静态网页可用性

在还原后的网页目录里搜索：

```bash
grep -R "app://\|require(['\"]electron" -n .
```

若有结果，说明网页仍依赖 Electron 主进程 IPC，需要先改 JS 或补 polyfill，不能直接打包。

确认存在 `index.html`，且资源数量与 manifest 条目数一致。

## Step 4: 生成 Android WebView 项目

使用脚手架脚本：

```bash
python scripts/create_android_project.py \
  --web-dir "<还原后的网页目录>" \
  --out-dir "<Android项目目录>" \
  --package com.example.webgame \
  --app-name "游戏名称" \
  --icon "<icon.ico或png路径>" \
  --landscape
```

脚本会生成：

- Gradle 项目骨架与签名配置
- `MainActivity.java`（WebView 加载 `file:///android_asset/game/index.html`）
- `AndroidManifest.xml`（横屏、全屏、launcher）
- 图标 mipmap 目录
- 复制到 `assets/game` 的网页资源
- 横屏时需要的 viewport 与布局覆盖样式

生成后检查 `local.properties` 的 `sdk.dir` 是否指向本机 Android SDK。Windows 路径里的冒号要转义为 `D\:\\path\\to\\sdk`。

## Step 5: 准备构建环境

优先使用国内镜像，避免官方源过慢：

```bash
# JDK 21
https://mirrors.huaweicloud.com/openjdk/21.0.2/openjdk-21.0.2_windows-x64_bin.zip

# Gradle 8.9
https://mirrors.huaweicloud.com/gradle/gradle-8.9-bin.zip
```

Android SDK 用 cmdline-tools 安装：

```bash
sdkmanager "platforms;android-34" "build-tools;34.0.0" "platform-tools"
```

若项目使用 release 签名，确认 `app/debug.keystore` 存在。缺少时执行：

```bash
keytool -genkeypair -v -keystore app/debug.keystore \
  -alias androiddebugkey -storepass android -keypass android \
  -keyalg RSA -keysize 2048 -validity 10000 \
  -dname "CN=Android Debug,O=Android,C=US"
```

## Step 6: 构建与验证

在 Android 项目根目录构建。注意：配置文件必须与构建命令在同一目录，否则会报 `Directory does not contain a Gradle build`。

```bash
export JAVA_HOME="<JDK目录>"
export ANDROID_HOME="<Android SDK目录>"
gradle assembleRelease --no-daemon
```

验证：

```bash
aapt dump badging app/build/outputs/apk/release/app-release.apk
apksigner verify --verbose app/build/outputs/apk/release/app-release.apk
```

再用 Python 检查 APK 内是否包含 `assets/game/index.html` 和全部资源。

若设备已连接，可用 `adb install -r` 安装；没有设备时只做静态验证，并如实告知用户未实机测试。

## Step 7: 横屏左右布局修复

很多网页游戏用 `innerWidth <= 960` 判断移动端，手机横屏时会错误进入上下堆叠布局。修复方式是让 WebView 以设计视口渲染：

```html
<meta name="viewport" content="width=1440, user-scalable=no">
```

再按需引入 `assets/android-landscape.css`，把 `.app` 改成两列布局：左人物面板、右棋盘。

验证时用无头浏览器在 1440×900 下打开页面，确认 `body[data-layout-desktop="1"]` 且截图布局正确。

## Resources

### scripts/

- `detect_electron.py`：扫描 PC 游戏目录，判断是否为 Electron/CEF 网页壳。
- `decrypt_chess001.js`：解密 `CHESS001` 格式资源，支持直接 key、seed 或 enc/xor 派生。
- `extract_icon.py`：从 `.ico` 提取最大 PNG 并写入 Android mipmap 目录。
- `create_android_project.py`：生成完整 WebView Android 项目脚手架。

### references/

- `workflow.md`：详细流程、加密算法、构建环境、验证命令与故障排查。

### assets/

- `android-landscape.css`：横屏左右布局覆盖样式模板。
