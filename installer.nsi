; Copree Launcher NSIS Installer Script
; =======================================
; Generates single .exe installer with:
; - Language selection at start
; - Custom installation directory
; - Desktop and Start Menu shortcuts
; - Uninstaller
; - Optional auto-start
;
; 编码：本文件必须存为 UTF-8 with BOM，且脚本里要 Unicode true，两者缺一不可。
; 少了 BOM，makensis 按系统 ANSI 代码页读脚本：「选择安装语言」显示成
; 「é%%œæ<Ó …」，桌面快捷方式变成「Copree å¯åŠ¨å™¨」；少了 Unicode true，
; 输出的是 ANSI 安装器，中文串照样掉。scripts/stage.sh 里有断言守着。
;
; 文案顺序：MUI 的 PAGE_* 宏在插入那一刻读取 MUI_WELCOMEPAGE_TITLE 这类 define，
; 所以文案必须写在 !insertmacro MUI_PAGE_WELCOME 之前——写在后面等于没写。

Unicode true

; 品牌取自主仓根的 branding.json，由 scripts/render_brand.py 渲染成 brand.nsh（stage.sh 调用）。
; 改名、换图标只动那份 JSON，这里不写死任何名字。本地直接编译这份 nsi 时没有 brand.nsh，
; 回落到下面这组默认值——它们只是"能编过"的兜底，不参与正式打包。
!if /FileExists "brand.nsh"
  !include "brand.nsh"
!endif
!ifndef BRAND_PRODUCT
  !define BRAND_PRODUCT "Copree"
!endif
!ifndef BRAND_LABEL
  !define BRAND_LABEL "Copree 启动器"
!endif
!ifndef BRAND_EXE
  !define BRAND_EXE "Copree.exe"
!endif
!ifndef BRAND_ASSET_WIN
  !define BRAND_ASSET_WIN "Copree-Installer.exe"
!endif
!ifndef BRAND_ICON_INSTALLER
  !define BRAND_ICON_INSTALLER "frontend\public\brand\coprexist-installer.ico"
!endif

!include "MUI2.nsh"

; --- Basic Information ---
Name "${BRAND_LABEL}"
OutFile "${BRAND_ASSET_WIN}"
InstallDir "$LOCALAPPDATA\${BRAND_PRODUCT}"
InstallDirRegKey HKCU "Software\${BRAND_PRODUCT}" "InstallDir"
RequestExecutionLevel admin

; --- Version Info ---
; 版本由 CI 生成 source/version.nsh 注入（Tag 去掉 v 前缀），本地打包没有它就回落 0.0.0
!if /FileExists "version.nsh"
  !include "version.nsh"
!endif
!ifndef VER3
  !define VER3 "0.0.0"
!endif
!ifndef VER4
  !define VER4 "0.0.0.0"
!endif
VIProductVersion "${VER4}"
VIAddVersionKey "ProductName" "${BRAND_LABEL}"
VIAddVersionKey "CompanyName" "${BRAND_PRODUCT}"
VIAddVersionKey "FileVersion" "${VER3}"
VIAddVersionKey "FileDescription" "${BRAND_TAGLINE} Installer"

; --- Interface Settings ---
!define MUI_ICON "${BRAND_ICON_INSTALLER}"
!define MUI_UNICON "${BRAND_ICON_INSTALLER}"
!define MUI_ABORTWARNING

; --- Language Selection ---
; Show language selection dialog before welcome page
!define MUI_LANGDLL_ALLLANGUAGES

; --- Language Dialog Settings ---
; Chinese texts
!define MUI_LANGDLL_WINDOWTITLE "选择安装语言"
!define MUI_LANGDLL_INFO "请选择安装过程中使用的语言："

!define MUI_WELCOMEPAGE_TITLE "欢迎安装 ${BRAND_LABEL}"
!define MUI_WELCOMEPAGE_TEXT "本向导将引导您完成 ${BRAND_LABEL} 的安装。$\r$\n$\r$\n${BRAND_PRODUCT} 是一个本地 AI 社交网络，支持与多个 AI 角色进行对话。$\r$\n$\r$\n点击下一步继续。"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${BRAND_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "启动 ${BRAND_PRODUCT}"

; --- Installation Pages ---
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "LICENSE.txt"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

; --- Uninstallation Pages ---
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

; --- Languages ---
!insertmacro MUI_LANGUAGE "SimpChinese"
!insertmacro MUI_LANGUAGE "English"

; --- Installation Section ---
Section "${BRAND_LABEL}" SecMain
  SetOutPath "$INSTDIR"
  
  ; Copy all files
  File /r "dist\${BRAND_PRODUCT}\*.*"
  
  ; Write registry (install path)
  WriteRegStr HKCU "Software\${BRAND_PRODUCT}" "InstallDir" "$INSTDIR"
  
  ; Create uninstaller
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  
  ; Create Start Menu shortcuts
  CreateDirectory "$SMPROGRAMS\${BRAND_PRODUCT}"
  CreateShortCut "$SMPROGRAMS\${BRAND_PRODUCT}\${BRAND_LABEL}.lnk" "$INSTDIR\${BRAND_EXE}" "" "$INSTDIR\${BRAND_EXE}" 0
  CreateShortCut "$SMPROGRAMS\${BRAND_PRODUCT}\卸载 ${BRAND_PRODUCT}.lnk" "$INSTDIR\Uninstall.exe"
  
  ; Create Desktop shortcut
  CreateShortCut "$DESKTOP\${BRAND_LABEL}.lnk" "$INSTDIR\${BRAND_EXE}" "" "$INSTDIR\${BRAND_EXE}" 0
  
  ; Write uninstall information to registry
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${BRAND_PRODUCT}" "DisplayName" "${BRAND_LABEL}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${BRAND_PRODUCT}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${BRAND_PRODUCT}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${BRAND_PRODUCT}" "DisplayVersion" "${VER3}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${BRAND_PRODUCT}" "Publisher" "${BRAND_PRODUCT}"
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${BRAND_PRODUCT}" "NoModify" 1
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${BRAND_PRODUCT}" "NoRepair" 1

  ; 让资源管理器重读 shell 图标：升级安装后 exe 换了新图标，Explorer 仍按旧缓存画，
  ; 用户看到的就是"图标还是糊的"。这一下通知是标准做法，不用让用户手动清缓存。
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, i 0, i 0)'

SectionEnd

; --- Uninstallation Section ---
Section "Uninstall"
  ; Delete files
  RMDir /r "$INSTDIR"
  
  ; Delete shortcuts
  Delete "$DESKTOP\${BRAND_LABEL}.lnk"
  RMDir /r "$SMPROGRAMS\${BRAND_PRODUCT}"
  
  ; Delete registry keys
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${BRAND_PRODUCT}"
  DeleteRegKey HKCU "Software\${BRAND_PRODUCT}"
  
SectionEnd

; --- Language Selection Function ---
Function .onInit
  ; Show language selection dialog
  !insertmacro MUI_LANGDLL_DISPLAY
FunctionEnd
