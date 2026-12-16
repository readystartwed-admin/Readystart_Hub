[Code]
// Readystart Hub 설치 화면 (Creative Cloud 설치 화면 구성)
//  - 창 전체 그라데이션 배경 + 오른쪽 흰 카드 (installer/hub_setup_*.bmp, tools/make_setup_bg.py 로 만듦)
//  - 시작: 왼쪽 로고 / 카드에 안내 · 설치 위치 · 바탕화면 바로가기 · '설치 시작'
//  - 설치 중: 왼쪽에 '설치 중 …  45.5%' 진행 막대와 설명, 오래 걸리면 아래쪽 안내 띠
//  - 완료: 왼쪽 로고 / 카드에 완료 안내 · '완료'
//  - 오른쪽 위 '도움말': 자주 묻는 질문 창
// Inno 기본 화면(페이지 · 버튼)은 창 밖으로 옮겨 두고, 우리 버튼이 Inno 의 '다음' 버튼을 대신 누른다.
// 좌표는 960 x 600 기준 (tools/make_setup_bg.py 와 같은 값). ScaleX/ScaleY 로 화면 배율을 맞춘다.

const
  UI_W = 960;
  UI_H = 600;
  CARD_X = 450;
  CARD_Y = 96;
  CARD_W = 440;
  CARD_H = 432;
  BTN_W = 112;
  BTN_H = 34;
  BRAND_X = 150;
  BRAND_Y = 286;
  BAR_X = 150;
  BAR_Y = 318;
  BAR_W = 220;
  INK = $00222222;
  MUTED = $00505050;
  LINK = $00E67314;
  FAQ_N = 5;
  GWL_EXSTYLE = -20;
  WS_EX_COMPOSITED = $02000000;

var
  UiBack: TBitmapImage;
  UiStartBmp, UiProgBmp: String;
  UiBrandSub, UiTitle, UiHead, UiBody, UiDirLbl, UiDirLink, UiBtn, UiHelp: TLabel;
  UiDesktop, UiRunNow: TNewCheckBox;
  UiProgLbl, UiPctLbl, UiProgInfo: TLabel;
  UiFill: TBitmapImage;
  UiHelpBox: TBitmapImage;
  UiHelpTitle, UiHelpQ, UiHelpA, UiHelpClose: TLabel;
  UiFaq: array[0..4] of TLabel;
  UiFaqA: array[0..4] of String;
  UiNoticeBox: TBitmapImage;
  UiNotice: TLabel;
  UiStartTick: DWORD;
  UiFinished: Boolean;
  UiLastPct: Integer;

function UiGetTickCount: DWORD; external 'GetTickCount@kernel32.dll stdcall';
function UiGetWindowLong(Wnd: HWND; Index: Integer): Longint; external 'GetWindowLongW@user32.dll stdcall';
function UiSetWindowLong(Wnd: HWND; Index: Integer; NewLong: Longint): Longint; external 'SetWindowLongW@user32.dll stdcall';
function UiGetSystemMetrics(Index: Integer): Integer; external 'GetSystemMetrics@user32.dll stdcall';

// 설치 중 화면은 진행률 글자와 막대가 1초에도 여러 번 바뀐다. 투명 글자를 다시 그릴 때마다
// 창이 그 자리를 먼저 흰색으로 지우고 배경 그림을 다시 그려서 숫자 자리가 하얗게 깜빡였다.
// 그동안만 창 전체를 이중 버퍼(WS_EX_COMPOSITED)로 그려 완성된 화면만 보이게 한다.
procedure UiSetComposited(On: Boolean);
var
  Ex: Longint;
begin
  Ex := UiGetWindowLong(WizardForm.Handle, GWL_EXSTYLE);
  if On then
    Ex := Ex or WS_EX_COMPOSITED
  else
    Ex := Ex and not WS_EX_COMPOSITED;
  UiSetWindowLong(WizardForm.Handle, GWL_EXSTYLE, Ex);
end;

function UiLabel(X, Y, W, H: Integer; const S: String; Size: Integer; Bold: Boolean; Color: TColor): TLabel;
begin
  Result := TLabel.Create(WizardForm);
  Result.Parent := WizardForm;
  Result.AutoSize := False;
  Result.WordWrap := True;
  Result.Transparent := True;
  Result.SetBounds(ScaleX(X), ScaleY(Y), ScaleX(W), ScaleY(H));
  Result.Font.Name := 'Malgun Gothic';
  Result.Font.Size := Size;
  if Bold then
    Result.Font.Style := [fsBold];
  Result.Font.Color := Color;
  Result.Caption := S;
end;

// 한 가지 색으로 칠한 사각형 (테두리 색이 Border 와 다르면 1px 테두리)
function UiBox(X, Y, W, H: Integer; Fill, Border: TColor): TBitmapImage;
var
  B: TBitmapImage;
begin
  B := TBitmapImage.Create(WizardForm);
  B.Parent := WizardForm;
  B.SetBounds(ScaleX(X), ScaleY(Y), ScaleX(W), ScaleY(H));
  B.Stretch := False;
  B.Bitmap.Width := B.Width;
  B.Bitmap.Height := B.Height;
  B.Bitmap.Canvas.Brush.Color := Fill;
  B.Bitmap.Canvas.Pen.Color := Border;
  B.Bitmap.Canvas.Rectangle(0, 0, B.Width, B.Height);
  Result := B;
end;

procedure UiClickNext(Sender: TObject);
begin
  // 완료 화면: '바로 실행' 체크를 Inno 의 실행 목록(숨겨진 완료 페이지)에 옮긴 뒤 끝낸다
  if UiFinished and (WizardForm.RunList.Items.Count > 0) then
    WizardForm.RunList.Checked[0] := UiRunNow.Checked;
  WizardForm.NextButton.OnClick(WizardForm.NextButton);
end;

procedure UiRunNowClick(Sender: TObject);
begin
  if UiRunNow.Checked then
    UiBtn.Caption := '지금 실행'
  else
    UiBtn.Caption := '닫기';
end;

procedure UiShowDir;
begin
  UiDirLbl.Caption := '설치 위치:  ' + WizardForm.DirEdit.Text;
end;

procedure UiChangeDir(Sender: TObject);
var
  D: String;
begin
  D := WizardForm.DirEdit.Text;
  if BrowseForFolder('Readystart Hub 를 설치할 폴더를 고르세요.', D, True) then
  begin
    // 고른 폴더 안에 'Readystart Hub' 폴더를 만들어 설치 (다른 파일과 섞이지 않게)
    if CompareText(ExtractFileName(RemoveBackslashUnlessRoot(D)), 'Readystart Hub') <> 0 then
      D := AddBackslash(D) + 'Readystart Hub';
    WizardForm.DirEdit.Text := D;
    UiShowDir;
  end;
end;

// 이미 설치된 Hub 를 다른 폴더로 옮겨 설치했으면, 예전 폴더의 프로그램 파일만 지우고 빈 폴더면 폴더도 지운다.
// (설정 · 로그인 정보는 설치 폴더가 아니라 사용자 설정에 있으므로 그대로 남는다. 조용한 자동 업데이트는 늘 예전 위치 그대로.)
<event('CurStepChanged')>
procedure UiMoveCurStepChanged(CurStep: TSetupStep);
var
  Old, New: String;
begin
  if CurStep <> ssPostInstall then Exit;
  Old := RemoveBackslashUnlessRoot(WizardForm.PrevAppDir);
  New := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
  if (Old = '') or (CompareText(Old, New) = 0) or not DirExists(Old) then Exit;
  DeleteFile(Old + '\ReadystartHub.exe');
  DeleteFile(Old + '\NexusHub.exe');
  DeleteFile(Old + '\unins000.exe');
  DeleteFile(Old + '\unins000.dat');
  DeleteFile(Old + '\unins000.msg');
  RemoveDir(Old);
end;

function UiWantDesktop: Boolean;
begin
  Result := (not WizardSilent) and (UiDesktop <> nil) and UiDesktop.Checked;
end;

procedure UiHelpShow(Visible: Boolean);
var
  I: Integer;
begin
  UiHelpBox.Visible := Visible;
  UiHelpTitle.Visible := Visible;
  UiHelpQ.Visible := Visible;
  UiHelpA.Visible := Visible;
  UiHelpClose.Visible := Visible;
  for I := 0 to FAQ_N - 1 do
    UiFaq[I].Visible := Visible;
end;

procedure UiFaqSelect(N: Integer);
var
  I: Integer;
begin
  for I := 0 to FAQ_N - 1 do
    if I = N then
      UiFaq[I].Font.Style := [fsBold, fsUnderline]
    else
      UiFaq[I].Font.Style := [];
  UiHelpQ.Caption := UiFaq[N].Caption;
  UiHelpA.Caption := UiFaqA[N];
end;

procedure UiFaqClick(Sender: TObject);
begin
  UiFaqSelect(TLabel(Sender).Tag);
end;

procedure UiHelpClick(Sender: TObject);
begin
  UiHelpShow(not UiHelpBox.Visible);
end;

procedure UiHelpCloseClick(Sender: TObject);
begin
  UiHelpShow(False);
end;

procedure UiMode(const Mode: String);
var
  Start, Prog: Boolean;
begin
  Start := (Mode = 'start') or (Mode = 'done');
  Prog := Mode = 'progress';
  UiSetComposited(Prog);
  if Prog then
    UiBack.Bitmap.LoadFromFile(UiProgBmp)
  else
    UiBack.Bitmap.LoadFromFile(UiStartBmp);
  UiBrandSub.Visible := Start;
  UiBtn.Visible := Start;
  UiDirLbl.Visible := Mode = 'start';
  UiDirLink.Visible := Mode = 'start';
  UiDesktop.Visible := Mode = 'start';
  UiRunNow.Visible := Mode = 'done';
  UiProgLbl.Visible := Prog;
  UiPctLbl.Visible := Prog;
  UiProgInfo.Visible := Prog;
  UiFill.Visible := Prog;
  UiNoticeBox.Visible := False;
  UiNotice.Visible := False;
  if Mode = 'start' then
  begin
    UiTitle.Caption := 'Readystart Hub 설치';
    UiHead.Caption := '데스크탑 앱 사용';
    UiBody.Caption := 'Readystart Hub 데스크탑 앱으로 Readystart 앱을 설치하고, 항상 최신 상태로 유지하고, ' +
      '바로 실행할 수 있습니다.' + #13#10#13#10 +
      'Readystart Hub 계정을 만들고 관리자의 승인을 받으면, 승인된 앱을 Hub 에서 설치하고 사용할 수 있습니다.';
    UiBtn.Caption := '설치 시작';
    UiShowDir;
  end
  else if Prog then
  begin
    UiTitle.Caption := 'Readystart Hub 설치 중';
    UiHead.Caption := '';
    UiBody.Top := ScaleY(CARD_Y + 84);
    UiBody.Caption := 'Readystart Hub 데스크탑 앱 설치가 곧 완료됩니다. 설치가 끝나면 로그인하여 앱을 설치하고 ' +
      '관리할 수 있으며, 환경 설정에서 모양과 업데이트 방식을 바꿀 수 있습니다.';
    UiPctLbl.Caption := '0.0%';
    UiLastPct := 0;
    UiFill.Width := 0;
    UiStartTick := UiGetTickCount;
  end
  else
  begin
    UiBody.Top := ScaleY(CARD_Y + 110);
    UiTitle.Caption := 'Readystart Hub 설치 완료';
    UiHead.Caption := '설치가 끝났습니다';
    UiBody.Caption := '지금 실행을 누르면 Readystart Hub 가 바로 시작됩니다. 가입된 계정으로 로그인하면 사용할 수 있는 앱 목록이 나타납니다.' + #13#10#13#10 +
      '앱을 업데이트하거나 다시 설치해도 작업 데이터는 그대로 유지됩니다.';
    UiRunNowClick(nil);
  end;
end;

<event('InitializeWizard')>
procedure UiInitializeWizard;
var
  I: Integer;
begin
  ExtractTemporaryFile('hub_setup_start.bmp');
  ExtractTemporaryFile('hub_setup_progress.bmp');
  UiStartBmp := ExpandConstant('{tmp}\hub_setup_start.bmp');
  UiProgBmp := ExpandConstant('{tmp}\hub_setup_progress.bmp');

  WizardForm.ClientWidth := ScaleX(UI_W);
  WizardForm.ClientHeight := ScaleY(UI_H);
  WizardForm.Left := (UiGetSystemMetrics(0) - WizardForm.Width) div 2;    // 주 모니터 가운데
  WizardForm.Top := (UiGetSystemMetrics(1) - WizardForm.Height) div 2;
  // Inno 기본 화면과 버튼은 창 밖으로 (숨기면 포커스 오류가 날 수 있어 옮기기만 한다)
  WizardForm.OuterNotebook.Left := ScaleX(UI_W) + 200;
  WizardForm.Bevel.Visible := False;
  WizardForm.NextButton.Left := ScaleX(UI_W) + 200;
  WizardForm.BackButton.Left := ScaleX(UI_W) + 200;
  WizardForm.CancelButton.Left := ScaleX(UI_W) + 200;

  UiBack := TBitmapImage.Create(WizardForm);
  UiBack.Parent := WizardForm;
  UiBack.SetBounds(0, 0, WizardForm.ClientWidth, WizardForm.ClientHeight);
  UiBack.Stretch := True;
  UiBack.Bitmap.LoadFromFile(UiStartBmp);

  // 왼쪽
  UiBrandSub := UiLabel(BRAND_X, BRAND_Y + 40, 260, 22, 'Readystart Hub 설치', 10, False, clWhite);
  UiProgLbl := UiLabel(BAR_X, BAR_Y - 28, 150, 22, '설치 중 …', 11, False, clWhite);
  UiPctLbl := UiLabel(BAR_X + BAR_W - 70, BAR_Y - 26, 70, 22, '0.0%', 10, False, clWhite);
  UiPctLbl.Alignment := taRightJustify;
  UiFill := UiBox(BAR_X, BAR_Y, BAR_W, 5, clWhite, clWhite);
  UiProgInfo := UiLabel(BAR_X - 20, BAR_Y + 16, BAR_W + 40, 44,
    '앱을 관리하기 위한 Readystart Hub 데스크탑 앱을 설치 중입니다.', 9, False, clWhite);
  UiProgInfo.Alignment := taCenter;

  // 카드
  UiTitle := UiLabel(CARD_X + 32, CARD_Y + 30, CARD_W - 64, 26, '', 12, True, INK);
  UiHead := UiLabel(CARD_X + 32, CARD_Y + 84, CARD_W - 64, 24, '', 10, True, INK);
  UiBody := UiLabel(CARD_X + 32, CARD_Y + 110, CARD_W - 64, 170, '', 10, False, INK);
  UiDirLbl := UiLabel(CARD_X + 32, CARD_Y + 286, CARD_W - 64, 40, '', 9, False, MUTED);
  UiDirLink := UiLabel(CARD_X + 32, CARD_Y + 326, 120, 20, '설치 위치 변경', 9, False, LINK);
  UiDirLink.Font.Style := [fsUnderline];
  UiDirLink.Cursor := crHand;
  UiDirLink.OnClick := @UiChangeDir;
  UiDesktop := TNewCheckBox.Create(WizardForm);
  UiDesktop.Parent := WizardForm;
  UiDesktop.SetBounds(ScaleX(CARD_X + 32), ScaleY(CARD_Y + CARD_H - 62), ScaleX(240), ScaleY(22));
  UiDesktop.Caption := '바탕화면에 바로가기 만들기';
  UiDesktop.Color := clWhite;
  UiDesktop.Font.Name := 'Malgun Gothic';
  UiDesktop.Font.Size := 9;
  UiDesktop.Font.Color := INK;
  UiDesktop.Checked := True;
  UiRunNow := TNewCheckBox.Create(WizardForm);
  UiRunNow.Parent := WizardForm;
  UiRunNow.SetBounds(ScaleX(CARD_X + 32), ScaleY(CARD_Y + CARD_H - 62), ScaleX(240), ScaleY(22));
  UiRunNow.Caption := 'Readystart Hub 바로 실행';
  UiRunNow.Color := clWhite;
  UiRunNow.Font.Name := 'Malgun Gothic';
  UiRunNow.Font.Size := 9;
  UiRunNow.Font.Color := INK;
  UiRunNow.Checked := True;
  UiRunNow.Visible := False;
  UiRunNow.OnClick := @UiRunNowClick;
  UiBtn := UiLabel(CARD_X + CARD_W - 32 - BTN_W, CARD_Y + CARD_H - 32 - BTN_H + 7, BTN_W, BTN_H - 8, '', 10, True,
    clWhite);
  UiBtn.Alignment := taCenter;
  UiBtn.Cursor := crHand;
  UiBtn.OnClick := @UiClickNext;

  // 오른쪽 위 도움말 (흰 ? 원은 배경 그림에 있음)
  UiHelp := UiLabel(856, 23, 70, 24, '도움말', 11, True, clWhite);
  UiHelp.Cursor := crHand;
  UiHelp.OnClick := @UiHelpClick;
  UiHelpBox := UiBox(330, 56, 600, 300, clWhite, $00CCCCCC);
  UiHelpBox.Bitmap.Canvas.Pen.Color := $00E0E0E0;
  UiHelpBox.Bitmap.Canvas.MoveTo(ScaleX(300), ScaleY(18));
  UiHelpBox.Bitmap.Canvas.LineTo(ScaleX(300), ScaleY(282));
  UiHelpQ := UiLabel(352, 78, 260, 44, '', 10, True, INK);
  UiHelpA := UiLabel(352, 124, 260, 220, '', 9, False, MUTED);
  UiHelpTitle := UiLabel(650, 78, 250, 22, '무엇을 도와 드릴까요?', 10, True, INK);
  UiHelpClose := UiLabel(900, 66, 24, 22, '✕', 10, False, MUTED);
  UiHelpClose.Cursor := crHand;
  UiHelpClose.OnClick := @UiHelpCloseClick;
  UiFaqA[0] := 'Readystart Hub는 Readystart에서 개발한 앱을 한곳에서 설치하고, 항상 최신 버전으로 유지하며 바로 실행할 수 있는 데스크톱 앱입니다.';
  UiFaqA[1] := 'Readystart Hub 계정은 가입 신청 후 관리자 승인을 거쳐 사용할 수 있습니다. 비밀번호는 Hub 앱 오른쪽 상단에서 변경할 수 있습니다.';
  UiFaqA[2] := '설치가 끝나면 Readystart Hub 의 ''앱'' 화면에서 언제든 앱을 설치 · 업데이트 · 제거할 수 있습니다.';
  UiFaqA[3] := '네. 다른 컴퓨터에 Readystart Hub 를 설치하고 같은 계정으로 로그인하면 승인된 앱을 설치할 수 있습니다.';
  UiFaqA[4] := '관리자 권한 없이 내 사용자 폴더(AppData\Local\Programs)에 설치됩니다. 설치 위치는 설치 화면의 ''설치 위치 변경''에서 바꿀 수 있습니다.';
  for I := 0 to FAQ_N - 1 do
  begin
    UiFaq[I] := UiLabel(650, 108 + I * 44, 260, 40, '', 9, False, INK);
    UiFaq[I].Tag := I;
    UiFaq[I].Cursor := crHand;
    UiFaq[I].OnClick := @UiFaqClick;
  end;
  UiFaq[0].Caption := 'Readystart Hub 는 무엇입니까?';
  UiFaq[1].Caption := '내 계정에 대해 질문이 있습니다.';
  UiFaq[2].Caption := '나중에 내 앱을 어디에서 다운로드할 수 있습니까?';
  UiFaq[3].Caption := '두 번째 컴퓨터에 설치하는 방법은 무엇입니까?';
  UiFaq[4].Caption := '관리자 권한이 필요합니까?';
  UiFaqSelect(0);
  UiHelpShow(False);

  // 오래 걸릴 때 아래쪽 안내 띠
  UiNoticeBox := UiBox(250, 548, 460, 44, $00E67314, $00E67314);
  UiNotice := UiLabel(270, 552, 420, 38,
    'Readystart Hub 를 설치하는 데 평소보다 시간이 오래 걸리고 있습니다. 기다리지 않고 다시 시작하면 설치 진행 상황이 사라집니다.',
    9, True, clWhite);

  UiMode('start');
end;

<event('CurPageChanged')>
procedure UiCurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpPreparing) or (CurPageID = wpInstalling) then
    UiMode('progress')
  else if CurPageID = wpFinished then
  begin
    UiFinished := True;
    UiMode('done');
  end
  else if not UiFinished then
    UiMode('start');
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  // 설치 위치 · 바로가기는 첫 화면 카드에서 고른다
  Result := (PageID = wpSelectDir) or (PageID = wpSelectTasks) or (PageID = wpSelectProgramGroup);
end;

procedure CurInstallProgressChanged(CurProgress, MaxProgress: Integer);
var
  P: Integer;
begin
  if (UiPctLbl = nil) or (MaxProgress <= 0) then
    Exit;
  P := (CurProgress * 1000) div MaxProgress;   // 0.1% 단위
  if P <> UiLastPct then                        // 값이 바뀔 때만 다시 그린다
  begin
    UiLastPct := P;
    UiPctLbl.Caption := IntToStr(P div 10) + '.' + IntToStr(P mod 10) + '%';
    UiFill.Width := ScaleX(BAR_W) * P div 1000;
  end;
  if (P < 900) and (UiGetTickCount - UiStartTick > 20000) then
  begin
    UiNoticeBox.Visible := True;
    UiNotice.Visible := True;
  end;
end;
