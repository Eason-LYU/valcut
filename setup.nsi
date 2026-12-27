Unicode true
!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"
!include "x64.nsh"
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\POVStudio"
!define APP "POV Studio"
Name "POV Studio"
OutFile "dist\POV-Studio-1.0.0-Windows-x64-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\POV Studio"
InstallDirRegKey HKCU "${KEY}" "InstallLocation"
RequestExecutionLevel user
SetCompressor lzma
SetCompressorDictSize 16
BrandingText "POV Studio   /   1.0.0"
VIProductVersion "1.0.0.0"
VIAddVersionKey "ProductName" "POV Studio"
VIAddVersionKey "FileDescription" "POV Studio Setup"
VIAddVersionKey "FileVersion" "1.0.0"
VIAddVersionKey "LegalCopyright" "POV Studio contributors"
!define MUI_ICON "studio.ico"
!define MUI_UNICON "studio.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "安装 POV Studio"
!define MUI_WELCOMEPAGE_TEXT "将第一人称录像整理成逐杀和多杀集锦。$\r$\n$\r$\n基础识别和剪辑可离线运行。Qwen 和 Gemma 可在安装后通过「模型管理」自选下载。$\r$\n$\r$\n此安装只对当前 Windows 账户生效。更新前请先退出旧版。"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\POV-Studio.exe"
!define MUI_FINISHPAGE_RUN_TEXT "启动 POV Studio"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"
Var isolated
Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "仅支持 Windows x64。"
    Abort
  ${EndIf}
  SetShellVarContext current
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/ISOLATED" $1
  ${IfNot} ${Errors}
    StrCpy $isolated "1"
  ${EndIf}
FunctionEnd
Section
  SetShellVarContext current
  ${If} ${FileExists} "$INSTDIR\*.*"
  ${AndIfNot} ${FileExists} "$INSTDIR\installed.flag"
    MessageBox MB_ICONSTOP|MB_OK "请选择空文件夹，或选择已经安装 POV Studio 的目录。" /SD IDOK
    Abort
  ${EndIf}
  SetOverwrite on
  !include "build\install.nsh"
  SetOutPath "$INSTDIR"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  ${If} $isolated == "1"
    FileOpen $0 "$INSTDIR\isolated.flag" w
    FileClose $0
  ${Else}
    Delete "$INSTDIR\isolated.flag"
    CreateShortcut "$SMPROGRAMS\POV Studio.lnk" "$INSTDIR\POV-Studio.exe"
    CreateShortcut "$DESKTOP\POV Studio.lnk" "$INSTDIR\POV-Studio.exe"
    WriteRegStr HKCU "${KEY}" "DisplayName" "POV Studio"
    WriteRegStr HKCU "${KEY}" "DisplayVersion" "1.0.0"
    WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\POV-Studio.exe"
    WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
    WriteRegStr HKCU "${KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
    WriteRegDWORD HKCU "${KEY}" "NoModify" 1
    WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
  ${EndIf}
SectionEnd
Section "Uninstall"
  SetShellVarContext current
  IfFileExists "$INSTDIR\installed.flag" +2
    Abort
  ${IfNot} ${FileExists} "$INSTDIR\isolated.flag"
    ReadRegStr $0 HKCU "${KEY}" "InstallLocation"
    ${If} $0 == "$INSTDIR"
      Delete "$SMPROGRAMS\POV Studio.lnk"
      Delete "$DESKTOP\POV Studio.lnk"
      DeleteRegKey HKCU "${KEY}"
    ${EndIf}
  ${EndIf}
  !include "build\uninstall.nsh"
  Delete "$INSTDIR\isolated.flag"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
