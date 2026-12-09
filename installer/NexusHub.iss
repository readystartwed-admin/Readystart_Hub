; Nexus Hub - 설치 프로그램 (Inno Setup 6.7 권장)
; GitHub Actions 가 자동으로 컴파일합니다:  ISCC /DAppVersion=1.0.0 installer\NexusHub.iss
; 관리자 권한 없이 %LOCALAPPDATA%\Programs\Nexus Hub 에 설치합니다.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "Nexus Hub"
#define AppExe "NexusHub.exe"
#define Art "hub"

[Setup]
AppId={{3F1D2C88-6B0A-4E5F-A7C1-8D9E2B4F6A10}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} v{#AppVersion}
AppPublisher=Nexus
VersionInfoVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Nexus Hub
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=NexusHub_Setup_v{#AppVersion}
SetupIconFile=..\assets\hub.ico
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
WelcomeLabel1=Nexus Hub 설치
WelcomeLabel2=Nexus Hub v{#AppVersion} 을(를) 설치합니다.%n%nNexus Hub 에서 Nexus 계정으로 로그인한 뒤 Nexus 앱을 설치하고, 업데이트하고, 실행할 수 있습니다.%n%n'다음'을 눌러 계속하세요.
FinishedHeadingLabel=Nexus Hub 설치 완료
FinishedLabel=Nexus Hub 를 실행해 로그인하면 앱 목록이 나타납니다.

[Tasks]
Name: "desktopicon"; Description: "바탕화면에 바로가기 만들기"; GroupDescription: "바로가기:"

[Files]
Source: "..\dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{#AppName} 실행"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: ShouldRelaunch

#include "relaunch.iss"
