; Instalador por usuário, sem administrador. Gerado pelo GitHub Actions, que
; prepara a pasta build\ (python\ embutido e app\) antes de compilar.
#ifndef Versao
  #define Versao "0.0.0"
#endif

[Setup]
AppId={{6E0B2B7C-52A4-4E1D-9C55-3F7B1A8D4C21}
AppName=Notas CTA
AppVersion={#Versao}
AppPublisher=juninhooliani
AppPublisherURL=https://github.com/juninhooliani/cta-notas-unesp
DefaultDirName={autopf}\NotasCTA
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\saida
OutputBaseFilename=NotasCTA-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName=Notas CTA

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

; Remove a versão anterior para não sobrar arquivo antigo numa atualização.
[InstallDelete]
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\app"

[Files]
Source: "..\build\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Notas CTA"; Filename: "{app}\python\python.exe"; Parameters: """{app}\app\iniciar.py"""; WorkingDir: "{app}\app"
Name: "{autodesktop}\Notas CTA"; Filename: "{app}\python\python.exe"; Parameters: """{app}\app\iniciar.py"""; WorkingDir: "{app}\app"; Tasks: desktopicon

[Run]
Filename: "{app}\python\python.exe"; Parameters: """{app}\app\iniciar.py"""; WorkingDir: "{app}\app"; Description: "{cm:LaunchProgram,Notas CTA}"; Flags: nowait postinstall skipifsilent
; Atualização pedida de dentro do programa: instala sem perguntas e abre de novo.
Filename: "{app}\python\python.exe"; Parameters: """{app}\app\iniciar.py"""; WorkingDir: "{app}\app"; Flags: nowait skipifnotsilent; Check: EhAtualizacao

; Só o endereço do CTA é gravado fora da pasta do programa.
[UninstallDelete]
Type: filesandordirs; Name: "{userappdata}\NotasCTA"

[Code]
function OpenProcess(Acesso: DWORD; Herda: BOOL; Pid: DWORD): THandle;
  external 'OpenProcess@kernel32.dll stdcall';
function WaitForSingleObject(Objeto: THandle; Milissegundos: DWORD): DWORD;
  external 'WaitForSingleObject@kernel32.dll stdcall';
function CloseHandle(Objeto: THandle): BOOL;
  external 'CloseHandle@kernel32.dll stdcall';

function EhAtualizacao: Boolean;
begin
  Result := ExpandConstant('{param:ATUALIZAR|0}') = '1';
end;

// Os arquivos só podem ser trocados depois que o programa que pediu a
// atualização fechar. $00100000 é a permissão de apenas esperar o processo.
function InitializeSetup: Boolean;
var
  Pid: Integer;
  Processo: THandle;
begin
  Pid := StrToIntDef(ExpandConstant('{param:PID|0}'), 0);
  if Pid > 0 then
  begin
    Processo := OpenProcess($00100000, False, Pid);
    if Processo <> 0 then
    begin
      WaitForSingleObject(Processo, 30000);
      CloseHandle(Processo);
    end;
  end;
  Result := True;
end;
