# Kariyerizin'yi yayına alma (Render / Railway)

Uygulama tek bir Docker imajı olarak çalışır. `Dockerfile` önce React arayüzünü derler, sonra
FastAPI ile birlikte sunar. Veriler (SQLite, PDF'ler, outbox, yedekler, şifreleme anahtarı)
`/data` klasöründe tutulur. Bu klasör **kalıcı diske** bağlanmalıdır; bağlanmazsa her yeniden
başlatmada veriler silinir.

> SQLite tek sunucu örneğiyle çalışır. Örnek sayısını 1'de bırakın.

## Ortak ayarlar

| Değişken | Değer |
|---|---|
| `APP_ENV` | `production` (imajda hazır) |
| `DATABASE_PATH` | `/data/jobmatch.db` (imajda hazır) |
| `APP_SECRET_KEY` | Uzun, rastgele bir metin. IMAP parolalarını şifreler; **değiştirmeyin** |
| `PUBLIC_URL` | Özel alan adı kullanıyorsanız `https://alanadiniz.com`. Boşsa platformun verdiği adres otomatik kullanılır |
| `ALLOW_REGISTRATION` | `true` (herkes kaydolabilir) veya `false` |
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` | Dil modeli (docs/KILAVUZ.md › Dil modeli) |
| `EMAIL_MODE=smtp`, `SMTP_*` | Günlük ilan özeti e-postası (isteğe bağlı) |
| `GOOGLE_CLIENT_ID/SECRET`, `LINKEDIN_CLIENT_ID/SECRET` | Google / LinkedIn ile giriş (isteğe bağlı). Sağlayıcıya `https://<adres>/auth/oauth/google/callback` (veya `/linkedin/callback`) geri dönüş adresini ekleyin |

Yayında oturum çerezi yalnızca HTTPS üzerinden gönderilir (`Secure`). API yalnızca uygulamanın
kendi adresinden gelen isteklere yanıt verir. Platformun sağlık denetimi `/healthz` adresini
kullanır; bu adres veri döndürmez. Uygulama konteynerde root olmayan bir kullanıcıyla çalışır,
API belgeleri (`/docs`) yayında kapalıdır ve çok büyük istekler `413` ile reddedilir.

**E-posta:** `EMAIL_MODE=smtp`, `SMTP_USER`, `SMTP_FROM` ve `SMTP_PASSWORD` (Gmail uygulama
şifresi) girildikten sonra Yönetim Paneli › Bakım › **E-posta bağlantısını dene** ile doğrulayın.

## Render

1. Depoyu GitHub'a gönderin.
2. Render panelinde **New › Blueprint** seçin ve depoyu bağlayın. `render.yaml` okunur.
3. Sorulan gizli değerleri doldurun: `LLM_*`, isteğe bağlı `PUBLIC_URL` ve `SMTP_*`.
   `APP_SECRET_KEY` Render tarafından üretilir.
4. Kalıcı disk (`/data`, 1 GB) Blueprint'te tanımlıdır. Render'da disk yalnızca ücretli planlarda
   vardır; bu yüzden plan `starter` olarak ayarlıdır.
5. İlk dağıtımdan sonra **Logs** sekmesinde `YÖNETİCİ KURULUM KODU` satırını bulun. Siteye girin
   ve **Yönetici girişi › İlk yöneticiyi kurulum koduyla belirle** bölümüne bu kodu girin.

## Railway

1. Railway'de **New Project › Deploy from GitHub repo** seçin. `railway.json` ve `Dockerfile`
   otomatik kullanılır.
2. Servise bir **Volume** ekleyin ve bağlama yolunu `/data` yapın.
3. **Variables** bölümüne `APP_SECRET_KEY` (uzun, rastgele bir metin) ve gerekiyorsa `LLM_*` ile
   `SMTP_*` değerlerini ekleyin.
4. **Settings › Networking › Generate Domain** ile genel adres alın. Bu adres
   `RAILWAY_PUBLIC_DOMAIN` olarak otomatik tanınır.
5. **Deploy Logs** içindeki `YÖNETİCİ KURULUM KODU` ile ilk yöneticiyi belirleyin.

## Dağıtımdan sonra kontrol

- `https://<adres>/healthz` → `{"status":"ok"}`
- Giriş ekranı açılıyor, kayıt olunabiliyor.
- Kurulum koduyla ilk yönetici belirlendi; Yönetim Paneli › Güvenlik denetimleri yeşil.
- Yönetim Paneli › Bakım › **Yedek al** ile ilk yedeği alın. Yedekler de `/data` diskindedir.

## Yerelde (Docker ile) deneme

```bash
docker build -t kariyerizi .
docker run -p 8000:8000 -v kariyerizi-data:/data -e APP_SECRET_KEY=yerel-deneme -e PUBLIC_URL=http://localhost:8000 kariyerizi
```
