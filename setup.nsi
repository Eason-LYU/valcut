Unicode true
!ifndef APP_VERSION
  !error "Run build-installer.py to pass the version from Version.cs"
!endif
!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"
!include "x64.nsh"
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\POVStudio"
!define APP "VALCUT"
Name "VALCUT"
OutFile "dist\VALCUT-${APP_VERSION}-Windows-x64-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\VALCUT"
InstallDirRegKey HKCU "${KEY}" "InstallLocation"
RequestExecutionLevel user
SetCompressor lzma
SetCompressorDictSize 16
BrandingText "VALCUT   /   ${APP_VERSION}"
VIProductVersion "${APP_VERSION}.0"
VIAddVersionKey "ProductName" "VALCUT"
VIAddVersionKey "ProductVersion" "${APP_VERSION}.0"
VIAddVersionKey "FileDescription" "VALCUT Setup"
VIAddVersionKey "FileVersion" "${APP_VERSION}"
VIAddVersionKey "LegalCopyright" "VALCUT contributors"
!define MUI_ICON "studio.ico"
!define MUI_UNICON "studio.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "$(WelcomeTitle)"
!define MUI_WELCOMEPAGE_TEXT "$(WelcomeText)"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\VALCUT.exe"
!define MUI_FINISHPAGE_RUN_TEXT "$(Launch)"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!define MUI_LANGDLL_ALLLANGUAGES
!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_LANGUAGE "SimpChinese"
LangString WelcomeTitle ${LANG_SIMPCHINESE} "安装瓦片 VALCUT"
LangString WelcomeTitle ${LANG_ENGLISH} "Install VALCUT"
LangString WelcomeText ${LANG_SIMPCHINESE} "你负责乱杀，剩下的交给瓦片。$\r$\n$\r$\n扫描、选片和导出都能离线完成。需要 AI 复核时，可在「设置」下载 Qwen 或 Gemma。$\r$\n$\r$\n仅安装到当前 Windows 账户。更新前请先退出旧版。"
LangString WelcomeText ${LANG_ENGLISH} "You get the kills. VALCUT makes the reel.$\r$\n$\r$\nScan, review and export offline. For optional AI review, download Qwen or Gemma in Settings after installation.$\r$\n$\r$\nThis setup installs for the current Windows user. Close VALCUT before updating."
LangString Launch ${LANG_ENGLISH} "Launch VALCUT"
LangString Launch ${LANG_SIMPCHINESE} "启动瓦片 VALCUT"
LangString WindowsOnly ${LANG_ENGLISH} "VALCUT requires Windows x64."
LangString WindowsOnly ${LANG_SIMPCHINESE} "仅支持 Windows x64。"
LangString EmptyFolder ${LANG_ENGLISH} "Choose an empty folder or an existing VALCUT installation."
LangString EmptyFolder ${LANG_SIMPCHINESE} "请选择空文件夹或已有的瓦片安装目录。"
Var isolated
Function .onInit
  ${IfNot} ${Silent}
    !insertmacro MUI_LANGDLL_DISPLAY
  ${EndIf}
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "$(WindowsOnly)"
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
    MessageBox MB_ICONSTOP|MB_OK "$(EmptyFolder)" /SD IDOK
    Abort
  ${EndIf}
  ${If} ${FileExists} "$INSTDIR\installed.flag"
    Delete "$INSTDIR\POV-Studio.exe"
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
    ReadRegStr $0 HKCU "${KEY}" "InstallLocation"
    ${If} $0 == "$INSTDIR"
      Delete "$SMPROGRAMS\POV Studio.lnk"
      Delete "$DESKTOP\POV Studio.lnk"
    ${EndIf}
    WriteRegStr HKCU "${KEY}" "Language" "$LANGUAGE"
    CreateShortcut "$SMPROGRAMS\VALCUT.lnk" "$INSTDIR\VALCUT.exe"
    CreateShortcut "$DESKTOP\VALCUT.lnk" "$INSTDIR\VALCUT.exe"
    WriteRegStr HKCU "${KEY}" "DisplayName" "VALCUT"
    WriteRegStr HKCU "${KEY}" "DisplayVersion" "${APP_VERSION}"
    WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\VALCUT.exe"
    WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
    WriteRegStr HKCU "${KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
    WriteRegDWORD HKCU "${KEY}" "NoModify" 1
    WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
  ${EndIf}
SectionEnd
Function un.onInit
  ReadRegStr $0 HKCU "${KEY}" "Language"
  ${If} $0 != ""
    StrCpy $LANGUAGE $0
  ${EndIf}
FunctionEnd
Section "Uninstall"
  SetShellVarContext current
  IfFileExists "$INSTDIR\installed.flag" +2
    Abort
  ${IfNot} ${FileExists} "$INSTDIR\isolated.flag"
    ReadRegStr $0 HKCU "${KEY}" "InstallLocation"
    ${If} $0 == "$INSTDIR"
      Delete "$SMPROGRAMS\VALCUT.lnk"
      Delete "$DESKTOP\VALCUT.lnk"
      DeleteRegKey HKCU "${KEY}"
    ${EndIf}
  ${EndIf}
  !include "build\uninstall.nsh"
  Delete "$INSTDIR\isolated.flag"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
