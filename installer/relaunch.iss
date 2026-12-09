; /RELAUNCH=1 로 조용히 설치(업데이트)하면 설치가 끝난 뒤 앱을 다시 실행한다.
[Code]
function ShouldRelaunch: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:RELAUNCH|0}') = '1');
end;
