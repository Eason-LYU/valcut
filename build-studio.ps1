$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$framework=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
& "$framework\csc.exe" /nologo /target:winexe /win32icon:studio.ico /platform:x64 /optimize+ /codepage:65001 /out:VALCUT.exe "/reference:$framework\WPF\PresentationFramework.dll" "/reference:$framework\WPF\PresentationCore.dll" "/reference:$framework\WPF\WindowsBase.dll" /reference:System.Xaml.dll /reference:System.Web.Extensions.dll /reference:System.Windows.Forms.dll .\Studio.cs .\Montage.cs .\Reference.cs .\Mixer.cs .\Director.cs .\ModelManager.cs .\I18n.cs .\Version.cs .\Library.cs .\Preferences.cs .\Updates.cs
exit $LASTEXITCODE
