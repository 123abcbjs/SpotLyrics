# SpotLyrics

SpotLyrics 是 Windows 专用的 Spotify 桌面实时悬浮歌词工具。它通过 Windows 媒体会话读取当前播放歌曲，通过 LRCLIB 获取并缓存同步歌词。

## 功能

- 双行悬浮歌词；有用户翻译时显示原文、译文交替四行
- Spotify 播放控制、平滑时间轴与全局歌词微调
- 歌词颜色、字号、锁定鼠标穿透和系统托盘
- 手动导入 LRC、逐句录入翻译
- 使用自备 OpenAI 兼容模型 API，通过不同风格智能体翻译当前歌曲
- Spotify 音乐库：歌单、收藏专辑、喜欢的歌曲
- 单曲或整组提前下载 LRCLIB 歌词，自动跳过已有缓存
- 启动时先显示本地音乐库缓存，登录后后台刷新

## 运行

在 PowerShell 中执行：

```powershell
.\run.ps1
```

配置、歌词缓存和日志位于：

```text
%LOCALAPPDATA%\SpotLyrics
```

## Spotify 音乐库登录

悬浮歌词本身不需要 Spotify 开发者账号。只有“音乐库”页面需要 Spotify Web API：

1. 在 [Spotify Developer Dashboard](https://developer.spotify.com/dashboard) 创建应用。
2. 创建时选择使用 `Web API`；创建后打开该应用的 `Settings`。
3. 在 `Redirect URIs` 中添加并保存精确回调地址：`http://127.0.0.1:43821/callback`
4. 返回该应用页面，复制页面中显示的 `Client ID`。它是应用的公开标识，不是 Spotify 账号、密码或 Client Secret。
5. 在 SpotLyrics 的“音乐库”页面粘贴 Client ID。
6. 点击“登录 Spotify”，在浏览器中完成授权。

应用使用 PKCE，不需要 Client Secret。刷新令牌使用 Windows DPAPI 加密保存在本机。Spotify 开发模式目前要求应用创建者拥有 Premium，且允许用户数量受 Spotify 限制。

## 智能体翻译

在“设置”中点击“智能体翻译当前歌曲”，先配置你自己的 OpenAI 兼容接口：

- Base URL，例如 `https://api.deepseek.com/v1`
- API Key
- 模型名称

SpotLyrics 不提供模型 API 或共享额度。API Key 使用 Windows DPAPI 加密保存在本机，不会写入明文设置文件。选择内置或自定义智能体后，应用会整首翻译非中文歌词，并在保存前打开逐句预览修改界面。

## 构建 Windows EXE

```powershell
.\build.ps1
```

构建产物：`dist\SpotLyrics.exe`

## 构建 Android APK

项目同时包含原生 Kotlin/Jetpack Compose Android 8.0+ 版本，支持安卓平板自适应布局、跨应用悬浮歌词、Spotify 媒体控制、音乐库和离线歌词。

在 PowerShell 中执行：

```powershell
.\build-android.ps1
```

构建脚本会安装缺失的 Android SDK、在仓库外创建持久发布签名、运行 Android 单元测试和 Lint，并生成：

```text
dist\android\SpotLyrics-Android-1.0.0-release.apk
```

首次使用需在安卓设备上授予悬浮窗、通知访问和通知权限。Android 版不会在设备重启后自动启动。详细说明见 `android\README.md`。

连接已启用 USB 调试的安卓平板后，可执行 `.\install-android.ps1` 安装并启动。

## 限制

- 仅支持 Windows 和本机 Spotify 桌面客户端。
- 首次查询歌词及刷新音乐库需要联网；已缓存歌词和音乐库可离线使用。
- 歌词由 LRCLIB 提供，部分歌曲可能没有同步歌词或匹配不准确。
- 受 Spotify 当前接口限制，部分仅关注但不属于用户拥有或协作的歌单可能无法读取歌曲列表。

## 声明与许可证

SpotLyrics 是非官方第三方项目，与 Spotify、LRCLIB 及其关联公司不存在隶属、授权或背书关系。Spotify 名称和商标归其各自权利人所有。

应用仅帮助用户获取和显示歌词。歌词文本及相关版权归对应作者、出版商和其他权利人所有；使用者应自行确保其使用方式符合当地法律及相关服务条款。

项目源代码采用 [Apache License 2.0](LICENSE) 许可。
