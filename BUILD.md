# 构建与发布 · Building VALCUT

[English instructions](#english)

安装包使用 NSIS，安装到当前 Windows 账户，包含桌面快捷方式、开始菜单入口和卸载器。安装目录与用户数据分开。目录中没有大模型权重。请勿将本地开发目录、录像或模型一起推送到 Git。

每次发布只修改 `Version.cs` 的 `AppVersion.Number`（主版本.次版本.修订号）。重新执行编译和打包，Git 标签使用 v 加该版本。安装验收会在中英文下加载六个窗口并校验版本显示，同时比对程序、安装包、安装标记和标签。

## 在 Windows x64 上重新构建

需要 Python 3.12 x64、.NET Framework 4.8 的 csc.exe、PowerShell 和带简体中文语言文件的 NSIS 3。构建机使用 electron-builder 提供的 [NSIS 3.0.4.1 工具包](https://github.com/electron-userland/electron-builder-binaries/releases/download/nsis-3.0.4.1/nsis-3.0.4.1.7z)，7z 文件 SHA-256 为 9877df902530f96357d13a7a31ae2b9df67f48b11ffc9a1700a7c961574ec5fa。

本仓库只存应用源码和依赖文件清单。准备依赖有两种方法。

- 下载使用相同依赖清单的 Release 的安装程序，将其安装到本地。将该安装目录用作 --assets。构建脚本只取 dependencies.sha256 中列出的 runtime、tools、models 文件并逐一核验，不会读取用户数据目录。
- 如发布页同时提供 VALCUT-runtime-<版本>.zip，可将它解压到空目录，将该目录用作 --assets。开发依赖包里没有大模型，无需用 Git LFS。

在克隆的源码根目录执行以下命令，按需替换路径。

~~~powershell
$assets = Join-Path $env:LOCALAPPDATA 'Programs\VALCUT'
.\build-studio.ps1
python .\build-installer.py --assets $assets --compiler 'C:\Tools\nsis\Bin\makensis.exe'
~~~

输出在 dist 目录。省略 --compiler 只生成安装文件清单与 build\app。可先测试这个目录中的程序。应用源码清单在 build-installer.py 中维护。修改依赖版本时需核对上游分发包并更新依赖清单和许可证。构建时不会联网或自动安装系统组件。

## 测试

~~~powershell
$env:POV_STUDIO_HOME = Join-Path $PWD 'build\test-user'
.\build\app\runtime\python.exe -B -X utf8 .\build\app\highlights.py doctor
Copy-Item test_toolkit.py,test_download.py,test_i18n.py,test_sources.py,smoke.py -Destination build\app
Push-Location build\app
.\runtime\python.exe -B -X utf8 -m unittest test_toolkit test_download test_i18n test_sources
.\runtime\python.exe -B -X utf8 smoke.py
Pop-Location
~~~

完整安装前可用 PowerShell 在空目录试装。/ISOLATED 跳过注册表、开始菜单和桌面快捷方式，/D= 必须放在最后。测试原片可在桌面中单独选择。

~~~powershell
$dest = Join-Path $PWD 'build\test-install'
$version = (Get-Content build\app\installed.flag -Raw).Trim().Split(" ")[1]
Start-Process ".\dist\VALCUT-$version-Windows-x64-Setup.exe" -ArgumentList "/S /ISOLATED /D=$dest" -Wait
& "$dest\run.cmd" doctor
~~~

还应检查缺少模型时的扫描、点击复核时的下载提示、断点续传、模型切换以及卸载后项目保留。下载的权重只保存在当前用户的模型目录。请勿从个人安装目录直接打包。

使用两段以上测试录像验证桌面流程。此测试创建隔离配置目录并实际扫描除最后一段之外的录像，不导出成片。请先完成 build/app 暂存。

~~~powershell
.\test-desktop.ps1 -Videos @('D:\Recordings\a.mp4','D:\Recordings\b.mp4')
~~~

更新检查测试默认离线。它验证版本比较、预发布过滤、资源名称和校验失败。添加 --check 会查询 GitHub，传入空目录则以测试用旧版本号验证正式版下载，不会执行安装包。

~~~powershell
$csc=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $csc /nologo /platform:x64 /codepage:65001 /out:build\app\CheckUpdates.exe /reference:build\app\VALCUT.exe .\test_updates.cs
.\build\app\CheckUpdates.exe
~~~

## 发布

[Windows 构建](.github/workflows/windows.yml)在推送 main、提交拉取请求、推送版本标签或手动触发时运行。工作流用固定 SHA-256 核对 v1.2.1 安装包和 NSIS，再提取依赖。只复用清单中的第三方运行时和检测资源。VALCUT.exe 和 Setup.exe 均由本次提交重新构建。更新依赖时需同时更新来源、校验值和第三方声明。

测试通过后下载未签名的构建产物。发布前人工核对提交、源码、依赖和校验值，审核对应源码的分发安排。签名政策见 [Code signing policy](CODE_SIGNING.md)。只有完成签名或明确标注未签名状态后才能计算最终校验值。请先上传到草稿，核对附件后再公开。不要替换已发布版本的安装包。

## English

Change only `AppVersion.Number` in `Version.cs` for a release. Recompile and package, then use the same number prefixed with v for the Git tag. The installation test checks all six window titles in both languages, version badges, executable and installer metadata, the install marker and the tag.

Build on Windows x64 with Python 3.12, .NET Framework 4.8, PowerShell and NSIS 3 with English and Simplified Chinese language files. Install a [release](https://github.com/Eason-LYU/valcut/releases) with matching dependencies and use its installation directory as the assets folder. The installer builder reads only the files in dependencies.sha256 and checks each digest. Models for optional review, user settings and projects are excluded.

~~~powershell
$assets = Join-Path $env:LOCALAPPDATA 'Programs\VALCUT'
.\build-studio.ps1
python .\build-installer.py --assets $assets --compiler 'C:\Tools\nsis\Bin\makensis.exe'
~~~

Omit --compiler to stage build\app without creating the installer in dist. Run the test commands in the section above against the staged app, with VALCUT_LANG set to en and zh in turn. The /S /ISOLATED installation test uses an empty folder and skips registry and shortcut changes. Use an isolated test home with POV_STUDIO_HOME. Close any running instance before upgrading.

[Windows CI](.github/workflows/windows.yml) checks the pinned v1.2.1 runtime source and NSIS downloads, then checks the individual runtime files against dependencies.sha256. It compiles the application and installer from the checked-out revision and runs both language suites. Downloaded CI artifacts are unsigned test builds. The workflow cannot publish releases.

Before release, review the exact commit, matching source distribution and [third-party notices](THIRD-PARTY.md). Follow the [code signing policy](CODE_SIGNING.md). Compute final hashes after signing or label the release as unsigned. Verify the draft assets before publishing. Never replace an installer under a published version.

## 真实录像回归测试 · Local footage regression

用同一组原片、相同的素材顺序和分析配置，分别在旧版和新版扫描到两个独立目录。保留原片路径。完成暂存后执行以下命令。工具只读两个项目和本地原片元数据，不生成批准记录或导出录像。输入指纹、击杀、分组或可选状态变化时返回失败，需逐项人工核对。基线本身可能漏杀，请另外对照原片。

Scan the same original files in the same order with both versions into separate folders. Keep paths and settings unchanged. Check any differences against the footage. Agreement alone cannot establish recall. This local check never approves or renders a project.

~~~powershell
Copy-Item regression.py -Destination build\app
.\build\app\runtime\python.exe -B -X utf8 .\build\app\regression.py D:\Test\baseline D:\Test\current
~~~
