# Kariyerizin — Proje Yönergeleri

Kariyerizin; ilan toplayan, Referans Ana CV ile eşleştiren, ilana özel CV ve kapak yazısı üreten ve
başvuruyu kullanıcı onayıyla ilerleten bir kariyer otomasyonu uygulamasıdır.

## Değişmez kurallar

Bu kurallar her değişiklikte geçerlidir; hiçbir özellik veya istek bunları gevşetemez.

1. **İnsan onayı:** Dış gönderim (e-posta, ATS, form) yalnızca kullanıcının açık onayından sonra yapılır.
2. **Proxy:** Yalnızca kullanıcının kendi tanımladığı proxy'ler kullanılır.
3. **robots.txt:** Bir kaynak `robots.txt` ile yasaklıyorsa HTML içeriği proxy üzerinden de çekilmez.
4. **Referans Ana CV:** Ana CV hiçbir zaman değiştirilmez. İlana özel özgeçmişler yalnızca onun
   temelinde üretilir; Ana CV'de olmayan yetkinlik, deneyim veya bilgi eklenmez.
5. **İstek aralığı:** Bir API kaynağı için asgari bekleme süresi dolmadan ağa çıkılmaz; önceki yanıt kullanılır.

## Proje yapısı

| Klasör | İçerik |
|---|---|
| `jobmatch/` | Backend: FastAPI + SQLite (Python) |
| `ui/` | Web arayüzü: React 19 + TypeScript + Vite |
| `mobile/` | Android / iOS uygulaması (Flutter) |
| `tests/` | Backend testleri (pytest) |
| `docs/` | Yayına alma, mobil ve tasarım belgeleri |
| `scripts/` | Kurulum ve başlatma betikleri |

Genel tanıtım: [README.md](README.md) · Ayrıntılı kurulum ve teknik başvuru: [docs/KILAVUZ.md](docs/KILAVUZ.md).

## Geliştirme

- Python: `.\.venv\Scripts\python` (sistem Python'u değil).
- Backend: `.\baslat.bat` (veya yalnızca API için `.\baslat.bat -SadeceApi`) → `http://127.0.0.1:8000`
- Web arayüzü: `cd ui; npm run dev` → `http://localhost:5173` (API'ye 8000 üzerinden vekil olur)
- Mobil: `cd mobile; flutter run` (telefon için önce `adb reverse tcp:8000 tcp:8000`)

Doğrulama:

```powershell
.\.venv\Scripts\python -m pytest
cd ui; npx tsc -b; npm run build
cd mobile; flutter test
```

## Gizli bilgiler ve veri

- Ayarlar ve anahtarlar yalnızca `.env` dosyasına yazılır; `.env` ve `data/` git'e girmez.
- `.env.example` depoda duran, **değer içermeyen** şablondur; içine gerçek anahtar yazılmaz.
- Testlerde ve örneklerde yalnızca sentetik veri kullanılır (ör. `demo.aday@example.com`).

## Kod düzeni

- Kullanıcıya görünen metinler Türkçedir.
- Kalıcı bir davranış değişikliği yapıldığında ilgili belge (README veya `docs/`) de güncellenir.
- Commit ve push yalnızca istenince yapılır.
