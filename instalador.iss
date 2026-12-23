; Inno Setup: gera CarteirinhaDock-Setup.exe
; Compilar no Windows:  ISCC instalador.iss   (apos o PyInstaller)
#define AppNome "Carteirinha Dock"
#define AppVersao "3.5.0"
#define AppExe "CarteirinhaDock.exe"

[Setup]
AppId={{8F3A2C41-6B7E-4D2A-9C51-0CA27E121A01}}
AppName={#AppNome}
AppVersion={#AppVersao}
DefaultDirName={localappdata}\CarteirinhaDock
DefaultGroupName={#AppNome}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist-instalador
OutputBaseFilename=CarteirinhaDock-Setup-{#AppVersao}
SetupIconFile=icone.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName={#AppNome}

[Languages]
Name: "portuguese"; MessagesFile: "compiler:Languages\Portuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na Área de Trabalho"; GroupDescription: "Atalhos:"
Name: "startup"; Description: "Abrir junto com o Windows"; GroupDescription: "Inicialização:"

[Files]
Source: "dist\CarteirinhaDock\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\{#AppNome}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppNome}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon
Name: "{userstartup}\{#AppNome}"; Filename: "{app}\{#AppExe}"; Tasks: startup

[Run]
Filename: "{app}\{#AppExe}"; Description: "Abrir o Carteirinha Dock agora"; Flags: nowait postinstall skipifsilent
