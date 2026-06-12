# SpotLyrics Android

原生 Android 8.0+ 平板/手机版本。Android 工程与 Windows/Python 桌面版并列存在，二者数据互不迁移。

## 功能

- 通过通知访问权限读取并控制本机 Spotify 媒体会话，无需登录即可显示悬浮歌词
- LRCLIB 同步歌词、离线缓存、手动 LRC 导入、逐句翻译
- 可拖动和锁定的跨应用悬浮歌词、常驻播放控制通知
- Spotify PKCE 登录、音乐库缓存、单曲和整组歌词下载
- OpenAI-compatible 智能体翻译、用户/智能体翻译来源切换、音乐库后台批量翻译
- 手机底部导航和平板导航栏/音乐库双栏布局

## 构建

在项目根目录 PowerShell 中执行：

```powershell
.\build-android.ps1
```

脚本会：

1. 安装缺失的 Android SDK 36 工具链。
2. 在 `%USERPROFILE%\.spotlyrics-android` 创建并复用持久发布签名。
3. 通过 ASCII 目录联接绕过 Windows Android/JUnit 对中文项目路径的编码问题。
4. 执行单元测试、Android Lint 和签名 Release APK 构建。

输出：

```text
dist\android\SpotLyrics-Android-1.0.0-release.apk
dist\android\SpotLyrics-Android-1.0.0-release.apk.sha256
```

必须安全备份 `%USERPROFILE%\.spotlyrics-android\spotlyrics-release.jks` 和 `keystore.properties`。丢失发布密钥后，后续 APK 无法覆盖升级已安装版本。

## 安装与首次使用

1. 在平板中允许从当前文件管理器或 ADB 安装未知应用。
2. 安装 APK，打开 SpotLyrics。
3. 依次授予悬浮窗权限、通知访问权限和通知权限。
4. 打开 Spotify 并播放歌曲。
5. 返回 SpotLyrics，点击“启动”。

设备重启后 SpotLyrics 不会自动启动，需重新打开应用并点击“启动”。

智能体翻译的 API Key 使用 Android Keystore 加密后仅保存在本机。音乐库批量翻译会通过前台任务继续运行，并在通知中显示进度。

连接已启用 USB 调试的安卓平板后，可直接安装并启动：

```powershell
.\install-android.ps1
```

## Spotify 音乐库

悬浮歌词不要求 Spotify 登录。音乐库功能需要在 Spotify Developer Dashboard 创建 Web API 应用，并添加精确回调地址：

```text
http://127.0.0.1:43821/callback
```

在 SpotLyrics 音乐库页面点击“配置音乐库”，按照弹窗教程保存公开 Client ID，再点击“登录 Spotify”。应用使用 PKCE，不需要 Client Secret；令牌由 Android Keystore 加密保存。

## 真机排障

- 如果无法读取 Spotify：重新打开系统“通知访问权限”，确认 SpotLyrics 已启用。
- 如果悬浮窗消失：确认系统没有撤销悬浮窗权限，并在系统电池设置中允许 SpotLyrics 后台运行。
- 锁定后无法触摸悬浮窗属于预期行为，可从常驻通知或应用控制中心解锁。
- 部分厂商系统会主动终止后台服务，需要将 SpotLyrics 加入后台运行或电池优化白名单。
