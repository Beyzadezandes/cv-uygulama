# JobMatch & ATS - Windows başlatma betiği (PowerShell)
# Kullanım (proje kökünden):  .\baslat.bat            -> backend (8000) + arayüz (5173)
#                             .\baslat.bat -SadeceApi -> yalnızca backend
param([switch]$SadeceApi)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

if (-not (Test-Path ".venv")) {
    Write-Host "Sanal ortam oluşturuluyor..." -ForegroundColor Cyan
    python -m venv .venv
}
$py = Join-Path $root ".venv\Scripts\python.exe"
& $py -m pip install -q -r requirements.txt

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host ".env oluşturuldu. JOOBLE_API_KEY ve (varsa) PROXY_URLS değerlerini düzenleyin." -ForegroundColor Yellow
}
$envText = Get-Content ".env" -Raw
if ($envText -match "(?m)^SEED_DEMO_DATA=true") {
    Write-Host "UYARI: .env içinde SEED_DEMO_DATA=true - demo ilanlar yüklenir. Gerçek ilanlar için false yapın." -ForegroundColor Yellow
}
if ($envText -notmatch "(?m)^JOOBLE_API_KEY=\S") {
    Write-Host "Bilgi: JOOBLE_API_KEY boş; Türkiye ilanları için https://jooble.org/api/about adresinden ücretsiz anahtar alın." -ForegroundColor Yellow
}

if (-not $SadeceApi -and (Test-Path "ui\package.json")) {
    if (-not (Test-Path "ui\node_modules")) {
        Write-Host "Arayüz bağımlılıkları kuruluyor..." -ForegroundColor Cyan
        Push-Location ui; npm install; Pop-Location
    }
    Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\ui'; npm run dev"
    Write-Host "Arayüz: http://localhost:5173" -ForegroundColor Green
}

Write-Host "Backend başlıyor: http://127.0.0.1:8000  (Swagger: /docs)" -ForegroundColor Green
& $py -m uvicorn jobmatch.main:app --host 127.0.0.1 --port 8000
