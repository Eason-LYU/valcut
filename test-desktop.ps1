param([Parameter(Mandatory=$true)][string[]]$Videos)
$ErrorActionPreference='Stop'
$paths=@($Videos | ForEach-Object {(Resolve-Path -LiteralPath $_).Path})
if($paths.Count -lt 2){throw 'Provide at least two distinct video files. The final video is excluded from detection.'}
$prior=$env:POV_STUDIO_HOME
Push-Location -LiteralPath $PSScriptRoot
try {
$env:POV_STUDIO_HOME=Join-Path $PWD ("build\workflow-"+[guid]::NewGuid().ToString('N'))

$framework=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
& "$framework\csc.exe" /nologo /main:DesktopTest /platform:x64 /optimize+ /codepage:65001 /out:build\app\Test.exe "/reference:$framework\WPF\PresentationFramework.dll" "/reference:$framework\WPF\PresentationCore.dll" "/reference:$framework\WPF\WindowsBase.dll" /reference:System.Xaml.dll /reference:System.Web.Extensions.dll /reference:System.Windows.Forms.dll .\Studio.cs .\Montage.cs .\Reference.cs .\Mixer.cs .\Director.cs .\ModelManager.cs .\I18n.cs .\Version.cs .\Library.cs .\Preferences.cs .\Updates.cs .\test_desktop.cs
if($LASTEXITCODE -ne 0){throw 'test compile'}
$env:POV_STUDIO_HOME
& .\build\app\Test.exe @paths
if($LASTEXITCODE -ne 0){throw 'Desktop integration failed'}
} finally {
 $env:POV_STUDIO_HOME=$prior
 Pop-Location
}
