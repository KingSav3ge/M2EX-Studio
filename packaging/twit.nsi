; The TWIT installer. packaging/build_release.py runs it with /DVERSION /DDIST /DOUT /DFILES /DLICENCE /DSIZE.
; Installs for the current user only (no administrator), and removes only the files it put there:
; FILES is a list build_release.py writes, so nothing else in the folder is touched.
Unicode true
SetCompressor /SOLID lzma
RequestExecutionLevel user
!include "MUI2.nsh"
!include "${FILES}"

Name "TWIT ${VERSION}"
OutFile "${OUT}"
InstallDir "$LOCALAPPDATA\Programs\TWIT"
InstallDirRegKey HKCU "Software\TDEMarch Studios\TWIT" "InstallDir"
BrandingText "TWIT ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "TWIT"
VIAddVersionKey "CompanyName" "T!DEMarch Studios"
VIAddVersionKey "FileDescription" "TWIT Setup"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "The contributors to TWIT; see LICENSE.md and NOTICE.md"

!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\TWIT"
!define MUI_ICON "..\src\twit\gui\twit.ico"
!define MUI_UNICON "..\src\twit\gui\twit.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\TWIT.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Open TWIT"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${LICENCE}"
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

; Windows won't replace a program that is running
!macro STOP_IF_OPEN UN
Function ${UN}StopIfOpen
  again:
  ClearErrors
  IfFileExists "$INSTDIR\TWIT.exe" 0 done
  FileOpen $0 "$INSTDIR\TWIT.exe" a
  IfErrors open
  FileClose $0
  IfFileExists "$INSTDIR\twit-cli.exe" 0 done
  FileOpen $0 "$INSTDIR\twit-cli.exe" a
  IfErrors open
  FileClose $0
  Goto done
  open:
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "TWIT is open, or an AI client is using it. Close it, then choose Retry." /SD IDCANCEL IDRETRY again
  SetErrorLevel 2
  Quit
  done:
  ClearErrors
FunctionEnd
!macroend
!insertmacro STOP_IF_OPEN ""
!insertmacro STOP_IF_OPEN "un."

Section "TWIT" SecMain
  SectionIn RO
  Call StopIfOpen
  ; an older version in this folder removes its own files first, so none are left behind
  IfFileExists "$INSTDIR\Uninstall TWIT.exe" 0 fresh
  ExecWait '"$INSTDIR\Uninstall TWIT.exe" /S _?=$INSTDIR'
  fresh:
  SetOutPath "$INSTDIR"
  File /r "${DIST}\*.*"
  WriteUninstaller "$INSTDIR\Uninstall TWIT.exe"
  WriteRegStr HKCU "Software\TDEMarch Studios\TWIT" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${UNKEY}" "DisplayName" "TWIT"
  WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNKEY}" "Publisher" "T!DEMarch Studios"
  WriteRegStr HKCU "${UNKEY}" "URLInfoAbout" "https://github.com/KingSav3ge/TWIT-EMT"
  WriteRegStr HKCU "${UNKEY}" "DisplayIcon" "$INSTDIR\TWIT.exe"
  WriteRegStr HKCU "${UNKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\Uninstall TWIT.exe"'
  WriteRegStr HKCU "${UNKEY}" "QuietUninstallString" '"$INSTDIR\Uninstall TWIT.exe" /S'
  WriteRegDWORD HKCU "${UNKEY}" "EstimatedSize" ${SIZE}
  WriteRegDWORD HKCU "${UNKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNKEY}" "NoRepair" 1
  CreateShortcut "$SMPROGRAMS\TWIT.lnk" "$INSTDIR\TWIT.exe"
SectionEnd

Section "Desktop shortcut" SecDesktop
  CreateShortcut "$DESKTOP\TWIT.lnk" "$INSTDIR\TWIT.exe"
SectionEnd

Section "-Icons"
  ; Windows keeps old icons until told that programs changed (SHCNE_ASSOCCHANGED)
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecMain} "TWIT, its command line and its help, with a Start menu shortcut."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesktop} "A shortcut on your desktop."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Section "Uninstall"
  Call un.StopIfOpen
  !insertmacro REMOVE_FILES
  Delete "$INSTDIR\Uninstall TWIT.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\TWIT.lnk"
  Delete "$DESKTOP\TWIT.lnk"
  DeleteRegKey HKCU "${UNKEY}"
  DeleteRegKey HKCU "Software\TDEMarch Studios\TWIT"
  DeleteRegKey /ifempty HKCU "Software\TDEMarch Studios"
SectionEnd
