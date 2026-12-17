# Instalador do Carteirinha Dock
# - Instala dependencias Python (PySide6, Pillow, pytesseract, pynput)
# - Instala o Tesseract via winget, se faltar
# - Baixa o OCR em portugues para a pasta do programa (sem precisar de admin)
# - Copia o programa para %LOCALAPPDATA%\CarteirinhaDock
# - Cria atalhos na Area de Trabalho e na inicializacao do Windows
# - Abre o dock no final
$ErrorActionPreference = "Stop"
$origem = Split-Path -Parent $MyInvocation.MyCommand.Path
$destino = Join-Path $env:LOCALAPPDATA "CarteirinhaDock"

Write-Host "== Carteirinha Dock: instalando em $destino ==" -ForegroundColor Cyan

# 1. Python
py --version | Out-Host
if ($LASTEXITCODE -ne 0) { throw "Python nao encontrado. Instale em python.org marcando 'Add Python to PATH'." }

# 2. Dependencias
Write-Host "Instalando dependencias (PySide6 pode demorar um pouco)..."
py -m pip install --upgrade PySide6-Essentials Pillow pytesseract pynput
if ($LASTEXITCODE -ne 0) { throw "Falha no pip install." }

# 3. Tesseract
if (-not (Test-Path "C:\Program Files\Tesseract-OCR\tesseract.exe")) {
    Write-Host "Instalando Tesseract OCR..."
    winget install -e --id UB-Mannheim.TesseractOCR --accept-package-agreements --accept-source-agreements
}

# 4. Copiar programa (preserva config.json e api-token.txt se ja existirem)
New-Item -ItemType Directory -Force $destino | Out-Null
foreach ($arquivo in "dock.py", "core.py", "requirements.txt", "README.md", "API.md") {
    Copy-Item (Join-Path $origem $arquivo) $destino -Force
}
if (-not (Test-Path (Join-Path $destino "config.json"))) {
    Copy-Item (Join-Path $origem "config.json") $destino
}

# 5. OCR portugues + ingles dentro da pasta do programa
$tessdata = Join-Path $destino "tessdata"
New-Item -ItemType Directory -Force $tessdata | Out-Null
foreach ($idioma in "por", "eng") {
    $alvo = Join-Path $tessdata "$idioma.traineddata"
    if (-not (Test-Path $alvo)) {
        Write-Host "Baixando OCR $idioma..."
        Invoke-WebRequest -Uri "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/$idioma.traineddata" -OutFile $alvo
    }
}

# 6. Lancador sem janela de console
$pythonw = (py -c "import sys, os; print(os.path.join(os.path.dirname(sys.executable), 'pythonw.exe'))").Trim()
$lancador = Join-Path $destino "CarteirinhaDock.bat"
Set-Content $lancador "@echo off`r`nstart `"`" `"$pythonw`" `"$destino\dock.py`"" -Encoding ASCII

# 7. Atalhos: Area de Trabalho + inicializacao
$shell = New-Object -ComObject WScript.Shell
foreach ($pasta in @([Environment]::GetFolderPath("Desktop"),
                     [Environment]::GetFolderPath("Startup"))) {
    $atalho = $shell.CreateShortcut((Join-Path $pasta "Carteirinha Dock.lnk"))
    $atalho.TargetPath = $pythonw
    $atalho.Arguments = "`"$destino\dock.py`""
    $atalho.WorkingDirectory = $destino
    $atalho.Description = "Dock de carteirinha: detecta o print e monta a mensagem"
    $atalho.Save()
}

Write-Host "Instalado. Abrindo o dock..." -ForegroundColor Green
Start-Process $pythonw -ArgumentList "`"$destino\dock.py`"" -WorkingDirectory $destino
Write-Host "Pronto. Recorte uma carteirinha com Win+Shift+S para testar."
