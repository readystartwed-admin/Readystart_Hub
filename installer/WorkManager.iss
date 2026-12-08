; 업무 통합 관리 - 설치 프로그램 (Inno Setup 6 / 7)
; build.bat 이 자동으로 컴파일합니다:  ISCC /DAppVersion=0.7.0 installer\WorkManager.iss
; 관리자 권한 없이 사용자 폴더(%LOCALAPPDATA%\Programs\WorkManager)에 설치합니다.
; 데이터(DB)는 %LOCALAPPDATA%\WorkManager 에 따로 있어서, 새 버전을 설치하거나 삭제해도 그대로 남습니다.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "업무 통합 관리"
#define AppExe "WorkManager.exe"

[Setup]
AppId={{7C6B9E21-4F3A-4B8E-9D5C-2A1E6F0B3D47}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} v{#AppVersion}
AppPublisher=WorkManager
DefaultDirName={localappdata}\Programs\WorkManager
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=WorkManager_Setup_v{#AppVersion}
SetupIconFile=..\assets\app.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
#if FileExists(CompilerPath + "Languages\Korean.isl")
Name: "ko"; MessagesFile: "compiler:Languages\Korean.isl"
#else
Name: "en"; MessagesFile: "compiler:Default.isl"
#endif

[Tasks]
Name: "desktopicon"; Description: "바탕화면에 바로가기 만들기"; GroupDescription: "바로가기:"

[Files]
Source: "..\dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{#AppName} 실행"; Flags: nowait postinstall skipifsilent
