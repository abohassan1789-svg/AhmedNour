; ============================================================================
;  مثبّت برنامج A-H CODE (برنامج المقاولات) — Inno Setup 6
;  ملف جديد خالص (لا يعتمد على أيّ مثبّت سابق لأيّ برنامج آخر).
;
;  البناء:  python tools/build_installer.py   (يبني ملف exe ثم يصدر release\AH-CODE-Setup-<الإصدار>.exe)
;
;  ما يفعله المثبّت:
;   * ينسخ البرنامج بكلّ مكتبّاته ومحرّك الطباعة (حزمة PyInstaller) — فلا يحتاج الجهاز إلى بايثون ولا إلى أيّ تثبيت يدويّ؛
;   * يسأل عن اتصال قاعدة البيانات (القيم الافتراضية: localhost · 5432 · AHNDB · postgres) ويحفظه مشفَّرًا بـDPAPI
;     في %ProgramData%\AHN_Contracting\connection.json — **من إدخال من يثبّت، لا من ملفّ داخل المثبّت**؛
;   * على الجهاز الرئيسي (localhost): إن كان الخادم يعمل والقاعدة غير موجودة أنشأها؛ وتُنفَّذ سكريبتات الهيكل
;     تلقائيًّا عند أوّل فتح للبرنامج؛
;   * على أجهزة الشبكة: يُكتب عنوان الجهاز الرئيسي فقط (ولا يُنشأ شيء على الخادم البعيد)؛
;   * اختصار سطح المكتب «A-H CODE» بالأيقونة المختارة، واختصار قائمة ابدأ، وإزالة التثبيت؛
;   * ولا يضمّ PostgreSQL ولا أيّ بيانات ولا ملف أكسس ولا كلمة مرور.
;
;  التثبيت الصامت (اختياري):
;   AH-CODE-Setup-1.0.0.exe /VERYSILENT /DBHOST=192.168.1.10 /DBPORT=5432 /DBNAME=AHNDB /DBUSER=postgres /DBPASSWORD=...
;  وإعادة سؤال الاتصال فوق تثبيت قديم (يتخطّاه المثبّت افتراضيًّا ليُبقي الإعداد):  AH-CODE-Setup-1.0.0.exe /RECONFIGURE=1
; ============================================================================

#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#define MyAppName      "A-H CODE"
#define MyAppExeName   "AH-CODE.exe"
#define MyDataDirName  "AHN_Contracting"
#define MyBuildDir     "..\build\exe\dist\AH-CODE"

[Setup]
AppId={{8F4B2C1E-6A3D-4D7B-9E15-AC0DE0A1B2C3}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=A-H CODE
VersionInfoVersion={#MyAppVersion}
VersionInfoProductName={#MyAppName}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\release
OutputBaseFilename=AH-CODE-Setup-{#MyAppVersion}
SetupIconFile=..\app\assets\app_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/normal
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=commandline
WizardStyle=modern
WizardSizePercent=105,135
CloseApplications=yes
RestartApplications=no
ShowLanguageDialog=no

[Languages]
Name: "arabic"; MessagesFile: "compiler:Languages\Arabic.isl"

[CustomMessages]
arabic.DbTitle=اتصال قاعدة البيانات
arabic.DbDesc=PostgreSQL الذي يستخدمه البرنامج
arabic.DbNote=على الجهاز الرئيسي (الذي عليه PostgreSQL) اترك العنوان localhost.%nعلى أجهزة الشبكة اكتب عنوان IP للجهاز الرئيسي.%nتُحفظ القيم (وكلمة المرور مشفّرة) ويمكن تعديلها لاحقًا من شاشة إعداد الاتصال في البرنامج.
arabic.DbHost=عنوان الخادم (IP / اسم الجهاز):
arabic.DbPort=المنفذ (Port):
arabic.DbName=اسم قاعدة البيانات:
arabic.DbUser=اسم المستخدم:
arabic.DbPassword=كلمة المرور:
arabic.TaskFirewall=فتح المنفذ في جدار حماية ويندوز (للجهاز الرئيسي الذي ستتصل به أجهزة الشبكة)
arabic.GroupNetwork=تهيئة الشبكة:
arabic.ErrHost=اكتب عنوان الخادم.
arabic.ErrPort=يجب أن يكون المنفذ رقمًا بين 1 و65535.
arabic.ErrDb=اكتب اسم قاعدة البيانات.
arabic.ErrUser=اكتب اسم المستخدم.
arabic.AskEmptyPassword=كلمة المرور فارغة، وعادةً يرفض PostgreSQL الاتصال بدونها.%n%nهل تريد المتابعة بدون كلمة مرور؟
arabic.ConnOk=تمّ الاتصال بقاعدة البيانات «%1» بنجاح.
arabic.ConnCreated=أُنشئت قاعدة البيانات «%1» على هذا الجهاز وتمّ الاتصال بها بنجاح.
arabic.ConnUnreachable=لم يتمكّن المثبّت من الوصول إلى الخادم %1:%2.%n%nتمّ تثبيت البرنامج وحفظ الإعدادات. تأكّد أنّ PostgreSQL يعمل (وعلى أجهزة الشبكة: أنّ العنوان صحيح والمنفذ مفتوح)، وإلا فستظهر شاشة إعداد الاتصال عند فتح البرنامج لتعديلها.
arabic.ConnAuth=بيانات الدخول إلى قاعدة البيانات غير صحيحة (اسم المستخدم أو كلمة المرور).%n%nتمّ تثبيت البرنامج. ستظهر شاشة إعداد الاتصال عند فتحه لتصحيح البيانات.
arabic.ConnMissing=الخادم يعمل لكنّ قاعدة البيانات «%1» غير موجودة عليه.%n%nتمّ تثبيت البرنامج. أنشئ القاعدة على الجهاز الرئيسي أو صحّح الاسم من شاشة إعداد الاتصال عند فتح البرنامج.
arabic.ConnOther=تعذّر التحقّق من الاتصال بقاعدة البيانات.%n%nتمّ تثبيت البرنامج. ستظهر شاشة إعداد الاتصال عند فتحه.
arabic.ConnSaveFailed=تمّ تثبيت البرنامج لكن تعذّر حفظ ملف الاتصال. ستظهر شاشة إعداد الاتصال عند فتح البرنامج.
arabic.ReadyDb=اتصال قاعدة البيانات:
arabic.ReadyDbKeep=سيُبقى إعداد الاتصال الحالي في هذا الجهاز دون تغيير.
arabic.AskRemoveConfig=هل تريد حذف إعدادات الاتصال المحفوظة أيضًا؟%n%n(ببيانات القاعدة نفسها لا يحدث أيّ شيء — هي على الخادم).
arabic.LaunchApp=تشغيل البرنامج الآن

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "firewall"; Description: "{cm:TaskFirewall}"; GroupDescription: "{cm:GroupNetwork}"; Flags: unchecked

[Dirs]
; مجلّد ملف الاتصال العامّ للجهاز: يكتب فيه أيّ مستخدم (حتى يحفظ تعديل الاتصال من شاشة الإعداد دون صلاحيات مدير)
Name: "{commonappdata}\{#MyDataDirName}"; Permissions: users-modify

[Files]
Source: "{#MyBuildDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "README_AR.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\_internal\app\assets\app_icon_desktop.ico"; Tasks: desktopicon
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\_internal\app\assets\app_icon_desktop.ico"
Name: "{group}\دليل التشغيل"; Filename: "{app}\README_AR.txt"
Name: "{group}\إزالة {#MyAppName}"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchApp}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""A-H CODE PostgreSQL"""; Flags: runhidden; RunOnceId: "DelFirewallRule"

[Code]
var
  DbPage: TInputQueryWizardPage;
  ExistingConfig: Boolean;

function ConfigFile: String;
begin
  Result := ExpandConstant('{commonappdata}\{#MyDataDirName}\connection.json');
end;

{ هل طُلب إعداد الاتصال صراحةً: بقيمة من سطر الأوامر (تثبيت صامت)، أو بـ /RECONFIGURE=1 لإعادة السؤال فوق تثبيت قديم؟ }
function HasCmdDb: Boolean;
begin
  Result := (ExpandConstant('{param:DBHOST|}') <> '') or (ExpandConstant('{param:RECONFIGURE|}') <> '');
end;

procedure InitializeWizard;
begin
  ExistingConfig := FileExists(ConfigFile);
  DbPage := CreateInputQueryPage(wpSelectTasks, CustomMessage('DbTitle'), CustomMessage('DbDesc'), CustomMessage('DbNote'));
  DbPage.Add(CustomMessage('DbHost'), False);
  DbPage.Add(CustomMessage('DbPort'), False);
  DbPage.Add(CustomMessage('DbName'), False);
  DbPage.Add(CustomMessage('DbUser'), False);
  DbPage.Add(CustomMessage('DbPassword'), True);
  DbPage.Values[0] := ExpandConstant('{param:DBHOST|localhost}');
  DbPage.Values[1] := ExpandConstant('{param:DBPORT|5432}');
  DbPage.Values[2] := ExpandConstant('{param:DBNAME|AHNDB}');
  DbPage.Values[3] := ExpandConstant('{param:DBUSER|postgres}');
  DbPage.Values[4] := ExpandConstant('{param:DBPASSWORD|}');
end;

{ عند الترقية فوق تثبيت سابق: لا نسأل مرّة أخرى ولا نمسّ ملف الاتصال الموجود }
function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (PageID = DbPage.ID) and ExistingConfig and (not HasCmdDb);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Port: Integer;
begin
  Result := True;
  if CurPageID = DbPage.ID then
  begin
    Port := StrToIntDef(Trim(DbPage.Values[1]), 0);
    if Trim(DbPage.Values[0]) = '' then
    begin
      MsgBox(CustomMessage('ErrHost'), mbError, MB_OK);
      Result := False;
    end
    else if (Port < 1) or (Port > 65535) then
    begin
      MsgBox(CustomMessage('ErrPort'), mbError, MB_OK);
      Result := False;
    end
    else if Trim(DbPage.Values[2]) = '' then
    begin
      MsgBox(CustomMessage('ErrDb'), mbError, MB_OK);
      Result := False;
    end
    else if Trim(DbPage.Values[3]) = '' then
    begin
      MsgBox(CustomMessage('ErrUser'), mbError, MB_OK);
      Result := False;
    end
    else if DbPage.Values[4] = '' then
      Result := SuppressibleMsgBox(CustomMessage('AskEmptyPassword'), mbConfirmation, MB_YESNO, IDYES) = IDYES;
  end;
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := MemoDirInfo + NewLine + NewLine;
  if MemoTasksInfo <> '' then
    Result := Result + MemoTasksInfo + NewLine + NewLine;
  Result := Result + CustomMessage('ReadyDb') + NewLine;
  if ExistingConfig and (not HasCmdDb) then
    Result := Result + Space + CustomMessage('ReadyDbKeep')
  else
    Result := Result + Space + Trim(DbPage.Values[0]) + ':' + Trim(DbPage.Values[1]) + NewLine +
              Space + Trim(DbPage.Values[2]) + NewLine +
              Space + Trim(DbPage.Values[3]);
end;

{ يكتب ملف الاتصال (وكلمة المرور فيه مشفّرة) ويختبره، وعلى الجهاز الرئيسي ينشئ القاعدة إن لم تكن موجودة. }
procedure ConfigureConnection;
var
  PwdFile, Params, Msg: String;
  Rc: Integer;
begin
  PwdFile := ExpandConstant('{tmp}\ahc_conn.tmp');
  if not SaveStringsToUTF8File(PwdFile, [DbPage.Values[4]], False) then
    Exit;
  try
    Params := '--setup-connection --host "' + Trim(DbPage.Values[0]) + '" --port ' + Trim(DbPage.Values[1]) +
              ' --db "' + Trim(DbPage.Values[2]) + '" --user "' + Trim(DbPage.Values[3]) +
              '" --password-file "' + PwdFile + '"';
    if not Exec(ExpandConstant('{app}\{#MyAppExeName}'), Params, '', SW_HIDE, ewWaitUntilTerminated, Rc) then
      Rc := 13;
  finally
    DeleteFile(PwdFile);
  end;

  case Rc of
    0:  Msg := FmtMessage(CustomMessage('ConnOk'), [Trim(DbPage.Values[2])]);
    1:  Msg := FmtMessage(CustomMessage('ConnCreated'), [Trim(DbPage.Values[2])]);
    10: Msg := FmtMessage(CustomMessage('ConnUnreachable'), [Trim(DbPage.Values[0]), Trim(DbPage.Values[1])]);
    11: Msg := CustomMessage('ConnAuth');
    12: Msg := FmtMessage(CustomMessage('ConnMissing'), [Trim(DbPage.Values[2])]);
    3:  Msg := CustomMessage('ConnSaveFailed');
  else
    Msg := CustomMessage('ConnOther');
  end;
  if (Rc = 0) or (Rc = 1) then
    SuppressibleMsgBox(Msg, mbInformation, MB_OK, IDOK)
  else
    SuppressibleMsgBox(Msg, mbError, MB_OK, IDOK);
end;

procedure OpenFirewall;
var
  Rc: Integer;
begin
  Exec(ExpandConstant('{sys}\netsh.exe'),
       'advfirewall firewall add rule name="A-H CODE PostgreSQL" dir=in action=allow protocol=TCP localport=' + Trim(DbPage.Values[1]),
       '', SW_HIDE, ewWaitUntilTerminated, Rc);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if WizardIsTaskSelected('firewall') then
      OpenFirewall;
    if (not ExistingConfig) or HasCmdDb then
      ConfigureConnection;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  { لا يُحذف ملف الاتصال إلا إذا وافق المستخدم صراحةً في إزالة تفاعليّة؛ وفي الإزالة الصامتة يبقى دائمًا }
  if (CurUninstallStep = usPostUninstall) and (not UninstallSilent) then
    if FileExists(ConfigFile) then
      if MsgBox(CustomMessage('AskRemoveConfig'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DeleteFile(ConfigFile);
end;
