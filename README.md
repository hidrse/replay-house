# 牌谱屋 · Replay House

牌谱屋基于 HS Replay Watcher，为炉石传说酒馆战棋提供游戏内回放、自动同步和网页分享。每局牌谱都有独立的 UUID。打开对应网页即可按回合、事件或时间轴回放。

[打开牌谱屋](https://replay-house-hidrse.pages.dev/) · [下载 Windows 安装包](https://replay-house-hidrse.pages.dev/download/plugin.exe) · [GitHub 版本发布](../../releases)

## 安装和使用

1. 关闭炉石传说，下载并运行 `ReplayHouse-Setup-<版本>.exe`。如安装器没有自动识别游戏目录，选择包含 `Hearthstone.exe` 的文件夹。
2. 安装器默认勾选 **Upload complete replay data**（上传完整数据）。启用后，插件会从电脑上已有和后续的本地录制中提取已确认的决策，用于训练。可在安装时取消勾选。
3. 从战网启动炉石，完成一场酒馆战棋对局。插件会定期扫描录制目录，同步已经结算的对局。上传日志中的 `Replay uploaded` 会给出该局的网页链接。
4. 在游戏内打开酒馆战棋的 **Replays** 页面查看本地牌谱，或打开牌谱屋网页查看和分享已经上传的对局。

如果网页没有出现对局，检查炉石目录下的 `BepInEx/LogOutput.log`。搜索 `HS Replay Watcher loaded` 和 `Replay House`，确认插件已加载并查看最近同步结果。安装器和插件面向 Windows 版炉石传说。游戏更新后如插件无法加载，请查看 [GitHub 版本发布](../../releases)。

## 下载牌谱

| 下载入口 | 内容 |
| --- | --- |
| 首页「下载基本数据」 | 网站公开的牌谱时间轴 |
| 单局「下载本局」 | 该局的公开时间轴 |
| 首页「下载完整数据」 | 合并导出已获授权公开完整数据的对局 |
| 单局「下载完整数据」 | 该局时间轴和已确认的决策，仅在该局获授权公开后显示 |

基本数据包含回合、牌面状态和可识别的对手阵容。完整数据额外包含决策前可重建的状态、服务端选项和实际选择。决策记录用于训练前的数据准备，原始录制文件留在本机。

## 上传设置

安装后可编辑炉石目录下的 `BepInEx/config/com.testhsserver.puzzlebridge.cfg`，保存后重启游戏。

| `[Cloud]` 设置 | 用途 |
| --- | --- |
| `Enabled` | 设为 `false` 可关闭所有云上传 |
| `TrainingEnabled` | 设为 `false` 可关闭完整数据上传 |
| `Origin` | 上传站点的 HTTPS 根地址 |
| `Proxy` | 本机已配置的 HTTPS 请求代理，可留空 |

基础时间轴会公开显示。训练记录存放在私有存储中，只有授权公开的记录才会进入网站的完整数据下载。

## 源码和构建

| 路径 | 内容 |
| --- | --- |
| `plugin/` | BepInEx 插件和 Windows 同步入口 |
| `hsserver/` | 本地回放、牌谱转换和训练数据提取 |
| `installer/` | Windows 安装器和构建脚本 |

在 Windows 上准备 .NET SDK、Inno Setup 6 编译器和已安装的炉石传说，然后在仓库根目录运行构建命令。

```powershell
.\installer\build-replay-house.ps1 -HsDir "D:\Games\Hearthstone" -Compiler "C:\Tools\Inno Setup 6\ISCC.exe"
```

构建脚本校验上游安装器的 SHA-256，然后把新安装包写入 `installer/out/`。可用 `python -m tools.check_cloud_sync` 运行云同步检查。

## 上游与许可证

本项目基于 [RTantrumR/HS_ReplayWatcher](https://github.com/RTantrumR/HS_ReplayWatcher)，增加云同步、网页牌谱屋、训练数据导出和配套安装器。上游的游戏内回放说明见 [原项目 README](README.upstream.md)。

项目采用 [Apache License 2.0](LICENSE)。上游署名、第三方组件和游戏素材说明见 [NOTICE](NOTICE)。
