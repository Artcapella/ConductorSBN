; ============================================================
;  ConductorSBN Installer — Inno Setup 6
;
;  Build prerequisites:
;    1. python build.py          (populates dist\ConductorSBN\ including python_env copy)
;    2. Inno Setup 6             https://jrsoftware.org/isdl.php
;    3. installer\redist\vc_redist.x64.exe
;       Download: https://aka.ms/vs/17/release/vc_redist.x64.exe
;
;  Output: installer\Output\ConductorSBN_Setup.exe
;
;  NOTE: Before public release, sign the output exe:
;    signtool sign /td sha256 /fd sha256 /tr http://timestamp.digicert.com ^
;        /a installer\Output\ConductorSBN_Setup.exe
; ============================================================

#define MyAppName      "ConductorSBN"
#define MyAppVersion   "1.0.0"
#define MyAppPublisher "ConductorSBN"
#define MyAppExeName   "ConductorSBN.exe"
#define MyAppId        "18ce992b-df8b-4b7b-96ec-a17892b1633e"
#define SrcRoot        ".."

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
OutputDir=Output
OutputBaseFilename=ConductorSBN_Setup
; SetupIconFile={#SrcRoot}\assets\icon.ico  ; uncomment once assets/icon.ico exists
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
; Admin required so VC++ silent install works and app lands in Program Files
PrivilegesRequired=admin
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
; Prompt user to close any running instance before upgrading
CloseApplications=yes
; Write an install log — invaluable for diagnosing clean-machine failures
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
; PyInstaller one-folder output
Source: "{#SrcRoot}\dist\ConductorSBN\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SrcRoot}\dist\ConductorSBN\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
; Runtime pip-installed packages (may not exist on a fresh build)
Source: "{#SrcRoot}\dist\ConductorSBN\packages\*"; DestDir: "{app}\packages"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist
; FFmpeg + FFprobe, fetched at build time by installer/fetch_ffmpeg.py.
; Shipped under {app}\ffmpeg\ so they land in Program Files (trusted by AV).
; skipifsourcedoesntexist: safe to build the installer without ffmpeg, but
; the app will fall back to static-ffmpeg / system PATH at runtime.
Source: "{#SrcRoot}\dist\ConductorSBN\ffmpeg\ffmpeg.exe";  DestDir: "{app}\ffmpeg"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#SrcRoot}\dist\ConductorSBN\ffmpeg\ffprobe.exe"; DestDir: "{app}\ffmpeg"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#SrcRoot}\dist\ConductorSBN\ffmpeg\LICENSE.txt"; DestDir: "{app}\ffmpeg"; Flags: ignoreversion skipifsourcedoesntexist
; Bundled portable Python (torch, demucs, yt-dlp, librosa, soundfile)
Source: "{#SrcRoot}\dist\ConductorSBN\python_env\*"; DestDir: "{app}\python_env"; Flags: ignoreversion recursesubdirs createallsubdirs
; VC++ 2015-2022 redistributable
Source: "redist\VC_redist.x64.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall

[Icons]
Name: "{group}\{#MyAppName}";           Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
; Desktop shortcut — user can opt in (unchecked by default)
Name: "{autodesktop}\{#MyAppName}";     Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; Flags: unchecked

[Run]
; Install VC++ silently (PrivilegesRequired=admin ensures elevation)
Filename: "{tmp}\VC_redist.x64.exe"; Parameters: "/install /quiet /norestart"; StatusMsg: "Installing Visual C++ Runtime..."; Flags: waituntilterminated
; Offer to launch the app when setup finishes
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Remove the install directory if empty after uninstall
Type: dirifempty; Name: "{app}"

[Code]
function InitializeSetup(): Boolean;
begin
  Result := True;
  if not IsWin64 then begin
    MsgBox(
      'ConductorSBN requires a 64-bit version of Windows 10 or later.',
      mbError, MB_OK
    );
    Result := False;
  end;
end;
