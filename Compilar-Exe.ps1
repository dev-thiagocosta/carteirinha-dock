# Compila UMA VEZ no seu PC e gera:
#   dist\CarteirinhaDock\CarteirinhaDock.exe        (programa, sem console)
#   dist-instalador\CarteirinhaDock-Setup.exe       (instalador normal)
# Depois disso: instala pelo Setup e nunca mais .bat/terminal.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $MyInvocation.MyCommand.Path)

function Passo($texto) { Write-Host "`n== $texto ==" -ForegroundColor Cyan }

Passo "1/5 Dependencias + PyInstaller"
py -m pip install --upgrade PySide6-Essentials Pillow pytesseract pynput pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Falha no pip install." }

Passo "2/5 Tesseract + OCR portugues dentro do programa"
if (-not (Test-Path "C:\Program Files\Tesseract-OCR\tesseract.exe")) {
    winget install -e --id UB-Mannheim.TesseractOCR --accept-package-agreements --accept-source-agreements
}
New-Item -ItemType Directory -Force tesseract, tessdata | Out-Null
Copy-Item "C:\Program Files\Tesseract-OCR\tesseract.exe" tesseract\ -Force
Copy-Item "C:\Program Files\Tesseract-OCR\*.dll" tesseract\ -Force
foreach ($idioma in "por", "eng") {
    $alvo = "tessdata\$idioma.traineddata"
    if (-not (Test-Path $alvo)) {
        Invoke-WebRequest -Uri "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/$idioma.traineddata" -OutFile $alvo
    }
}

Passo "3/5 Gerando CarteirinhaDock.exe (pode demorar alguns minutos)"
py -m PyInstaller --noconfirm CarteirinhaDock.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falhou. Tire foto do erro e envie." }
if (-not (Test-Path "dist\CarteirinhaDock\CarteirinhaDock.exe")) { throw "O .exe nao foi gerado." }

Passo "4/5 Inno Setup (gerador do instalador)"
function Achar-Iscc {
    $candidatos = @(
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        "C:\Program Files\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    )
    foreach ($c in $candidatos) { if (Test-Path $c) { return $c } }
    $achado = Get-ChildItem "$env:LOCALAPPDATA\Programs", "C:\Program Files (x86)", "C:\Program Files" -Recurse -Filter ISCC.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($achado) { return $achado.FullName }
    return $null
}
$iscc = Achar-Iscc
if (-not $iscc) {
    winget install -e --id JRSoftware.InnoSetup --accept-package-agreements --accept-source-agreements
    $iscc = Achar-Iscc
}
if (-not $iscc) { throw "Inno Setup nao encontrado apos instalar." }

Passo "5/5 Gerando CarteirinhaDock-Setup.exe"
& $iscc instalador.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup falhou. Tire foto do erro e envie." }

$setup = Resolve-Path "dist-instalador\CarteirinhaDock-Setup.exe"
Write-Host "`nPRONTO: $setup" -ForegroundColor Green
Write-Host "Abrindo o instalador. Depois de instalar, o dock abre sozinho e junto com o Windows."
Start-Process $setup
