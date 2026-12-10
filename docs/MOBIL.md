# Kariyerizin mobil (Flutter)

Web sitesiyle aynı FastAPI sunucusunu kullanan Android / iOS uygulaması. Web arayüzüne dokunmaz.

## Neler var

- Giriş / kayıt; **Google** ve **LinkedIn** ile giriş (telefonun tarayıcısında yapılır, uygulamaya
  tek kullanımlık kod + uygulamadaki doğrulayıcıyla döner; bağlantıyı yakalayan başka bir uygulama
  oturum açamaz).
- Girişten sonra kristal **K açılış animasyonu** (Hesap › İzi tekrar izle ile yeniden oynar).
- Üstte adım adım **ilerleme çubuğu** (Ana CV → İlan seç → Özel CV → Onay), her adıma dokunarak dönülür.
- **İlanlar:** arama, filtre, ilan detayı katmanı (arka plan kararır); açılan ilanlar soluk görünür; seç / geç.
- **İlana özel CV:** dil modeliyle (Ollama vb.) ya da şablonla yazdırma, PDF oluşturma.
- **Geri tuşu:** önce açık katmanı kapatır, sonra Genel Bakış'a döner; Genel Bakış'ta iki kez basınca çıkar.
- Oturum telefonda şifreli depoda (Android Keystore / iOS Keychain) durur. Uzak sunucuda https zorunludur.

Referans Ana CV, otomasyon, IMAP ve yönetim ayarları web sitesindedir. Hiçbir başvuru onaysız gönderilmez. Giriş ekranındaki ayrı **Yönetici girişi** düğmesi, web sitesindeki yönetici adresini (`#/yonetim`) tarayıcıda açar. İlana özel CV PDF olarak kaydedilince “Onaylandı” penceresi çıkar.

## Çalıştırma (Android)

1. Bilgisayarda sunucuyu başlatın (`baslat.bat`).
2. Telefonu USB ile bağlayın (ya da emülatör açın) ve sunucuyu telefona yönlendirin:

   ```powershell
   adb reverse tcp:8000 tcp:8000
   ```

3. Uygulamayı çalıştırın:

   ```powershell
   cd mobile
   flutter pub get
   flutter run
   ```

Sunucu yalnızca `127.0.0.1` / `localhost` adresini kabul eder (güvenlik); `adb reverse` sayesinde
telefon da `127.0.0.1:8000` adresini kullanır. Yayındaki sunucu için giriş ekranındaki
"Sunucu" bağlantısından `https://` adresini yazın.

Google / LinkedIn girişinin uygulamaya dönebilmesi için Android'de `kariyerizi://auth` bağlantısı
uygulamaya bağlıdır (AndroidManifest). iOS derlemesi için Mac ve Xcode gerekir.

## Test

```powershell
flutter test
```
