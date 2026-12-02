; Inno Setup script for the Latentio Windows installer.
; Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
; Build:  ISCC.exe /DAppVersion=0.1.0 installer.iss

#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
AppId={{3F6A9D2C-71B4-4E8A-A5C3-9B0E2D4F6A17}
AppName=Latentio
AppVersion={#AppVersion}
AppVerName=Latentio {#AppVersion}
AppPublisher=Tihomir Veselinović
AppPublisherURL=mailto:tihomir.veselinovic@gmail.com
AppContact=tihomir.veselinovic@gmail.com
AppCopyright=Copyright (C) 2026 Tihomir Veselinović
DefaultDirName={autopf}\Latentio
DefaultGroupName=Latentio
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=Latentio-{#AppVersion}-setup
Compression=lzma2/max
SolidCompression=yes
SetupIconFile=..\opensem\resources\opensem.ico
UninstallDisplayIcon={app}\Latentio.exe
LicenseFile=..\LICENSE
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
ChangesAssociations=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
Name: "associnp"; Description: "Add Latentio to 'Open with' for .inp files"; Flags: unchecked

[Files]
Source: "..\dist\Latentio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Latentio"; Filename: "{app}\Latentio.exe"
Name: "{group}\Uninstall Latentio"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Latentio"; Filename: "{app}\Latentio.exe"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "Software\Classes\.inp\OpenWithProgids"; ValueType: string; ValueName: "Latentio.inp"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associnp
Root: HKA; Subkey: "Software\Classes\Latentio.inp"; ValueType: string; ValueName: ""; ValueData: "Latentio input file"; Flags: uninsdeletekey; Tasks: associnp
Root: HKA; Subkey: "Software\Classes\Latentio.inp\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\Latentio.exe,0"; Tasks: associnp
Root: HKA; Subkey: "Software\Classes\Latentio.inp\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\Latentio.exe"" ""%1"""; Tasks: associnp

[Run]
Filename: "{app}\Latentio.exe"; Description: "Start Latentio"; Flags: nowait postinstall skipifsilent
