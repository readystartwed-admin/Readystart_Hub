; 설치 프로그램 공통 디자인 (Adobe 설치 프로그램처럼 어두운 화면 + 아트워크)
; 사용법: #define Art "nexus" (또는 "hub") 를 정한 뒤 [Setup] 안에서 #include "style.iss"
; Inno Setup 6.7 이상이면 다크 스타일·배경 그림을 쓰고, 이전 버전이면 기본 모양 + 그림만 쓴다.

#if Ver >= EncodeVer(6,7,0)
WizardStyle=modern dark windows11 includetitlebar hidebevels
WizardBackColor=#1b1b1b
WizardBackImageFile={#Art}_back.png
WizardBackImageOpacity=38
WizardImageFile={#Art}_wizard_314.bmp,{#Art}_wizard_785.bmp
WizardSmallImageFile={#Art}_small_55.png,{#Art}_small_138.png
#else
WizardStyle=modern
WizardImageFile={#Art}_wizard_314.bmp,{#Art}_wizard_785.bmp
#endif
WizardImageStretch=yes
WizardSizePercent=135,110
DisableWelcomePage=no
DisableReadyPage=yes
DisableFinishedPage=no
