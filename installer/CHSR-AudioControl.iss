; Instalador de CHSR - Audio Control (Inno Setup 6).
; Compilar desde la raíz del proyecto:  build_installer.ps1
; Instala solo para el usuario actual (no pide permisos de administrador).

; AppName y AppId se pueden cambiar con /D para instalar una copia de prueba aparte.
#ifndef AppName
  #define AppName "CHSR-AudioControl"
#endif
#ifndef AppId
  #define AppId "B7D4C2A1-6E5F-4C3B-9A1D-2F8E7C5B4A90"
#endif
#define AppTitle "CHSR - Audio Control"
#define AppVersion "1.1.2"
#define ExeName AppName + ".exe"
; Debe coincidir con chsr/ui/autostart.py: así la casilla «Iniciar con Windows»
; del programa y la del instalador hablan de la misma entrada del registro.
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"
#define RunArguments "--minimized --autostart"

[Setup]
AppId={{{#AppId}}
AppName={#AppTitle}
AppVersion={#AppVersion}
AppPublisher=cheke18
AppPublisherURL=https://cheke18.itch.io/chsr
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile=..\LICENSE
SetupIconFile=..\assets\chsr.ico
UninstallDisplayIcon={app}\{#ExeName}
UninstallDisplayName={#AppTitle}
OutputDir=..\dist
OutputBaseFilename={#AppName}-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; La comprobación de «el programa está abierto» se hace en [Code]: al cerrar la
; ventana, CHSR sigue en la bandeja y el cierre automático de Windows no basta.
CloseApplications=no

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
es.AutostartTask=Iniciar con Windows (en la bandeja y con el audio activo)
en.AutostartTask=Start with Windows (in the tray, with audio running)
es.StartupGroup=Arranque:
en.StartupGroup=Startup:
es.AppRunning=CHSR está abierto. Ciérralo desde el icono de la bandeja (clic derecho → Salir) y pulsa Reintentar.
en.AppRunning=CHSR is running. Quit it from the tray icon (right click → Quit) and press Retry.
es.InstallFfmpeg=Instalar FFmpeg con winget (necesario para la salida Dolby Digital)
en.InstallFfmpeg=Install FFmpeg with winget (needed for Dolby Digital output)
es.OpenVbCable=Abrir la página de descarga de VB-Cable (necesario; no se incluye)
en.OpenVbCable=Open the VB-Cable download page (required; not included)

[Tasks]
Name: "autostart"; Description: "{cm:AutostartTask}"; GroupDescription: "{cm:StartupGroup}"; Flags: unchecked
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\CHSR-AudioControl\CHSR-AudioControl.exe"; DestDir: "{app}"; DestName: "{#ExeName}"; Flags: ignoreversion
Source: "..\dist\CHSR-AudioControl\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[InstallDelete]
; Al actualizar se quitan las librerías de la versión anterior (los datos no se tocan).
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#ExeName}"; Comment: "{#AppTitle}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#ExeName}"; Comment: "{#AppTitle}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "{#RunKey}"; ValueType: string; ValueName: "{#AppName}"; ValueData: """{app}\{#ExeName}"" {#RunArguments}"; Tasks: autostart

[Run]
; En este orden: primero las dependencias que falten y al final abrir el programa.
Filename: "winget.exe"; Parameters: "install --id Gyan.FFmpeg -e"; Description: "{cm:InstallFfmpeg}"; Flags: postinstall shellexec waituntilterminated skipifsilent; Check: FfmpegMissing
Filename: "https://vb-audio.com/Cable/"; Description: "{cm:OpenVbCable}"; Flags: postinstall shellexec nowait skipifsilent; Check: VbCableMissing
Filename: "{app}\{#ExeName}"; Description: "{cm:LaunchProgram,{#AppTitle}}"; Flags: postinstall nowait skipifsilent

[Code]
var
  TasksSynced: Boolean;

function AppIsRunning: Boolean;
var
  ResultCode: Integer;
begin
  { Rutas completas: en algunos equipos hay otro «find.exe» antes en el PATH. }
  Result := Exec(ExpandConstant('{cmd}'),
    '/C ""' + ExpandConstant('{sys}\tasklist.exe') + '" /NH /FO CSV /FI "IMAGENAME eq {#ExeName}" | "' +
    ExpandConstant('{sys}\find.exe') + '" /I "{#ExeName}""',
    '', SW_HIDE, ewWaitUntilTerminated, ResultCode) and (ResultCode = 0);
end;

{ Pide cerrar el programa hasta que se cierre o el usuario cancele. }
function WaitForAppToClose: Boolean;
begin
  Result := True;
  while AppIsRunning do
    if SuppressibleMsgBox(CustomMessage('AppRunning'), mbError, MB_RETRYCANCEL, IDCANCEL) <> IDRETRY then
    begin
      Result := False;
      Exit;
    end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  if WaitForAppToClose then
    Result := ''
  else
    Result := CustomMessage('AppRunning');
end;

function InitializeUninstall: Boolean;
begin
  Result := WaitForAppToClose;
end;

{ La casilla refleja lo que hay ahora en Windows, aunque se haya cambiado desde
  el menú de la bandeja después de la instalación anterior. }
procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID <> wpSelectTasks) or TasksSynced or WizardSilent then
    Exit;
  TasksSynced := True;
  if RegValueExists(HKCU, '{#RunKey}', '{#AppName}') then
    WizardSelectTasks('autostart');
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  { Casilla desmarcada: se quita el inicio automático. En modo silencioso no se toca. }
  if (CurStep = ssPostInstall) and not WizardSilent and not WizardIsTaskSelected('autostart') then
    RegDeleteValue(HKCU, '{#RunKey}', '{#AppName}');
end;

{ Al desinstalar se borra el inicio automático (lo haya creado el instalador o el
  propio programa), salvo que apunte a otra copia, como una ejecutada a mano. }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Value: String;
begin
  if (CurUninstallStep = usUninstall) and
     RegQueryStringValue(HKCU, '{#RunKey}', '{#AppName}', Value) and
     (Pos(Lowercase(ExpandConstant('{app}\')), Lowercase(Value)) > 0) then
    RegDeleteValue(HKCU, '{#RunKey}', '{#AppName}');
end;

function FfmpegMissing: Boolean;
begin
  Result := (FileSearch('ffmpeg.exe', GetEnv('PATH')) = '') and
    not FileExists(ExpandConstant('{localappdata}\Microsoft\WinGet\Links\ffmpeg.exe'));
end;

function VbCableMissing: Boolean;
begin
  Result := not RegKeyExists(HKLM, 'SYSTEM\CurrentControlSet\Services\VBAudioVACMME');
end;
