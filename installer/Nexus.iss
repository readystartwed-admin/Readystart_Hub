; Nexus - 설치 프로그램 (Inno Setup 6.7 권장)
; build.bat / GitHub Actions 가 자동으로 컴파일합니다:  ISCC /DAppVersion=0.10.0 installer\Nexus.iss
; 관리자 권한 없이 사용자 폴더(%LOCALAPPDATA%\Programs\Nexus)에 설치합니다.
; 데이터(DB)는 %LOCALAPPDATA%\WorkManager 에 따로 있어서, 새 버전을 설치하거나 삭제해도 그대로 남습니다.
; Readystart Hub 는 이 설치 파일을 /VERYSILENT 로 실행해서 설치/업데이트합니다.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "Nexus"
#define AppExe "Nexus.exe"
#define Art "nexus"

[Setup]
AppId={{7C6B9E21-4F3A-4B8E-9D5C-2A1E6F0B3D47}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} v{#AppVersion}
AppPublisher=Nexus
VersionInfoVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Nexus
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
UsePreviousAppDir=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Nexus_Setup_v{#AppVersion}
SetupIconFile=..\assets\app.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2
SolidCompression=yes
CloseApplications=yes
RestartApplications=no
#include "style.iss"

[Languages]
#if FileExists(CompilerPath + "Languages\Korean.isl")
Name: "ko"; MessagesFile: "compiler:Languages\Korean.isl"
#else
Name: "en"; MessagesFile: "compiler:Default.isl"
#endif

[Messages]
WizardSelectDir=설치 위치
SelectDirDesc={#AppName} 을(를) 어디에 설치할까요?
SelectDirLabel3={#AppName} 을(를) 아래 폴더에 설치합니다. 바꾸려면 '찾아보기'를 누르세요.
WizardSelectTasks=바로가기
SelectTasksDesc=바탕화면에 바로가기를 만들까요?
SelectTasksLabel2=바탕화면에 {#AppName} 바로가기를 만들려면 체크한 채로 '다음'을 누르세요.
WelcomeLabel1=Nexus 설치
WelcomeLabel2=모든 업무 데이터의 중심지, Nexus v{#AppVersion} 을(를) 설치합니다.%n%n기존 BOM 데이터와 설정은 그대로 유지됩니다.%n%n'다음'을 눌러 계속하세요.
FinishedHeadingLabel=Nexus 설치 완료
FinishedLabel=Nexus 를 사용할 준비가 되었습니다.%n%n앞으로의 업데이트는 Readystart Hub 또는 Nexus 안의 업데이트 알림으로 받을 수 있습니다.

[Tasks]
Name: "desktopicon"; Description: "바탕화면에 바로가기 만들기"; GroupDescription: "바로가기:"

[InstallDelete]
; 예전 이름(업무 통합 관리 / WorkManager.exe)으로 설치된 파일·바로가기 정리
Type: files; Name: "{app}\WorkManager.exe"
Type: files; Name: "{autoprograms}\업무 통합 관리.lnk"
Type: files; Name: "{autodesktop}\업무 통합 관리.lnk"

[Files]
Source: "..\dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{#AppName} 실행"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: ShouldRelaunch

#include "relaunch.iss"
#include "closeapp.iss"
#include "artfit.iss"
