# Kariyerizin · E-posta (SMTP) ayarı
#
# Gmail adresinizi ve Gmail "uygulama parolası"nı sorar, .env dosyasına yazar ve
# EMAIL_MODE=smtp yapar. Parola ekranda görünmez, başka hiçbir yere gönderilmez.
#
# Kullanım (proje klasöründe):  powershell -ExecutionPolicy Bypass -File scripts\eposta-ayarla.ps1
# Uygulama parolası: Google Hesabı > Güvenlik > 2 Adımlı Doğrulama > Uygulama şifreleri.

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$envPath = Join-Path $root '.env'
if (-not (Test-Path $envPath)) {
  Copy-Item (Join-Path $root '.env.example') $envPath
}

$address = (Read-Host 'Gmail adresi (gönderen)').Trim()
if ($address -notmatch '^[^@\s]+@[^@\s]+\.[^@\s]+$') {
  Write-Host 'Geçerli bir e-posta adresi girilmedi; hiçbir şey değiştirilmedi.' -ForegroundColor Red
  exit 1
}
$secure = Read-Host 'Gmail uygulama parolası (16 karakter, ekranda görünmez)' -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
  $password = ([Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)) -replace '\s', ''
} finally {
  [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
}
if ($password.Length -lt 8) {
  Write-Host 'Parola çok kısa; hiçbir şey değiştirilmedi.' -ForegroundColor Red
  exit 1
}

$values = [ordered]@{
  EMAIL_MODE    = 'smtp'
  SMTP_HOST     = 'smtp.gmail.com'
  SMTP_PORT     = '587'
  SMTP_USE_TLS  = 'true'
  SMTP_USER     = $address
  SMTP_FROM     = $address
  SMTP_PASSWORD = $password
}

$lines = [System.Collections.Generic.List[string]]::new()
foreach ($line in (Get-Content -Path $envPath -Encoding UTF8)) { $lines.Add($line) }
foreach ($key in $values.Keys) {
  $index = -1
  for ($i = 0; $i -lt $lines.Count; $i++) {
    if ($lines[$i] -match "^\s*$key\s*=") { $index = $i; break }
  }
  $entry = "$key=$($values[$key])"
  if ($index -ge 0) { $lines[$index] = $entry } else { $lines.Add($entry) }
}
$utf8 = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllLines($envPath, $lines, $utf8)
$password = $null

Write-Host ''
Write-Host 'E-posta ayarları .env dosyasına yazıldı (EMAIL_MODE=smtp).' -ForegroundColor Green
Write-Host 'Uygulamayı yeniden başlatın, sonra Yönetim Paneli > Bakım > "E-posta bağlantısını dene".'
