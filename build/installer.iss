; Inno Setup script for the OpenSEM-Studio Windows installer.
; Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
; Build:  ISCC.exe /DAppVersion=0.1.0 installer.iss

#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
AppId={{8C4E2B1A-5D3F-4A7B-9E21-0F6C3D2A1B90}
AppName=OpenSEM-Studio
AppVersion={#AppVersion}
AppVerName=OpenSEM-Studio {#AppVersion}
AppPublisher=Tihomir Veselinović
AppPublisherURL=mailto:tihomir.veselinovic@gmail.com
AppContact=tihomir.veselinovic@gmail.com
AppCopyright=Copyright (C) 2026 Tihomir Veselinović
DefaultDirName={autopf}\OpenSEM-Studio
DefaultGroupName=OpenSEM-Studio
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=OpenSEM-Studio-{#AppVersion}-setup
Compression=lzma2/max
SolidCompression=yes
SetupIconFile=..\opensem\resources\opensem.ico
UninstallDisplayIcon={app}\OpenSEM-Studio.exe
LicenseFile=..\LICENSE
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
ChangesAssociations=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
Name: "associnp"; Description: "Add OpenSEM-Studio to 'Open with' for .inp files"; Flags: unchecked

[Files]
Source: "..\dist\OpenSEM-Studio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\OpenSEM-Studio"; Filename: "{app}\OpenSEM-Studio.exe"
Name: "{group}\Uninstall OpenSEM-Studio"; Filename: "{uninstallexe}"
Name: "{autodesktop}\OpenSEM-Studio"; Filename: "{app}\OpenSEM-Studio.exe"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "Software\Classes\.inp\OpenWithProgids"; ValueType: string; ValueName: "OpenSEM-Studio.inp"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associnp
Root: HKA; Subkey: "Software\Classes\OpenSEM-Studio.inp"; ValueType: string; ValueName: ""; ValueData: "OpenSEM-Studio input file"; Flags: uninsdeletekey; Tasks: associnp
Root: HKA; Subkey: "Software\Classes\OpenSEM-Studio.inp\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\OpenSEM-Studio.exe,0"; Tasks: associnp
Root: HKA; Subkey: "Software\Classes\OpenSEM-Studio.inp\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\OpenSEM-Studio.exe"" ""%1"""; Tasks: associnp

[Run]
Filename: "{app}\OpenSEM-Studio.exe"; Description: "Start OpenSEM-Studio"; Flags: nowait postinstall skipifsilent
