; Inno Setup 6 script for Hugging Face Downloader (Windows x64)
; Build locally or in CI after running scripts\build_exe.bat:
;   iscc /DAppVersion=1.0.0 scripts\installer.iss

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{8F9E7D5A-4B2C-4A88-9B3E-71C2D4A19F01}
AppName=Hugging Face Downloader
AppVersion={#AppVersion}
AppPublisher=Hugging Face Downloader Contributors
DefaultDirName={localappdata}\Programs\HuggingFaceDownloader
DefaultGroupName=Hugging Face Downloader
AllowNoIcons=yes
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=HuggingFaceDownloader-Windows-x64-Setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\HuggingFaceDownloader.exe
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "japanese"; MessagesFile: "compiler:Languages\Japanese.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\HuggingFaceDownloader\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Hugging Face Downloader"; Filename: "{app}\HuggingFaceDownloader.exe"
Name: "{group}\{cm:UninstallProgram,Hugging Face Downloader}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Hugging Face Downloader"; Filename: "{app}\HuggingFaceDownloader.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\HuggingFaceDownloader.exe"; Description: "{cm:LaunchProgram,Hugging Face Downloader}"; Flags: nowait postinstall skipifsilent
