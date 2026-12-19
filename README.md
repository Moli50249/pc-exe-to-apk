# pc-exe-to-apk

把 Windows PC 游戏或 EXE 改造成可安装的 Android APK 的 WorkBuddy Skill。

这个仓库沉淀了一套从“识别程序类型 → 还原网页资源 → 生成 WebView 壳 → 构建并验证 APK”的完整流程。它最初来自把一款 Electron 游戏（紫瑄的败北象棋）移植到 Android 的实战过程，现在整理成可复用的技能包。

## 它能做什么

- 判断一个 PC 游戏目录是否是 Electron / CEF 网页壳。
- 定位并解密 `CHESS001` 这类加密资源容器，还原静态网页。
- 从 `.ico` 提取启动图标并写入 Android mipmap 目录。
- 一键生成 Android WebView 项目脚手架，加载解密后的网页。
- 修复手机横屏时误进入上下堆叠布局的问题，改成左人物 / 右棋盘的横屏布局。
- 构建 release APK，并做包名、签名、资源完整性验证。

## 适用场景

适合：

- 本地 Windows 程序本质是 Electron / CEF / 网页套壳。
- 游戏资源是 HTML / JS / CSS / 图片，或可解密成这些文件。
- 目标是让它在 Android 上以 WebView 方式运行，而不是模拟 Windows 环境。

不适合：

- 原生 Unity / Unreal / DirectX 游戏。这类程序不能用 WebView 打包，应使用 Wine 兼容层或盖世游戏等模拟器方案。
- 需要绕过授权、DRM 或商业保护的场景。

请只在自己合法拥有、且有权使用的程序上使用本技能。

## 仓库结构

```text
.
├── SKILL.md                         # 技能主文档：触发条件、工作流程、资源说明
├── README.md                        # 本说明
├── references/
│   └── workflow.md                  # 详细流程、算法、构建环境、验证与故障排查
├── scripts/
│   ├── detect_electron.py           # 扫描目录，判断是否为 Electron/CEF 网页壳
│   ├── decrypt_chess001.js          # 解密 CHESS001 容器格式
│   ├── extract_icon.py              # 从 ICO 提取 PNG 并写入 Android mipmap
│   └── create_android_project.py    # 生成 Android WebView 项目脚手架
└── assets/
    └── android-landscape.css        # 横屏左右布局覆盖样式模板
```

## 安装到 WorkBuddy

把本仓库克隆或复制到用户级 skills 目录：

```bash
git clone https://github.com/Moli50249/pc-exe-to-apk.git \
  ~/.workbuddy/skills/pc-exe-to-apk
```

Windows 示例：

```text
C:\Users\<用户名>\.workbuddy\skills\pc-exe-to-apk
```

安装后，在 WorkBuddy 中说：

- “把电脑上的某某 EXE 做成 APK”
- “这个 PC 游戏能不能转成安卓”
- “解密 Electron payload 并打包 WebView”
- “把 Android 版改成横屏左右布局”

即可触发该技能。

## 典型工作流

### 1. 判断程序类型

```bash
python scripts/detect_electron.py "<PC游戏目录>"
```

脚本会报告：

- `package.json` / `app.asar`
- `payload` 目录
- `CHESS001` 文件
- 图标文件
- 原生引擎标记（Unity / Unreal / Godot 等）

若发现原生引擎且无网页结构，停止 WebView 方案。

### 2. 还原静态网页

若资源未加密，直接复制网页目录。

若资源使用 `CHESS001` 容器：

```bash
node scripts/decrypt_chess001.js "<payload目录>" "<输出目录>" \
  --enc-hex <enc数组> \
  --xor-hex <xor数组> \
  --label "Chess desktop asset store v1\\u0000"
```

也支持直接传 `--key-hex` 或 `--seed-hex`。

### 3. 验证网页独立性

```bash
grep -R "app://\|require(['\"]electron" -n .
```

如果没有 Electron IPC 依赖，就可以继续打包。

### 4. 生成 Android 项目

```bash
python scripts/create_android_project.py \
  --web-dir "<还原后的网页目录>" \
  --out-dir "<Android项目目录>" \
  --package com.example.webgame \
  --app-name "游戏名称" \
  --icon "<icon.ico路径>" \
  --landscape
```

### 5. 构建 APK

```bash
export JAVA_HOME="<JDK目录>"
export ANDROID_HOME="<Android SDK目录>"
gradle assembleRelease --no-daemon
```

构建前确认：

- 项目根目录有 `settings.gradle`
- `local.properties` 的 `sdk.dir` 指向本机 Android SDK
- `app/debug.keystore` 已生成

### 6. 验证

```bash
aapt dump badging app/build/outputs/apk/release/app-release.apk
apksigner verify --verbose app/build/outputs/apk/release/app-release.apk
```

并检查 APK 内是否包含：

```text
assets/game/index.html
```

## 横屏布局说明

很多网页游戏用 `innerWidth <= 960` 判断移动端，手机横屏时会错误进入上下堆叠布局。

本技能通过固定视口解决：

```html
<meta name="viewport" content="width=1440, user-scalable=no">
```

再配合 `assets/android-landscape.css`，把布局改成：

- 左侧：人物立绘面板
- 右侧：棋盘与计时器

## 构建环境建议

- JDK 21
- Gradle 8.9
- Android SDK 34
- Build-tools 34.0.0

国内镜像：

```text
https://mirrors.huaweicloud.com/openjdk/21.0.2/openjdk-21.0.2_windows-x64_bin.zip
https://mirrors.huaweicloud.com/gradle/gradle-8.9-bin.zip
```

## 注意事项

- 生成的 APK 使用自签名证书，安装时可能需要允许“未知来源”。
- 网页存档通常依赖 `localStorage`，不要在 WebView 中禁用 DOM storage。
- 若页面仍有 `app://` 或 Electron IPC 依赖，需要先改 JS，不能直接打包。
- 没有连接 Android 设备时，只能做静态验证，不能声称已实机测试。
- Windows 下 `local.properties` 的盘符冒号要转义，例如 `sdk.dir=D\:\\Android\\Sdk`。

## 详细文档

完整算法、命令、故障排查与实战经验见：

[`references/workflow.md`](references/workflow.md)
