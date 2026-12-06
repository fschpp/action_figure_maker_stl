; Instalador por usuario (sin permisos de administrador). Desde la raíz del repo, con dist\ActionFigureMaker ya armado:
;   ISCC.exe /DVersion=x.y.z packaging\windows\instalador.iss
#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
AppId={{6F1C0B7E-3A52-4E0B-9C1D-AF3D1C7E5B20}
AppName=Action Figure Maker
AppVersion={#Version}
AppPublisherURL=https://github.com/fschpp/action_figure_maker_stl
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\ActionFigureMaker
DefaultGroupName=Action Figure Maker
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19045
LicenseFile=..\..\LICENSE
SetupIconFile=afm.ico
UninstallDisplayIcon={app}\ActionFigureMaker.exe
OutputDir=..\..\salida-instalador
OutputBaseFilename=ActionFigureMaker-Setup-x86_64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ChangesAssociations=yes

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "escritorio"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked
Name: "proyecto"; Description: "{cm:AssocFileExtension,Action Figure Maker,.proyecto}"; Flags: unchecked

[InstallDelete]
; al actualizar, no dejar bibliotecas de la versión anterior
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\..\dist\ActionFigureMaker\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Action Figure Maker"; Filename: "{app}\ActionFigureMaker.exe"
Name: "{autodesktop}\Action Figure Maker"; Filename: "{app}\ActionFigureMaker.exe"; Tasks: escritorio

[Registry]
Root: HKA; Subkey: "Software\Classes\.proyecto\OpenWithProgids"; ValueType: string; ValueName: "ActionFigureMaker.proyecto"; ValueData: ""; Flags: uninsdeletevalue; Tasks: proyecto
Root: HKA; Subkey: "Software\Classes\ActionFigureMaker.proyecto"; ValueType: string; ValueData: "Action Figure Maker"; Flags: uninsdeletekey; Tasks: proyecto
Root: HKA; Subkey: "Software\Classes\ActionFigureMaker.proyecto\DefaultIcon"; ValueType: string; ValueData: "{app}\ActionFigureMaker.exe,0"; Tasks: proyecto
Root: HKA; Subkey: "Software\Classes\ActionFigureMaker.proyecto\shell\open\command"; ValueType: string; ValueData: """{app}\ActionFigureMaker.exe"" ""%1"""; Tasks: proyecto

[Run]
Filename: "{app}\ActionFigureMaker.exe"; Description: "{cm:LaunchProgram,Action Figure Maker}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; solo la caché: catálogos, proyectos y configuración quedan
Type: filesandordirs; Name: "{localappdata}\ActionFigureMaker\cache"
