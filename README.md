# 瓦片 · VALCUT

**你负责乱杀，剩下的交给瓦片。**

简体中文 · [English](README.en.md) · [下载 Windows 安装包](https://github.com/Eason-LYU/valcut/releases/latest)

[开源许可](LICENSE) · [隐私说明](PRIVACY.md) · [参与贡献](CONTRIBUTING.md) · [Code signing policy](CODE_SIGNING.md) · [自动构建](https://github.com/Eason-LYU/valcut/actions/workflows/windows.yml)

安装时可选简体中文或英语。应用首次启动跟随 Windows 的显示语言，点击顶部 **EN / 中文** 随时切换，自动记住选择。语言只改变界面和提示，保留原始玩家名、证据和已选片段。

Windows x64 本地无畏契约击杀集锦工具。导入 MP4 或 WebM，自动识别视角、击杀者和回合，审核后从原始录像导出两种集锦。无需手动标记时间码。

## 安装与使用

1. 在 [Releases](https://github.com/Eason-LYU/valcut/releases/latest) 下载文件名以 **Windows-x64-Setup.exe** 结尾的安装包。双击安装后从桌面或开始菜单启动。源码 ZIP 供开发者使用。
2. 拖入录像或文件夹，也可以一次选择多段录像。素材箱只记录文件位置与勾选状态，支持多次添加、去重、移除和下次启动恢复。移除不会删除原片。回放优先读取左下角视角名，游戏实录识别本人金边。实录识别不到时，选择「游戏实录」并输入固定视角名。目录扫描仅处理本层，同目录中有原片时默认跳过同名逐个、逐杀和多杀示范片。
3. 在「素材箱」勾选想处理的录像，设置选片模式、节奏、画质与风格，点击「开始识别」才会生成代理并运行 OCR。「多杀」只保留同一文件、同一视角、同一回合至少三杀，五杀标记 ACE。无可靠比分的候选仅进「逐杀」。选「双版本」可用一次勾选输出两条视频。
4. 识别后自动进入片段审核，并预选当前模式下完整、去重的片段。可随时检查击杀时间、证据和预览。切换选片模式后可重新选择完整片段并去重。用空格播放，数字键跳到对应击杀，A 保留，X 排除，上下键切换。在左侧勾选或点「选择完整片段并去重」，再点击「确认并导出」。草稿会自动保存，不等于批准。
5. 默认使用原声 1080p60，长间隔会切掉等待。需要保留第一杀至最后一杀之间的全部画面时选「首末杀连续」。支持横屏、竖屏、赛事回顾和三种画质档。导出使用原片视频及第一条音轨，音频转 AAC 立体声。优先使用 NVENC，不可用时可通过 CPU 编码。高级配置可设 encoder 为 cpu。

遇到火男（不死鸟）大招时，带大招图标的击破记录不计入击杀数。若同视角、同比分下 6.1 秒内接着出现真实击杀，预览和导出会保留前面的交火。旧项目需重新识别，已有导出和草稿不会自动改写。

当前安装包未签名，可用 Get-FileHash 核对发布页提供的 SHA-256。建议 Windows 10 或 11 x64，需 .NET Framework 4.8 和 Microsoft Visual C++ x64 运行库。若启动识别时提示缺少 MSVCP140.dll，请安装 [微软 x64 运行库](https://aka.ms/vs/17/release/vc_redist.x64.exe)。不必另装 Python、FFmpeg、Ollama 或 AI 应用。原片预览依赖 Windows 可用解码器。对局 UI、回放遮挡、重名、残缺片段等会影响识别，导出前请核对证据。

## 模型管理

扫描和剪辑使用本地 OCR、画面检测和时间规则。安装包带有小型 PP-OCRv5 识别文件，无需下载大模型即可完成全部基础剪辑。

顶部「设置 → 模型与复核」可单独下载 Qwen3-VL 8B Q4（约 6.19 GB）或 Gemma 4 12B Q4（约 7.30 GB）。点击下载才会连接 ModelScope。支持暂停、恢复和 SHA-256 校验。切换目录不移动旧文件，可手动复制后点「重新校验」。建议保留足够磁盘空间。多模态模型仅对已选候选提供读字意见，不批准选片，不修改证据或切点。显存不足可跳过模型复核。

点击「复核已选」才会加载模型，结束后释放。可选「仅复核疑点与 ACE」，覆盖比分异常、低置信度、密集击杀、其他警示、已有分歧和五杀以上。Shift 点击可强制重读。已复核的相同模型和证据可复用缓存。

## 设置与文件位置

「设置」顶部显示版本号。可切换复核方式与仅复核疑点选项。Flash 仅本次运行有效，启动时恢复上次使用的本地模型。已有模型请选择「文件位置 → 模型位置」，指向包含权重和视觉投影文件的目录。

「文件位置」还可以设置新项目与缓存的根目录、默认导出目录。已有项目和录像不会被移动。素材箱和偏好保存在用户目录的 library.json 和 preferences.json。可在「运行日志」查看最近 150 条任务记录、打开日志目录或关闭记录。任务日志仅记录时间、任务类型、结果和耗时。

在「设置 → 应用更新」主动检查 GitHub 正式版。发现新版本后可选保存目录下载，校验 SHA-256 后再选择「退出并安装」。当前安装包未签名，校验值来自同一 GitHub 发布页，不能替代发布者签名。程序不会在启动时检查或自动安装。

## 文件与隐私

安装版数据在 %LOCALAPPDATA%\VALCUT 下（升级用户沿用已有的 %LOCALAPPDATA%\POV-Studio），projects 存放项目、缩略图、代理、候选 JSON 和 CSV、离线审核页以及可重编辑时间轴。用「打开项目」选择 candidates.json。默认模型目录为 models，配置保存在 config.json。停止扫描后重新导入同一来源可恢复已完成的缓存。卸载和更新保留这些用户数据，需彻底清除时请先备份项目，再自行处理用户数据目录和自选模型目录。

默认本地运行，不自动上传或发布。可选的 Flash 模式需要主动选择并确认，向 Google 的 Gemini 接口发送所选候选的少量局部截图和上下文帧，画面可能包含游戏昵称。不会向模型下载站发送素材。无 API 密钥也可以正常剪辑。

## 命令行

在安装目录打开 PowerShell。可设置 $env:VALCUT_LANG="zh" 或 "en" 临时切换输出语言。下列命令分步执行，示例 ID 请换成候选表内的真实编号。

~~~powershell
.\run.cmd doctor
.\run.cmd --work D:\Review scan D:\Recordings
.\run.cmd --work D:\Review verify --local qwen --ids K123456
.\run.cmd --work D:\Review approve --ids K123456 --mode multi --style clean --quality standard --cut smart
.\run.cmd --work D:\Review render D:\Exports\VALCUT.mp4
~~~

可选 every 或 multi，clean、vertical 或 recap，compact、standard 或 high，smart 或 continuous。可用 scan --sources-file files.json 批量扫描，清单应为视频绝对路径组成的 JSON 数组。扫描支持 --workers 1、2、3。复核可加 --local gemma、--focus 或 --force。批准后可编辑 timeline.json 再执行 render，不能截掉已保留组的击杀。再次在桌面版导出会按照当前选择重建时间轴。

开发构建见 [BUILD.md](BUILD.md)，第三方组件见 [THIRD-PARTY.md](THIRD-PARTY.md)。本项目为独立工具，与 Riot Games 无官方关联。

## 开源许可

版权归 VALCUT 贡献者所有。除另有声明外，本仓库中 VALCUT 的原创代码及构建脚本采用 [GNU GPL 第 3 版](LICENSE)（仅此版本，SPDX 标识为 GPL-3.0-only），不提供任何担保。分发修改版时请保留许可声明，并按许可提供对应源代码。第三方组件及可选模型沿用各自的许可，详见[第三方说明](THIRD-PARTY.md)。录制素材及导出视频不在此授权范围内。
