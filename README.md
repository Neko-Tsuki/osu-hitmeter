# osu-hitmeter

像 osu!lazer 那样的实时打击延迟（hit error）悬浮窗，给 **osu!stable** 用。

数据来源是 [tosu](https://github.com/tosuapp/tosu)（读取 osu!stable 进程内存，通过本地 WebSocket 输出）。
本项目只是显示端，**Windows / macOS / Linux 通用**，单文件可执行程序，双击即用。

- 实时 hit error 条形图，按判定窗口着色，随时间淡出
- 最新一次偏差（`-7 ms`）与平均偏差（`AVG +3.2 ms`）
- `EARLY / LATE` 偏向提示与早/晚次数分布 —— 直接告诉你 offset 往哪调
- UR（Unstable Rate）
- 320 / 300 / 100 / 50 / Miss 计数
- 置顶、默认鼠标穿透（不抢游戏点击）、只在游玩时显示、位置可记忆

---

## 一、前置：tosu

本程序不自带内存读取，必须先运行 tosu，否则窗口只会显示「等待 osu! 数据…」。

1. 到 <https://github.com/tosuapp/tosu/releases> 下载对应系统的 `tosu`。
2. 以 **与 osu! 相同的权限** 运行（Windows 上 osu! 若以管理员运行，tosu 也要）。
3. 启动后它会监听 `http://127.0.0.1:24050`，浏览器打开能看到仪表盘即成功。

> Wine / Linux 上跑 stable 时，tosu 需要能找到游戏：
> ```bash
> TOSU_OSU_PATH=/path/to/osu tosu
> ```

## 二、直接用打包好的程序

从 [Releases](../../releases) 下载对应平台的文件，**无需安装 Python**：

| 平台 | 文件 | 说明 |
|---|---|---|
| Windows | `osu-hitmeter.exe` | 双击运行。若首次运行被 SmartScreen 拦截，点「更多信息 → 仍要运行」 |
| macOS | `osu-hitmeter.app` | 双击运行。未签名版本首次需右键 →「打开」 |
| Linux | `osu-hitmeter` | `chmod +x osu-hitmeter && ./osu-hitmeter` |

默认就是**鼠标穿透 + 只在游玩时显示**，直接开游戏即可。

## 三、操作

| 操作 | 说明 |
|---|---|
| **切换鼠标穿透** | 全局热键 **Ctrl+Alt+H**，或 `osu-hitmeter --toggle-click-through` |
| 拖动位置 | 用 `--interactive` 模式启动 |
| 右键菜单 | 鼠标穿透 / 缩放 / 不透明度 / 恢复位置 / 退出 |
| 关闭 | 右键菜单「退出」，或 `osu-hitmeter --stop` |

穿透状态会写进配置，下次启动沿用。

### 托盘图标

托盘图标的菜单和右键菜单**是同一份定义**（`overlay.spec_from_overlay()`），
不会出现两边不一致：

| 平台 | 实现 | 说明 |
|---|---|---|
| Windows | `Shell_NotifyIconW` + 原生 `TrackPopupMenu` | 无第三方依赖 |
| macOS | `NSStatusItem` | 左键图标 = 显示/隐藏悬浮窗 |
| Linux | Tk 9 的 `tk::trayicon`，否则 `pystray` | 二者都不可用时会提示，功能仍可从右键菜单/命令行操作 |

托盘支持「显示 / 隐藏悬浮窗」「鼠标穿透」「缩放」「不透明度」「恢复位置」「退出」。

### 热键不生效怎么办

**KDE / GNOME 的 Wayland 会话里，系统级热键注册通常收不到事件**
（XWayland 只把指向 X 窗口的按键送进来）。这种情况下把
`osu-hitmeter --toggle-click-through` 绑到桌面自带的快捷键上，
效果完全一样：

- KDE：系统设置 → 快捷键 → 添加命令
  `osu-hitmeter --toggle-click-through`，随便设个键（例如 Meta+H）
- GNOME：设置 → 键盘 → 自定义快捷键，命令同上

### 命令行参数

```
osu-hitmeter                 # 正常启动（穿透，随游戏自动显示）
osu-hitmeter --interactive   # 可拖动 + 右键菜单
osu-hitmeter --always        # 不在游玩时也显示
osu-hitmeter --demo          # 模拟数据预览界面（不用 tosu）
osu-hitmeter --scale 1.2     # 缩放
osu-hitmeter --opacity 0.75  # 不透明度
osu-hitmeter --reset-position
osu-hitmeter --force         # 已有实例时重启
osu-hitmeter --stop          # 关闭
osu-hitmeter --toggle-click-through   # 切换运行中实例的鼠标穿透
osu-hitmeter --host 192.168.1.10 --port 24050   # 远端 tosu
```

### 配置文件

| 平台 | 路径 |
|---|---|
| Windows | `%APPDATA%\osu-hitmeter\config.json` |
| macOS | `~/Library/Application Support/osu-hitmeter/config.json` |
| Linux | `${XDG_CONFIG_HOME:-~/.config}/osu-hitmeter/config.json` |

同一目录下还有 `hitmeter.log`（运行日志）与 `instance.pid`。

## 四、从源码运行

```bash
git clone <repo> && cd osu-hitmeter
pip install -r requirements.txt
python main.py            # 或: python -m osu_hitmeter
# macOS 额外需要鼠标穿透支持：
pip install pyobjc-framework-Cocoa
```

## 五、自己打包

每个平台必须**在本平台**打包（PyInstaller 不支持交叉编译）：

```bash
# Linux
bash packaging/build_linux.sh
# macOS
bash packaging/build_macos.sh
# Windows
powershell -ExecutionPolicy Bypass -File packaging/build_windows.ps1
```

产物在 `dist/`。推一个 `v*` 标签即可让
[GitHub Actions](.github/workflows/build.yml) 自动构建三端并发布 Release。

## 六、平台细节

| 平台 | 鼠标穿透实现 | 备注 |
|---|---|---|
| Windows | `WS_EX_TRANSPARENT` + `WS_EX_LAYERED`，并设为工具窗口（不进任务栏） | 需要 osu! 用窗口/无边框，独占全屏下悬浮窗不可见 |
| macOS | `NSWindow.setIgnoresMouseEvents_`，需 `pyobjc-framework-Cocoa` | 未安装时降级为普通窗口（无穿透） |
| Linux | X11 `XShapeCombineRectangles` 清空输入区域 | 纯 Wayland 会话需走 XWayland；X11 下已验证 |

> **关于 osu! 全屏**：stable 的独占全屏会盖住任何悬浮窗。请在 osu! 设置里使用
> 「Borderless（无边框）」显示模式。

## 七、读取的是哪些字段

来自 tosu 的 WebSocket：

- `ws://127.0.0.1:24050/ws` → `menu.state`、`gameplay.name`、`gameplay.mode`、
  `gameplay.hits.{300,100,50,0,geki,unstableRate}`
- `ws://127.0.0.1:24050/websocket/v2/precise` → `hitErrors`（更实时）

判定窗口取自 `beatmap.stats.hitWindow`（缺省按 OD8 估计）。

## 许可

MIT
