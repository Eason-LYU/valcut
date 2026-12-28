# Run only against the staged installer, with a fresh profile.
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$testRoot=Join-Path $PWD ("build\ci-"+[guid]::NewGuid().ToString('N'))
$env:POV_STUDIO_HOME=Join-Path $testRoot 'profile'
$env:PYTHONUTF8='1'
New-Item -ItemType Directory -Path $env:POV_STUDIO_HOME | Out-Null
$stage=Join-Path $PWD 'build\app'
$version=(Get-Content "$stage\installed.flag" -Raw).Trim().Split(' ')[1]
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid app version' }
if ($env:GITHUB_REF_TYPE -eq 'tag' -and $env:GITHUB_REF_NAME -ne "v$version") { throw 'Version and tag differ' }
$setup=Get-Item -LiteralPath "dist\VALCUT-$version-Windows-x64-Setup.exe"
$hash=(Get-FileHash -LiteralPath $setup.FullName).Hash.ToLowerInvariant()
if ((Get-Content ($setup.FullName+'.sha256') -Raw).Trim() -cne "$hash  $($setup.Name)") { throw 'Digest mismatch' }
if ((Get-Item "$stage\VALCUT.exe").VersionInfo.ProductVersion -ne "$version.0" -or $setup.VersionInfo.ProductVersion -ne "$version.0") { throw 'Product metadata mismatch' }
$dest=Join-Path $testRoot 'installed'
$p=Start-Process -FilePath $setup.FullName -WindowStyle Hidden -ArgumentList "/S /ISOLATED /D=$dest" -Wait -PassThru
if ($p.ExitCode -ne 0 -or !(Test-Path "$dest\isolated.flag")) { throw 'Isolated install failed' }
$files=Get-Content build\contents.txt -Encoding UTF8
foreach ($name in @('LICENSE','PRIVACY.md','CODE_SIGNING.md','CONTRIBUTING.md','THIRD-PARTY.md')) {
    if ($name -notin $files) { throw "Missing $name" }
}
$actual=Get-ChildItem -LiteralPath $dest -Recurse -File | ForEach-Object {$_.FullName.Substring($dest.Length+1).Replace('\','/')}
if (Compare-Object ($files+@('isolated.flag','Uninstall.exe')) $actual) { throw 'Unexpected installation contents' }
foreach ($name in $files) {
    if ((Get-FileHash -LiteralPath "$dest\$name").Hash -ne (Get-FileHash -LiteralPath "$stage\$name").Hash) {
        throw "Installed file differs from stage: $name"
    }
}
$versionLog=Join-Path $testRoot 'versions.log'
$check=Start-Process -FilePath "$dest\VALCUT.exe" -ArgumentList '--check-versions' -WindowStyle Hidden -Wait -PassThru -RedirectStandardError $versionLog
if ($check.ExitCode -ne 0) { Get-Content $versionLog; throw 'Desktop version check failed' }
Write-Output "Verified all six desktop windows in both languages for $version"
Copy-Item -LiteralPath test_toolkit.py,test_download.py,test_i18n.py,test_sources.py,smoke.py -Destination $dest
Push-Location $dest
try {
    foreach ($lang in @('en','zh')) {
        $env:VALCUT_LANG=$lang
        .\runtime\python.exe -B -X utf8 -m unittest test_toolkit test_download test_i18n test_sources
        if ($LASTEXITCODE -ne 0) { throw "Unit tests failed in $lang" }
    }
    .\runtime\python.exe -B -X utf8 smoke.py
    if ($LASTEXITCODE -ne 0) { throw 'Synthetic media tests failed' }
} finally { Pop-Location }
$commit=git rev-parse HEAD
if ($LASTEXITCODE -ne 0) { throw 'Cannot determine source revision' }
[ordered]@{commit=$commit;version=$version;installer=$setup.Name;sha256=$hash;files=$files.Count;signing='unsigned'} |
    ConvertTo-Json | Set-Content -LiteralPath build\build-info.json -Encoding utf8
Get-Content build\build-info.json
