# 隐私说明 · Privacy

适用于本仓库的 Windows 桌面版。项目维护者没有运营接收录像的服务器。VALCUT 不含广告、自动发布或使用情况遥测。

## 电脑上保存的内容

自由组合会在本地 reference 目录缓存模板显示名及数值。分享用的组合 JSON 只含数字选择、内置编号和锁定状态。

参考风格在用户数据目录的 reference 文件夹保存最近的分析报告和模板，包括文件指纹、估计切点与匹配时间。保存到 styles 的模板只包含统计数字和空值。文件名可能透露个人信息，请在分享前检查。参考视频与音轨不会上传或写入模板。

剪辑工作台在项目目录保存时间轴、配乐路径、波形和预览。项目内 preview-cache 可能含有原声和画面的分段预览。清理分段缓存会保留合成预览、时间轴、分析数据与原始文件。AI 导演将本次指令、筛选方案和可能的武器分类缓存在本机。导演的版本列表仅保留在工作台会话中，最近的请求、方案文件与对比预览可能留在项目目录。导演功能不调用 Flash。

- 素材箱保存文件路径和勾选状态。项目目录可能包含带语音的代理片、玩家昵称、击杀记录、截图、复核结果和时间轴。分享项目目录可能泄露这些内容。
- 默认数据目录为 %LOCALAPPDATA%\VALCUT。旧版可沿用 %LOCALAPPDATA%\POV-Studio。可在设置中查看项目、导出和模型位置。任务日志记录时间、任务类型、结果和耗时，可在设置中关闭。关闭日志不会清除历史文件。
- 卸载后保留项目和设置。如需删除，退出应用并备份原片，按实际设置删除不再需要的项目、缓存、日志、模型或导出文件。请勿删除与其他应用共用的文件。

## 哪些操作会联网

本地识别、剪辑、导出和使用已下载模型复核均可离线完成。内置模型服务使用本机回环地址。联网服务可收到 IP 地址和请求元数据。

| 主动操作 | 接收方与内容 |
| --- | --- |
| 下载模型 | [ModelScope](https://modelscope.cn/) 及其文件分发服务收到模型文件请求，不接收录像。 |
| 检查更新、下载新版 | [GitHub](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement) 及其文件分发服务收到正式版元数据或安装包请求。 |
| 选择并确认 Flash 复核，或在命令行指定 --flash 和候选 ID | [Google Gemini API](https://ai.google.dev/gemini-api/terms) 收到提示词、所选候选的证据图和少量上下文帧，可能出现昵称、聊天及其他画面信息。请求用你的 API 密钥认证。不发送整段录像或音轨。提交前请取得必要授权并了解服务的数据使用条款和费用。 |

如需报告隐私问题，可在 [GitHub](https://github.com/Eason-LYU/valcut/issues) 描述已脱敏的复现步骤。请勿公开原片、姓名、密钥或完整日志。

## English

The style mixer caches display names and numbers locally under reference. Exported mixes contain numeric settings, built-in IDs and locks only.

Style reference stores the latest report and numeric template in the reference folder under local app data. Reports can include file fingerprints, cuts and time correspondences. Templates contain only numeric metrics and null values. Review filenames before sharing. Reference video and sound are never uploaded or embedded.

The editor saves timelines, music paths, waveforms and previews locally. The project preview-cache can contain video and game audio. Clearing it retains the combined preview, timeline, analysis data and originals. AI Director stores the brief, proposed edits and optional weapon classifications in the project directory and does not use Flash. The version list lives in the editor session. The latest request, proposal and comparison preview may remain in the project folder.

VALCUT is a Windows desktop tool. The maintainers operate no footage collection service. There are no ads, usage telemetry or automatic publishing. The media bin stores paths and selections. Projects can contain proxies, names, screenshots, detections, review results and timelines. Treat the entire project directory as private.

Settings and local data default to %LOCALAPPDATA%\VALCUT or the legacy %LOCALAPPDATA%\POV-Studio folder. Settings shows custom locations. Optional task logs contain time, task type, outcome and elapsed time. Disabling logs does not erase earlier entries. Uninstall keeps user data. To remove it, quit the app, back up originals and delete only the projects, caches, settings, logs, exports or models you no longer need.

Scanning, editing, exporting and local review with installed models work offline. The bundled model service runs on loopback. External services may receive IP addresses and request metadata. Only the following optional actions contact these services.

- Model downloads request weights from [ModelScope](https://modelscope.cn/) and its delivery providers without sending recordings.
- Checking for updates or downloading an installer contacts [GitHub](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement) and its delivery providers.
- Confirming Flash review or specifying --flash with candidate IDs sends prompts, evidence images and selected context frames to [Google Gemini](https://ai.google.dev/gemini-api/terms), authenticated with your API key. Frames may reveal player names or chat. Full videos and audio are excluded. Obtain consent as appropriate and check the service terms and charges first.

Share only redacted steps in [public issues](https://github.com/Eason-LYU/valcut/issues). Keep recordings, keys, identities and full logs private.
