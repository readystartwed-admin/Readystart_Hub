[Code]
// 왼쪽 세로 그림(시작·완료 화면)을 포스터 비율(3:4)로 넓혀서 그림 전체가 잘리지 않고 보이게 한다.
// 넓어진 만큼 오른쪽 글자들을 옆으로 민다.
procedure ArtShift(C: TControl; D: Integer);
begin
  C.Left := C.Left + D;
  C.Width := C.Width - D;
end;

<event('InitializeWizard')>
procedure ArtFitInitializeWizard;
var
  D: Integer;
begin
  D := Round(WizardForm.WizardBitmapImage.Height * 0.75) - WizardForm.WizardBitmapImage.Width;
  if D > 0 then
  begin
    WizardForm.WizardBitmapImage.Width := WizardForm.WizardBitmapImage.Width + D;
    ArtShift(WizardForm.WelcomeLabel1, D);
    ArtShift(WizardForm.WelcomeLabel2, D);
  end;
  D := Round(WizardForm.WizardBitmapImage2.Height * 0.75) - WizardForm.WizardBitmapImage2.Width;
  if D > 0 then
  begin
    WizardForm.WizardBitmapImage2.Width := WizardForm.WizardBitmapImage2.Width + D;
    ArtShift(WizardForm.FinishedHeadingLabel, D);
    ArtShift(WizardForm.FinishedLabel, D);
    ArtShift(WizardForm.RunList, D);
    ArtShift(WizardForm.YesRadio, D);
    ArtShift(WizardForm.NoRadio, D);
  end;
end;
