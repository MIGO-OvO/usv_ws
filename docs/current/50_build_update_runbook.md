# 构建、更新、运行 Runbook

Updated: 2026-12-07

## 根仓库

### safety1 成套发布要求

更新前停止任务和执行器，保存上一套产物及参数。航点采样须同步部署支持 31021 的 ArduRover、ROS bridge、trigger、pump 和 Web，并重建使用 LOITER 的地面站。检测装置沿用 `WATCHDOG1`。上水前以 `FRAME_CLASS=2`、有效定位和适合本船的 `LOIT_RADIUS` 进行台架及低速验证。

在总仓库运行 `python docs/tools/check_workspace_compatibility.py` 做源码检查；`--snapshot` 将候选五端提交号、工作树状态及关键文件哈希打印为 JSON。保存候选后用 `--manifest <候选文件>` 检查匹配。`--require-release` 额外拒绝脏子仓库、未记录现场验收、缺少证据引用/产物哈希的清单。脚本不部署、不修改仓库，不是自动认证器。

当前候选清单使用 schema 3。文本源码按 LF 计算哈希，未跟踪且未忽略的文件按规范路径、类型及原始内容或链接目标计算摘要。归档的旧清单对应历史版本。验证当前候选时重新生成快照，并单独记录现场验收。

船载热点/LAN 的 Web 控制默认无需登录，前端可直接执行分光、泵控、自动采样；同源/跨站防护保留。需要认证时，在服务进程环境设置 `USV_WEB_REQUIRE_AUTH=1` 和 `USV_WEB_CONTROL_TOKEN`（至少 16 字符，随机生成并安全分发，不提交 Git），然后重启 Web 服务；启用认证但令牌缺失或过短会拒绝启动，仅配置 token 不启用认证。认证模式下浏览器先打开 `http://船载地址:5000/api/control/auth`，用户名 `operator`，密码为该令牌，再使用控制台。默认模式允许任何可达客户端控制，非可信网络应启用认证、网络访问隔离及 HTTPS/VPN；令牌不加密 HTTP。

```bat
bootstrap_workspace.bat
```

作用：拉取/更新外部源码目录 `ardupilot-usv/`、`WQ-USV-QGroundControl/`、`src/usv_ros/`。根仓库只管理文档、入口和总配置。

## ROS / Jetson Nano

### 采样响应超时修复更新范围

更新 `MIGO-OvO/usv_ros`，同时重启 bridge、trigger 与 pump；bridge/trigger 的 `recover_only` 查询和 capability TCP 会话回显须来自同一版本。本轮补齐完整帧边界的 STOP 优先调度，以及启动上下文发布时的请求绑定。QGC 更新 `MIGO-OvO/WQ-USV-QGroundControl` 并重新构建，获得通信取消反馈、命令/分片诊断和 Windows 部署修复。根仓库仅更新接口、部署和验收说明。`ardupilot-usv` 与 `DetFirmware` 本轮无源码或线上协议变更。

按现有停止后更新流程检出修复分支或其合并后的主分支，记录实际 SHA，重启后核对 `/usv/payload_protocol` 的 executor/tcp_session 与 `/usv/bridge_diagnostics`。正常开始/停止、断线恢复和同身份重试步骤见 `70_verification.md` 的“采样请求 TCP 与结果恢复”。

首次依赖：

```bash
cd ~/usv_ws
rosdep install --from-paths src --ignore-src -r -y
catkin_make
source devel/setup.bash
sudo apt install ros-noetic-mavros ros-noetic-mavros-extras mavlink-router python3-pip
python3 -m pip install pyserial flask flask-cors flask-socketio eventlet pymavlink
```

实验仿真科研 surface 和图件导出额外依赖（仅 `lab_sim` surface/figure_export 与其测试需要，Web 端 IDW 热力图为纯 Python，不需要）：

```bash
python3 -m pip install numpy matplotlib
```

`numpy` 用于 `scripts/lib/lab_sim/surface.py` 的 ENU 网格 surface；`matplotlib` 用于 `figure_export.py` 导出 300 DPI PNG/TIFF、SVG/PDF，缺失时导出抛 `FigureExportError`。

启动：

```bash
cd ~/usv_ws
chmod +x src/usv_ros/scripts/*.sh
src/usv_ros/scripts/start_usv_all.sh
src/usv_ros/scripts/status_usv_all.sh
```

任务数据默认写入 `~/usv_ws/data/missions`。如数据盘挂载到其他位置，使用显式绝对路径启动：

```bash
src/usv_ros/scripts/start_usv_all.sh data_dir:=/mnt/usv-data/missions
```

热点连接后可下载完整历史任务包：

```bash
curl http://10.42.0.1:5000/api/data/missions
curl http://10.42.0.1:5000/api/data/mission/<mission_id>/archive > mission.zip
```

全局命令安装后：

```bash
usvon
usvstatus
usvoff
usvdeploy
```

`usvdeploy` 语义：stop -> 自动 stash 本地改动 -> `git pull --ff-only` -> 脚本赋权 -> `catkin_make` -> start。
`usvupdate` 共用更新逻辑：工作区不干净时，先用 `git stash push --include-untracked` 备份
已跟踪文件的工作区/暂存区改动及未跟踪文件；Git 忽略的数据、日志、缓存不纳入 stash。
备份带时间标记并保留，更新后不自动恢复，命令会打印固定备份提交号和 `stash apply --index` 恢复命令。
已有 stash 不删除，干净工作区不创建新备份；备份/拉取失败则停止后续部署。
同步目标为当前分支配置的远端上游，本地已提交的分叉仍由 `--ff-only` 拒绝，不自动丢弃提交。
系统运行时 `usvupdate/usvbuild` 应拒绝执行。详细备份查看与恢复步骤见 `src/usv_ros/README.md` 与 `src/usv_ros/docs/current/operations.md`。

#### 开机热点保留与无线热部署（`usv_ros#100`）

- **开机自启与失败保留热点（`usv-boot.service`）**：使用 `src/usv_ros/scripts/install_boot_service.sh` 安装单 unit 开机自启时，默认将 `USV_KEEP_HOTSPOT_ON_BOOT_ERROR=true` 与 `USV_STOP_HOTSPOT=false` 写入 systemd unit（配置 `StartLimitIntervalSec=900`、`StartLimitBurst=3` 与 `TimeoutStartSec=270`；当宿主机 `systemd < 244` 时自动降级写入 `Restart=no` 防止重启循环）。`usv_boot_start.sh` 按先启动船载热点再启动 `mavlink-routerd` 的顺序执行，并在启动 ROS 或自检失败时仅清理残余 ROS 进程而保留热点；`usv_boot_stop.sh` 默认保留热点，仅当显式传入 `USV_STOP_HOTSPOT=true` 时才关闭热点。`is_hotspot_already_ready` 校验目标连接 UUID、mode、band、channel、PSK 与接口 `inet <HOTSPOT_IP>/` 完全一致后方可直接复用连接，避免错误复接或断链。
- **Windows 无线热点一键更新**：在已连接船载热点的 Windows 端进入 `src\usv_ros`，执行 `scripts\deploy_hotspot_update.bat`（或 `scripts\push_hotspot_update.ps1` / `create_hotspot_update.bat --deploy`，其中 `-NoBuild` 与 `-NoAutoStash` 仅允许搭配 `-Deploy` 使用，另支持 `--allow-dirty-local`）。脚本打包并校验 `git bundle` 至被忽略的 `.usv_updates/`，经 `scp` 以 `.tmp` 临时文件上传并在远端原子改名后在分离会话（`tmux` 会话 `usv_deploy`，缺少 `tmux` 时回退 `setsid`/`nohup` + `EXIT` 清理 trap）运行 `scripts/import_hotspot_update.sh`（或 `usvimport`）；旧机预检与远端并发保护 `flock` 贯穿“校验 -> fetch/合并 -> 启服”（并在启动子服务时关闭锁文件描述符 `9>&-`），记录 40 位 `BEFORE_HEAD_FULL`，拒收含 rebase/merge 冲突标记的工作区并拦截并发请求，最后以 `status_usv_all.sh` 同时满足 `status_rc == 0` 且 `ros_nodes: ALL_OK` 判定升级成功，部署日志位于 `~/usv_ws/.usv_run/logs/hotspot_deploy_*.log`。
- **旧机首次自举说明**：早期 Jetson 尚未部署含 `core.fileMode=false` 与 `--auto-stash` 的新版 `import_hotspot_update.sh`；若旧机曾手工执行 `chmod +x` 造成工作区权限位脏树，首跳升级前需先在 Jetson 执行一次 `git -C ~/usv_ws/src/usv_ros checkout -- .` 或手工拉齐 `usv_ros` 主干，随后即可全自动无线更新。

离线逻辑验证（无需硬件，在 `src/usv_ros` 目录）：

```bash
cd ~/usv_ws/src/usv_ros
python3 -m py_compile scripts/*.py scripts/lib/lab_sim/*.py
python3 -m unittest discover -s tests -p 'test_*.py'
```

实验仿真验收细项见 `docs/current/70_verification.md` 的「实验仿真 Schema v2 验证」；现场前端验收前重建产物：

```bash
cd ~/usv_ws/src/usv_ros/frontend && npm run build
```

## MAVLink router

`src/usv_ros/scripts/common_env.sh` 当前默认：

| 变量 | 默认 |
|---|---|
| `FCU_UART_DEVICE` | `/dev/ttyTHS1` |
| `FCU_UART_BAUD` | `921600` |
| `ROUTER_MAVROS_UDP` | `127.0.0.1:14550` |
| `ROUTER_BRIDGE_UDP` | `127.0.0.1:14551` |
| `ROUTER_TCP_PORT` | `5760` |

启动脚本执行：`mavlink-routerd -e 127.0.0.1:14550 -e 127.0.0.1:14551 /dev/ttyTHS1:921600`，并维护 `.usv_run/mavlink_router.pid` 与 `.usv_run/logs/mavlink_router.log`。

## QGroundControl

```bash
cd ~/usv_ws/WQ-USV-QGroundControl
make submodules
make configure
make build
```

如本机 Qt/QGC 环境不同，以 `WQ-USV-QGroundControl/README.md`、`Makefile`、`justfile` 为准。Windows 复用构建目录时，Qt 路径、架构和 MSVC 版本须与 `CMakeCache.txt` 一致。

`DISABLE_SPEECH=ON` 保留编译时禁用语音，并在构建后部署和安装部署两处使用 `windeployqt --skip-plugin-types texttospeech`。Qt 6.10.1 不支持 `--no-texttospeech`。部署工具不会清理旧目录中遗留的插件；验收此选项时使用新的 staging 目录，检查 `plugins/texttospeech` 与 TextToSpeech DLL，并执行 `cmake --install` 验证部署及 NSIS 安装包生成。具体构建、测试与 CI 结果见 [本轮审计交付记录](../reports/2026-10-23-sampling-response-audit.md)。

## ArduPilot / Pixhawk 6C

必须在 WSL Ubuntu 或 Linux 下：

```bash
cd /mnt/d/usv_ws/ardupilot-usv
git submodule update --init --recursive
./waf configure --board Pixhawk6C
./waf rover
cp build/Pixhawk6C/bin/ardurover.apj /mnt/d/usv_ws/ardurover.apj
```

生成固件后按现场刷写流程导入 Pixhawk 6C。禁止在 Windows PowerShell 中直接假定 waf 构建可用。

#### 现场 LOITER 快速回退方案

为避免现场验证期间飞控控制律异常影响采集作业，提供两层快速回退手段：

1. **水面免刷机秒级热回退（首选，无需拆舱/重启）**：
   - 在 QGC 参数表将 `LOIT_USV_MODE` 设为 `0`，下一控制周期（约 `2.5 ms`）即切回未改动过的原版 ArduRover `ModeLoiter::update()`；恢复新版平滑驻留仅需改回 `1`。
2. **岸基 USB 纯净原版固件一键切换（物理级兜底）**：
   - 根目录提供 `switch_ardurover_firmware.bat`（或 `python -B docs/tools/switch_ardurover_firmware.py`），在 `.usv_run/firmware/baseline/`（`4ad40782` 纯净原版基线）与 `.usv_run/firmware/loiter/`（特性分支新版）之间校验 `APJFWv1` / `board_id=56` / `SHA-256` 后切换写入 `ardurover.apj`：
     - 切换回原版基线：`switch_ardurover_firmware.bat baseline`
     - 切换回新版固件：`switch_ardurover_firmware.bat loiter`
     - 查看当前激活镜像：`switch_ardurover_firmware.bat status`
   - 使用 QGC「自定义固件文件」刷写 `ardurover.apj` 后，在 QGC 固件/版本信息核对 `git_identity`（`baseline` 为 `4ad40782`，`loiter` 为新版提交短哈希）。

## DetFirmware / ESP32

当前事实源：`DetFirmware/`。构建方式以该仓库内 PlatformIO/Arduino 配置为准。验证重点：

- 串口握手返回 `DET_ID:USV_DETECTOR*`。
- X/Y/Z/A 角度帧稳定输出。
- 分光帧 `0xDD` 有效位和电压字段与 ROS 解析一致。

## Windows 上位机

路径：`MotorControlApp_Pyside6/`。用于检测装置本地调试，不替代 ROS 现场主链路。协议变更需与 `pump_control_node.py`、`DetFirmware/src/main.cpp` 对齐。

## 日志

Jetson 更新 ROS 仓库后运行 `bash ~/usv_ws/src/usv_ros/scripts/install_usv_commands.sh install`，安装 `usvlogs` 快捷命令。旧独立命令及其他符号链接会先备份到目标目录的 `.usv-commands-backup.XXXXXX/`，安装过程逐项打印路径；不会覆盖备份。目录冲突须手动处理。

```bash
usvlogs pack field-1022       # 最近 3 个 ROS 会话与启动日志
usvlogs usage                # 启动日志、ROS 日志、日志包占用
usvlogs clean                # 预览
usvlogs clean --apply        # 轮转并删除过期会话/日志包，不可恢复
usvlogs auto on              # 每 10 分钟自动清理；auto off 关闭
usvlogs auto status
```

自动清理需要 `logrotate`、`cron`，以运行 USV 的普通用户启用，并确认 `systemctl is-active cron` 返回 active。自动清理默认关闭，须显式执行 `usvlogs auto on`。ROS UUID 会话、ROS 根目录日志及日志包每类至少保留最近 3 份；数量、活动会话、进程占用及最近一小时日志的保护优先。ROS 会话与根目录日志共用 512 MiB 预算，日志包预算 256 MiB；保留后仍超预算则输出目录、占用和预算告警，不删除最近份数。`clean --keep 5 --max-mib 1024` 可调整手动清理的保留数量与 ROS 预算。启动日志和 ROS 文本日志按 10 MiB、5 份轮转。检查间隔与活动文件保护意味着预算不是硬磁盘上限。工具不清理采样数据、pcap 或系统 journal。

日志包输出到 `~/usv_ws/.usv_run/bundles/`，单文件末尾最多 2 MiB、总计最多 64 MiB，截取情况见包内 `manifest.json`。Windows 同步根仓库和 ROS 仓库后，双击根目录 `download_jetson_logs.bat`，输入 IP 与包名，下载到本机 `.usv_run/downloads/`；默认 SSH 用户为 jetson，认证由 OpenSSH 处理。完整参数与保留规则见 `src/usv_ros/README.md` 的“日志管理与下载”。

| 位置 | 内容 |
|---|---|
| `.usv_run/logs/mavlink_router.log` | router 输出 |
| `.usv_run/logs/` | ROS 启停脚本后台日志 |
| Web 日志 API | 日志列表、读取、下载 |
| ROS console | 节点实时输出 |

## 最小现场启动检查

2026-10 跨端版本需成套部署：先停任务并确认执行器安全，备份配置/旧产物/故障证据，再更新 ROS（含 static/dist）、DetFirmware、ArduRover 和 QGC，最后重启并只读核验。ROS 保留请求 SQLite 与 transport 会话文件，QGC 保留 `payload-request-identity.ini`；不要通过删除账本重置编号。旧 QGC 窗口必须退出后再启动新产物，本次 Agent 未替换运行中的窗口，也未烧录设备。

先验证 STOP 与确认状态，再低负载验证准备/采样/失败恢复。油相分隔使用相对角度 R/PID，读取设备实际 PID 速度上下限，将配置圈数乘以 360° 后一次执行完整行程，例如五圈只发送一次 1800° PID 命令；完成需真实 PID_DONE 和角度解环累计行程确认。圈数范围仍为 0～10，旧 separation_rpm 只保留配置兼容。DetFirmware `2026.10.25-pid-phases1` 每轴单次 PID 最长 600 秒，首次进入剩余解环误差 10° 后另计 180 秒收敛，两项期限先到者生效。ROS 默认等待 610 秒，油相行程无进展窗口为 120 秒。部署须同时更新 ROS 与检测板，检查私有 `pid_wait_timeout` 未保留较短旧值；仅更新 ROS 不能解除旧固件 30 秒限时。出现旧动作重放、假成功、停止未确认或持续失联，立即停机并保留日志，回退匹配组合；不能回退到含已知安全缺陷的版本后继续自动采样。`rotate_runtime_logs.py` 默认 dry-run，仅显式 `--rotate` 时采用 10 MiB × 5 的 copytruncate；有微小丢行窗口，不自动处理现场证据。

```bash
usvstatus
rostopic list | grep usv
rostopic echo -n 1 /usv/bridge_diagnostics
rostopic echo -n 1 /usv/radio_status
```

上述输出只证明部分链路和进程活动：飞控/MAVROS 在线、发送计数增长、QGC 可见旧字段，均不能单独证明 ROS 当前在线或原始“待机后载荷离线”已解决。

端到端验收须记录同一运行窗口的实际部署提交与产物摘要、sysid/component、request/session/tcp_session、attempt、字段独立 freshness 及关联终态。分光未启动/正常 STOP 后，其他载荷状态应长期继续更新，不能将分光无效等同整组离线。标准 ACK、进入准备、任务终态、软件清理和实物停止分别确认；通信恢复不得续泵或重放旧请求。

本轮 Agent 仅提交/推送 PR，不合并、部署、烧录或控制硬件。操作者成套更新前，应按 [续修闭环](../reports/2026-10-19-audit-followup.md) 的版本清单与最小台架步骤验收；保留配置、身份账本和原始故障证据。
