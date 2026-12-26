!macro NSIS_HOOK_PREUNINSTALL
  ReadRegStr $0 HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "PTL Muninn Cards"
  StrCmp $0 "" doneCards
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "PTL Muninn Cards"
  Sleep 2500
  doneCards:
!macroend
