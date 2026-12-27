# 构建与发布

安装包使用 NSIS，安装到当前 Windows 账户，包含桌面快捷方式、开始菜单入口和卸载器。安装目录与用户数据分开。目录中没有大模型权重。请勿将本地开发目录、录像或模型一起推送到 Git。

## 在 Windows x64 上重新构建

需要 Python 3.12 x64、.NET Framework 4.8 的 csc.exe、PowerShell 和带简体中文语言文件的 NSIS 3。构建机使用 electron-builder 提供的 [NSIS 3.0.4.1 工具包](https://github.com/electron-userland/electron-builder-binaries/releases/download/nsis-3.0.4.1/nsis-3.0.4.1.7z)，7z 文件 SHA-256 为 9877df902530f96357d13a7a31ae2b9df67f48b11ffc9a1700a7c961574ec5fa。

本仓库只存应用源码和依赖文件清单。准备依赖有两种方法。

- 下载同版本 Release 的安装程序，将其安装到本地。将该安装目录用作 --assets。构建脚本只取 dependencies.sha256 中列出的 runtime、tools、models 文件并逐一核验，不会读取用户数据目录。
- 如发布页同时提供 POV-Studio-runtime-1.0.0.zip，可将它解压到空目录，将该目录用作 --assets。开发依赖包里没有大模型，无需用 Git LFS。

在克隆的源码根目录执行以下命令，按需替换路径。

~~~powershell
$assets = Join-Path $env:LOCALAPPDATA 'Programs\POV Studio'
.\build-studio.ps1
python .\build-installer.py --assets $assets --compiler 'C:\Tools\nsis\Bin\makensis.exe'
~~~

输出在 dist 目录。省略 --compiler 只生成安装文件清单与 build\app。可先测试这个目录中的程序。应用源码清单在 build-installer.py 中维护。修改依赖版本时需核对上游分发包并更新依赖清单和许可证。构建时不会联网或自动安装系统组件。

## 测试

~~~powershell
$env:POV_STUDIO_HOME = Join-Path $PWD 'build\test-user'
.\build\app\runtime\python.exe -B -X utf8 .\build\app\highlights.py doctor
Copy-Item test_toolkit.py,test_download.py,smoke.py -Destination build\app
Push-Location build\app
.\runtime\python.exe -B -X utf8 -m unittest test_toolkit test_download
.\runtime\python.exe -B -X utf8 smoke.py
Pop-Location
~~~

完整安装前可用 PowerShell 在空目录试装。/ISOLATED 跳过注册表、开始菜单和桌面快捷方式，/D= 必须放在最后。测试原片可在桌面中单独选择。

~~~powershell
$dest = Join-Path $PWD 'build\test-install'
Start-Process .\dist\POV-Studio-1.0.0-Windows-x64-Setup.exe -ArgumentList "/S /ISOLATED /D=$dest" -Wait
& "$dest\run.cmd" doctor
~~~

还应检查缺少模型时的扫描、点击复核时的下载提示、断点续传、模型切换以及卸载后项目保留。下载的权重只保存在当前用户的模型目录。请勿从个人安装目录直接打包。

## 发布

把源码仓库推送到选定的远端后，在 Releases 新建 v1.0.0，附上安装包及其 SHA-256 文件。开发依赖 ZIP 可作为单独的可选附件。普通用户只需要 Setup.exe。不要把含 8B 或 12B 权重的旧版便携包当成安装程序发布。

当前安装程序未使用代码签名证书。公开分发前请检查第三方声明、许可证、对应源码分发安排、签名和项目本身的授权方式。没有收到项目所有者的开源许可选择，本仓库未自行指定开源许可证。
