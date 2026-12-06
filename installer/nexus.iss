; Installateur NEXUS OPTIMIZER (Inno Setup 6). Compilation : iscc /DMyAppVersion=0.2.0 installer\nexus.iss
; Prérequis : avoir généré dist\NEXUS_OPTIMIZER\ avec PyInstaller (voir build.bat ou .github/workflows/build.yml).

#ifndef MyAppVersion
  #define MyAppVersion "0.2.0"
#endif
#define MyAppName "NEXUS OPTIMIZER"
#define MyAppExe "NEXUS_OPTIMIZER.exe"
; A MODIFIER avant publication : nom d'éditeur affiché par Windows (Programmes et fonctionnalités, SmartScreen).
#define MyAppPublisher "NEXUS OPTIMIZER"
#define MyAppURL "https://github.com/faresoudahapro-bit/Nexus-optimizer"

[Setup]
; Identifiant unique de l'application : NE JAMAIS le changer entre deux versions (permet les mises à jour par-dessus).
AppId={{AD4EC97F-8124-4EF7-95DE-F462122ECF69}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
VersionInfoVersion={#MyAppVersion}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; Installation par utilisateur par défaut (aucun droit administrateur) ; l'utilisateur peut choisir « pour tous ».
; L'application demande elle-même l'élévation (UAC) uniquement quand une modification système l'exige.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist\installer
OutputBaseFilename=NEXUS_OPTIMIZER_Setup_{#MyAppVersion}
SetupIconFile=..\resources\icons\nexus.ico
UninstallDisplayIcon={app}\{#MyAppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\NEXUS_OPTIMIZER\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
{ À la désinstallation, les données (réglages, sauvegardes de restauration, journaux) sont conservées par défaut. }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    if not UninstallSilent then
      if MsgBox('Supprimer aussi vos données NEXUS OPTIMIZER (réglages, sauvegardes de restauration, journaux) ?' + #13#10 +
                'Si vous les supprimez, vous ne pourrez plus annuler les modifications déjà appliquées depuis l''Historique.',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(ExpandConstant('{userappdata}\NexusOptimizer'), True, True, True);
  end;
end;
