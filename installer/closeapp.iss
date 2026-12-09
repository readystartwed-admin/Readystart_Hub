[Code]
// 업데이트 전에 실행 중인 앱을 닫는다.
// (PyInstaller 로 만든 exe 는 프로세스가 둘이라 Windows 자동 닫기 후에도 파일이 잠겨 있을 수 있음 → 코드 5 로 실패하던 문제)
// /T 는 쓰지 않는다: 앱이 직접 실행한 이 설치 프로그램까지 같이 꺼지면 안 되므로.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  RC, I: Integer;
  F: String;
begin
  Result := '';
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM {#AppExe}', '', SW_HIDE, ewWaitUntilTerminated, RC);
  // 예전 이름(Nexus Hub 1.0.x)에서 업데이트할 때 그 실행 파일도 닫는다 (그래야 지우고 새 이름으로 설치됨)
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM NexusHub.exe', '', SW_HIDE, ewWaitUntilTerminated, RC);
  F := ExpandConstant('{app}\{#AppExe}');
  for I := 1 to 30 do
  begin
    if not FileExists(F) then
      Break;
    if RenameFile(F, F + '.old') then
    begin
      RenameFile(F + '.old', F);
      Break;
    end;
    Sleep(500);
  end;
end;

function InitializeUninstall(): Boolean;
var
  RC: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM {#AppExe}', '', SW_HIDE, ewWaitUntilTerminated, RC);
  Sleep(800);
  Result := True;
end;
