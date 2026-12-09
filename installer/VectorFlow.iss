; VectorFlow - 설치 프로그램 (Inno Setup 6.7 권장)
; build.bat / GitHub Actions 가 자동으로 컴파일합니다:  ISCC /DAppVersion=0.1.0 installer\VectorFlow.iss
; 관리자 권한 없이 사용자 폴더(%LOCALAPPDATA%\Programs\VectorFlow)에 설치합니다.
; PyInstaller 폴더 빌드(dist\VectorFlow\) 전체를 설치합니다. 사용자 재질 · 예제는 %APPDATA%\Readystart\VectorFlow 에 따로 있어서 그대로 남습니다.
; Readystart Hub 는 이 설치 파일을 /VERYSILENT 로 실행해서 설치/업데이트합니다.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "VectorFlow"
#define AppExe "VectorFlow.exe"
#define Art "vectorflow"

[Setup]
AppId={{9A4E7C12-5B3D-4F81-A6E2-7C0D9B1F3E58}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} v{#AppVersion}
AppPublisher=Readystart
VersionInfoVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\VectorFlow
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
UsePreviousAppDir=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=VectorFlow_Setup_v{#AppVersion}
SetupIconFile=..\assets\vectorflow.ico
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
WelcomeLabel1=VectorFlow 설치
WelcomeLabel2=힘과 흐름을 한눈에 보는 해석, VectorFlow v{#AppVersion} 을(를) 설치합니다.%n%n내 재질과 설정은 그대로 유지됩니다.%n%n'다음'을 눌러 계속하세요.
FinishedHeadingLabel=VectorFlow 설치 완료
FinishedLabel=VectorFlow 를 사용할 준비가 되었습니다.%n%n앞으로의 업데이트는 Readystart Hub 에서 받을 수 있습니다.

[Tasks]
Name: "desktopicon"; Description: "바탕화면에 바로가기 만들기"; GroupDescription: "바로가기:"

[InstallDelete]
; 이전 버전의 라이브러리 폴더를 지우고 새로 설치 (남은 옛 파일이 섞이지 않게)
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\VectorFlow\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{#AppName} 실행"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: ShouldRelaunch

#include "relaunch.iss"
#include "closeapp.iss"
#include "artfit.iss"
