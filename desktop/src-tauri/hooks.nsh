; The Python watcher must exit before its runtime can be replaced. Restore
; the user's choice on upgrade, including the uninstall-then-install path.
!define CARDS_RUN "Software\Microsoft\Windows\CurrentVersion\Run"
!define CARDS_NAME "PTL Muninn Cards"
!define CARDS_PREFS "Software\PTL Muninn\Installer"

!macro StopCards
  ReadRegStr $0 HKCU "${CARDS_RUN}" "${CARDS_NAME}"
  ${If} $0 != ""
    WriteRegStr HKCU "${CARDS_PREFS}" "RestoreCards" "$INSTDIR"
    DeleteRegValue HKCU "${CARDS_RUN}" "${CARDS_NAME}"
    Sleep 2500
  ${EndIf}
!macroend

!macro NSIS_HOOK_PREINSTALL
  !insertmacro StopCards
!macroend

!macro NSIS_HOOK_POSTINSTALL
  ReadRegStr $0 HKCU "${CARDS_PREFS}" "RestoreCards"
  ${If} $0 == "$INSTDIR"
    ExecWait '"$INSTDIR\python\python.exe" -I -B "$INSTDIR\windows.py" enable'
  ${EndIf}
  DeleteRegValue HKCU "${CARDS_PREFS}" "RestoreCards"
  DeleteRegKey /ifempty HKCU "${CARDS_PREFS}"
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro StopCards
  ${If} $UpdateMode != 1
    DeleteRegValue HKCU "${CARDS_PREFS}" "RestoreCards"
    DeleteRegKey /ifempty HKCU "${CARDS_PREFS}"
  ${EndIf}
!macroend
