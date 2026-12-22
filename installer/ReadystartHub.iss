; Readystart Hub - 설치 프로그램 (Inno Setup 6.7 권장)
; GitHub Actions 가 자동으로 컴파일합니다:  ISCC /DAppVersion=1.0.0 installer\ReadystartHub.iss
; 관리자 권한 없이 %LOCALAPPDATA%\Programs\Readystart Hub 에 설치합니다.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "Readystart Hub"
#define AppExe "ReadystartHub.exe"
#define Art "hub"

[Setup]
AppId={{3F1D2C88-6B0A-4E5F-A7C1-8D9E2B4F6A10}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} v{#AppVersion}
AppPublisher=Readystart
VersionInfoVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Readystart Hub
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
UsePreviousAppDir=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=ReadystartHub_Setup_v{#AppVersion}
SetupIconFile=..\assets\hub.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2
SolidCompression=yes
CloseApplications=yes
RestartApplications=no
; 설치가 끝나면 Windows 에 아이콘이 바뀌었다고 알림 (바탕화면 · 작업 표시줄에 예전 로고가 남지 않게)
ChangesAssociations=yes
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
WelcomeLabel1=Readystart Hub 설치
WelcomeLabel2=Readystart Hub v{#AppVersion} 을(를) 설치합니다.%n%nReadystart Hub 계정을 만들고 관리자의 승인을 받으면, 승인된 앱을 Hub 에서 설치하고 바로 실행할 수 있습니다.%n%n'다음'을 눌러 계속하세요.
FinishedHeadingLabel=Readystart Hub 설치 완료
FinishedLabel=Readystart Hub 를 실행해 로그인하면 앱 목록이 나타납니다.

[InstallDelete]
; 예전 이름(Nexus Hub)으로 설치된 실행 파일 · 바로가기 정리
Type: files; Name: "{app}\NexusHub.exe"
Type: files; Name: "{autoprograms}\Nexus Hub.lnk"
Type: files; Name: "{autodesktop}\Nexus Hub.lnk"

[Files]
Source: "..\dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
; 설치 화면 배경 (setup_ui.iss 에서 사용, 설치 폴더에는 복사하지 않음)
Source: "hub_setup_start.bmp"; Flags: dontcopy
Source: "hub_setup_progress.bmp"; Flags: dontcopy

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Check: UiWantDesktop

[Run]
Filename: "{app}\{#AppExe}"; Description: "{#AppName} 실행"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: ShouldRelaunch

#include "relaunch.iss"
#include "closeapp.iss"
#include "setup_ui.iss"
