# Ubuntu 与 VirtualBox IC615

**简体中文** | [English](../en/linux-ic615.md) · [项目首页](../../README.md) · [文档目录](index.md)

CoLayout 桌面与本地版图 Agent API 运行在 Ubuntu。Virtuoso、OA 库、PDK 和 XStream 运行在可达的 IC615 VirtualBox 来宾。参照[安装说明](setup.md)配置来宾的 SSH 别名或转发端口。

## 启动现有安装

启动已配置的虚拟机，登录来宾桌面，在目标工程目录启动 Virtuoso。随后在 CoLayout 源码目录运行以下命令。

~~~bash
./tools/project.sh doctor
.venv/bin/python -m colayout_lite.bootstrap windows
.venv/bin/python -m colayout_lite.bootstrap connect
./tools/project.sh start
./tools/project.sh status
~~~

`./tools/project.sh` 与 `./tools/project.sh start` 等价，会等待 APP 服务就绪。`status` 参数用于查询已运行的 APP。

在提供 XWayland 的 Wayland 桌面上，启动器默认使用 Qt 的 `xcb` 后端，以保持弹出菜单兼容性。需要测试其他后端时可显式设置 `QT_QPA_PLATFORM`。

`windows` 有多个 CIW 时，使用 `connect --window <返回的 CIW ID>`，选择与目标工程目录和日志匹配的窗口。该 CIW 新启动且尚未加载 Bridge 时，首次连接追加 `--bootstrap`。核对连接返回的进程和来宾工程目录。

IC615 的常规配对导入需要 Layout XL 窗口。打开与目标对应的原理图，在 Virtuoso 选择 Launch → Layout XL → Open Existing，选中同一 layout。保存设计，再从 CoLayout 拉取。IC615 使用 Layout XL 的实际实例绑定和 Check Against Source 报告。应用中的网络来自 Layout。

## 本机安装与版图 Agent

首次安装运行 `./setup.sh`。它用 uv 建立 Python 3.13 环境，并校验锁定版本的 Bridge 及两个兼容补丁。运行 `./tools/project.sh test` 执行公开回归。在没有桌面的环境中可用 `QT_QPA_PLATFORM=xcb xvfb-run -a ./tools/project.sh test`。

本机连接配置保存在 `.env` 和 `config/colayout_lite.json`。旧版来宾可能需要仅作用于该 SSH 别名的算法兼容设置和项目专用密钥。请核对主机密钥。来宾可使用用户级 Python 3.6.15 运行 Bridge 和服务器 DRC 进程。

在桌面应用启动后运行 `.venv/bin/python tools/create_layout_agent.py` 可生成相邻的 `colayout-layout-agent` 工作文件夹。更新已有客户端时加 `--update`。从该文件夹运行下列命令验证应用连接。

~~~bash
./run-python service.py connect
./run-python api.py --client setup-probe workspace status
~~~

## SKY130A 与 Magic DRC

已使用现有 IC615 SKY130A 工艺配置和 Magic 8.3.525 验证。通过工艺审核流程绑定来宾 XStream 可执行文件与层映射，以及宿主机 Magic 可执行文件、PDK 根目录、`sky130A.tech` 和 `sky130A.magicrc`。Magic 对已核对的私有版图副本执行 `drc(full)`，检查整个 GDS，CoLayout 返回与指定操作区相交的标记。当前 Magic 入口适用于无需排除子操作区或原生层次模块输入几何的检查。

原生验证覆盖两级运放配对导入及 `li1` 到 `met5` 的五对相邻层单孔。原生定义只有单孔间距时，创建阵列需要提供合法的间距参数。运放通过 Magic DRC，临时加入的金属窄线违规也被检出，撤销后复跑通过。

在 CoLayout 导入已配对的版图，选中操作区并运行“服务器 DRC”。版图 Agent 也可接入该区域后调用 `server_drc_region`。每次任务的 XStream 日志、Magic 日志、原始标记和结果 JSON 保存在 `artifacts/drc/jobs/`。工艺包、版图存档和检查产物应保存在本机。

## IC615 与 Calibre

另一份 C13 运放测试副本完成了画线、过孔创建和桌面“写入”后读回核对。XStream 导出及 Calibre 区域规则编译已验证。运行 Calibre DRC 需要对应的工艺规则和有效许可。

---

**简体中文** | [English](../en/linux-ic615.md) · [项目首页](../../README.md) · [文档目录](index.md)
