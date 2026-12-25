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
#define MyAppVersion   "1.1.0"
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
; ── Desktop GUI (Python / CustomTkinter) ──────────────────────────────────
Source: "{#SrcRoot}\dist\ConductorSBN\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SrcRoot}\dist\ConductorSBN\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
; Runtime pip-installed packages (may not exist on a fresh build)
Source: "{#SrcRoot}\dist\ConductorSBN\packages\*"; DestDir: "{app}\packages"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist
; FFmpeg + FFprobe, fetched at build time by installer/fetch_ffmpeg.py.
Source: "{#SrcRoot}\dist\ConductorSBN\ffmpeg\ffmpeg.exe";  DestDir: "{app}\ffmpeg"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#SrcRoot}\dist\ConductorSBN\ffmpeg\ffprobe.exe"; DestDir: "{app}\ffmpeg"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#SrcRoot}\dist\ConductorSBN\ffmpeg\LICENSE.txt"; DestDir: "{app}\ffmpeg"; Flags: ignoreversion skipifsourcedoesntexist
; Bundled portable Python (torch, demucs, yt-dlp, librosa, soundfile)
Source: "{#SrcRoot}\dist\ConductorSBN\python_env\*"; DestDir: "{app}\python_env"; Flags: ignoreversion recursesubdirs createallsubdirs
; Core Python source files run as a subprocess by python_env for YT→Stems.
; These must be real .py files at {app}\core\ so python_env\python.exe can
; import them.  They are NOT inside the PyInstaller bundle (_internal\).
Source: "{#SrcRoot}\core\yt_to_stems.py";       DestDir: "{app}\core"; Flags: ignoreversion
Source: "{#SrcRoot}\core\dependency_manager.py"; DestDir: "{app}\core"; Flags: ignoreversion
Source: "{#SrcRoot}\core\python_env.py";         DestDir: "{app}\core"; Flags: ignoreversion
; Offline models, so speech + gestures work on a new PC with no downloads.
; Found via core.python_env.app_base_dirs() ({app}\ is the parent of web\).
Source: "{#SrcRoot}\vosk-model-small-en-us-0.15\*"; DestDir: "{app}\vosk-model-small-en-us-0.15"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#SrcRoot}\models\hand_landmarker.task";   DestDir: "{app}\models"; Flags: ignoreversion
; ── Native Desktop GUI (pywebview — renders web GUI in an OS native window) ─
; ConductorSBNDesktop.exe lives in its own subdirectory so its _internal folder
; doesn't conflict with the tkinter exe's _internal. PyInstaller's bootloader
; requires the sibling folder to be named exactly "_internal".
Source: "{#SrcRoot}\dist\ConductorSBNDesktop\ConductorSBNDesktop.exe"; DestDir: "{app}\web"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#SrcRoot}\dist\ConductorSBNDesktop\_internal\*"; DestDir: "{app}\web\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist
; VC++ 2015-2022 redistributable
Source: "redist\VC_redist.x64.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall

[Icons]
Name: "{group}\{#MyAppName}";                       Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{#MyAppName} (Native Desktop)";      Filename: "{app}\web\ConductorSBNDesktop.exe"; Check: FileExists(ExpandConstant('{app}\web\ConductorSBNDesktop.exe'))
Name: "{group}\Uninstall {#MyAppName}";             Filename: "{uninstallexe}"
; Desktop shortcuts — opt in (unchecked by default)
Name: "{autodesktop}\{#MyAppName}";                 Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{autodesktop}\{#MyAppName} (Native Desktop)"; Filename: "{app}\web\ConductorSBNDesktop.exe"; Tasks: desktopicon_native; Check: FileExists(ExpandConstant('{app}\web\ConductorSBNDesktop.exe'))

[Tasks]
Name: "desktopicon";        Description: "Create a &desktop shortcut (Classic GUI)";          Flags: unchecked
Name: "desktopicon_native"; Description: "Create a desktop shortcut (&Native Desktop GUI)"; Flags: unchecked

[Run]
; Install VC++ silently (PrivilegesRequired=admin ensures elevation)
Filename: "{tmp}\VC_redist.x64.exe"; Parameters: "/install /quiet /norestart"; StatusMsg: "Installing Visual C++ Runtime..."; Flags: waituntilterminated
; Offer to launch the classic tkinter GUI when setup finishes
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName} (Classic GUI)"; Flags: nowait postinstall skipifsilent unchecked
; Offer to launch the native pywebview GUI (only shown if built)
Filename: "{app}\web\ConductorSBNDesktop.exe"; Description: "Launch {#MyAppName} (Native Desktop GUI)"; Flags: nowait postinstall skipifsilent; Check: FileExists(ExpandConstant('{app}\web\ConductorSBNDesktop.exe'))

[InstallDelete]
; Clean upgrade: packages left over from an older python_env (e.g. a stale
; yt-dlp) must not mix with the freshly bundled ones.
Type: filesandordirs; Name: "{app}\python_env"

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
