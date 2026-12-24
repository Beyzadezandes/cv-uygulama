# Kariyerizin — Ayrıntılı Kılavuz

Kurulum, yapılandırma ve teknik başvuru bilgileri. Genel tanıtım için [README](../README.md).

## İçindekiler

- [Bilgisayara kurulum (Windows)](#bilgisayara-kurulum-windows)
- [Elle kurulum (macOS / Linux)](#elle-kurulum-macos--linux-veya-betiksiz)
- [Veri modelleri](#veri-modelleri) · [API uçları](#api-uçları)
- [Güvenlik ve doğruluk kuralları](#güvenlik-ve-doğruluk-kuralları)
- [Otomatik ilan toplama](#otomatik-ilan-toplama-ve-yapay-zekâ-destekli-seçim) · [KPSS atama](#kpss-atama)
- [Proxy entegrasyonu](#proxy-entegrasyonu) · [Testler](#testler) · [Klasör düzeni](#klasör-düzeni)
- [Google ve LinkedIn ile giriş](#google-ve-linkedin-ile-giriş) · [Dil modeli](#dil-modeli-ilana-özel-cvnin-yapay-zekâyla-yazılması)
- [E-posta gelen kutusu](#e-posta-gelen-kutusu-imap) · [Yayına alma](#yayına-alma-render--railway)

## Bilgisayara kurulum (Windows)

### 1. Gerekli programlar

| Program | Sürüm | Nereden |
|---|---|---|
| Python | 3.12 (test edilen sürüm) | https://www.python.org/downloads/ — kurulumda **"Add python.exe to PATH"** kutusunu işaretleyin |
| Node.js | 20 veya üstü (LTS) | https://nodejs.org/ — arayüz için gerekir |
| Git | herhangi | https://git-scm.com/download/win — depoyu GitHub'dan indirmek için (ZIP indirirseniz gerekmez) |

Kurulumdan sonra **yeni** bir PowerShell penceresi açıp kontrol edin:

```powershell
python --version
node --version
```

### 2. Projeyi indirin

Depo gizli olduğundan GitHub hesabınızla erişim izniniz olmalıdır. İlk `git clone`
sırasında GitHub giriş penceresi açılır.

```powershell
git clone https://github.com/Beyzadezandes/cv-uygulama.git
cd cv-uygulama
```

Alternatif: GitHub sayfasında **Code → Download ZIP** ile indirip klasörü açın ve PowerShell'i
o klasörde başlatın.

> Klasörü OneDrive dışında (ör. `C:\Projeler\cv-uygulama`) tutmanız önerilir; OneDrive
> eşitlemesi `.venv` ve `node_modules` içindeki binlerce dosyayı yükler ve veritabanını kilitleyebilir.

### 3. Tek komutla kurup başlatın

```powershell
.\baslat.bat
```

Bu betik ilk çalıştırmada her şeyi kendisi kurar:

1. `.venv` sanal ortamını oluşturur ve `requirements.txt` paketlerini yükler,
2. `.env` yoksa `.env.example` dosyasından kopyalar,
3. arayüz bağımlılıklarını (`ui\node_modules`) kurar ve arayüzü ayrı bir pencerede açar,
4. backend'i başlatır.

Açılan adresler (yalnızca bu bilgisayardan erişilebilir):

* Arayüz: http://127.0.0.1:5173
* API belgeleri (Swagger): http://127.0.0.1:8000/docs

Yalnızca backend'i başlatmak için: `.\baslat.bat -SadeceApi`. Kapatmak için açık pencerelerde
`Ctrl+C`'ye basın. Sonraki açılışlarda yine `.\baslat.bat` yeterlidir; kurulum adımları atlanır.

### 4. `.env` ayarları

`.env` dosyasını Not Defteri ile açın. Bu dosya kişisel anahtarlarınızı içerir ve
**GitHub'a gönderilmez** (`.gitignore`). Değişiklikten sonra uygulamayı yeniden başlatın.

| Ayar | Ne işe yarar | Zorunlu mu |
|---|---|---|
| `JOOBLE_API_KEY` | Türkiye ilanları; ücretsiz anahtar: https://jooble.org/api/about | Önerilir |
| `PROXY_URLS` | Kendi proxy'niz, ör. `http://kullanici:parola@sunucu:port` (virgülle birden fazla) | Hayır |
| `AUTO_COLLECT_QUERY` | CV'den türetilen aramalara eklenecek terimler, ör. `bilişim` | Hayır |
| `EMAIL_MODE`, `SMTP_*` | E-posta gönderimi; uygulama içinden de ayarlanabilir (aşağıya bakın) | Hayır |
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` | İlana özel CV/kapak yazısını dil modeliyle üretir (OpenAI uyumlu herhangi bir servis; aşağıya bakın). Boşsa yerel motor kullanılır | Önerilir |
| `CV_PDF_FONT`, `CV_PDF_FONT_BOLD` | PDF için Türkçe karakterli `.ttf` yazı tipi; boşsa sistemde otomatik aranır (Windows'ta Arial) | Hayır |

Proxy'leri arayüzdeki **Proxy & Kaynaklar** ekranından da ekleyebilirsiniz; orada eklenenler veritabanında
saklanır. Proxy yalnızca **sizin** tanımladığınız adreslerle kullanılır.

**E-posta gönderimi (uygulama içinden):** `.env` düzenlemek gerekmez. E-postalar (günlük ilan
özeti ve onaylanan başvurular) şu sırayla seçilen hesaptan gider:

1. **Kullanıcının kendi hesabı** — *Hesabım › E-posta gönderimi*: e-posta adresi ve uygulama
   parolası girilir, **Kaydet ve dene**'ye basılır. E-postalar kendi adresinden gider.
2. **Uygulama göndericisi** — *Yönetim Paneli › Uygulama e-posta göndericisi* (yalnızca uygulama
   sahibi): kendi hesabını bağlamayan herkes için kullanılır. Başvuru e-postalarında *Yanıtla*
   adresi kullanıcının kendi e-postasıdır; işverenin yanıtı adaya gider.
3. `.env` içindeki `EMAIL_MODE=smtp` + `SMTP_*` (eski kurulumlar ve barındırma platformları için).

Hiçbiri ayarlı değilse e-posta gönderilmez, `data/outbox` klasörüne kaydedilir.

- Gmail, Outlook/Hotmail, Yandex, iCloud ve Yahoo adreslerinde sunucu kendiliğinden bulunur;
  başka alan adlarında *Gelişmiş ayarlar*'dan SMTP sunucusu ve bağlantı noktası (587/465) girilir.
- **Gmail:** normal şifre çalışmaz. Google hesabında 2 adımlı doğrulamayı açın, ardından
  https://myaccount.google.com/apppasswords adresinden 16 haneli bir *Uygulama Şifresi* oluşturup
  forma yapıştırın.
- Kaydetmeden önce sunucuya bağlanılıp giriş denenir; hatalı adres/parola kaydedilmez.
- Parolalar veritabanında şifreli (Fernet) saklanır ve hiçbir yanıtta, ekranda gösterilmez.
  Kullanıcı silindiğinde kendi gönderici kaydı da silinir.

Sonra **Otomasyon & E-posta** ekranındaki **Günlük ilan özeti e-postası** kartında alıcı adresini ve
gönderim saatini (İstanbul saati) girip özeti etkinleştirin. **Yönetim Paneli › Bakım › E-posta
bağlantısını dene** uygulama göndericisine bağlanıp giriş yapar (e-posta göndermez).

Sunucuda `.env` ile kurmak isterseniz `scripts\eposta-ayarla.ps1` betiği adresi ve uygulama
şifresini sorup `.env` dosyasına yazar.

### 5. Hesaplar ve ilk giriş

Uygulamaya giriş yapmadan hiçbir ekran açılmaz. İki rol vardır:

| Rol | Kim | Erişim |
|---|---|---|
| **Kullanıcı** | Giriş ekranındaki **Kayıt ol** sekmesinden veya Google/LinkedIn ile kaydolan herkes | Kendi Ana CV'si, başvuruları, üretilen CV'leri, e-posta özeti ve **Hesabım** paneli |
| **Geliştirici (admin)** | Komut satırından oluşturulan veya bir geliştiricinin yetki verdiği hesap | Yukarıdakilere ek olarak **Yönetim Paneli**, **Proxy & Kaynaklar** ve ortak otomatik toplama ayarları |

Her kullanıcının verisi ayrıdır: bir kullanıcı başkasının CV'sini, başvurularını veya PDF'lerini
göremez. İlan listesi herkes için ortaktır; ilan üzerindeki ilerleme (analiz, seçim, başvuru
durumu) kişiye özeldir.

**İlk geliştirici hesabını oluşturun** (proje klasöründe, uygulama çalışırken de olur):

```powershell
.\.venv\Scripts\python -m jobmatch.manage admin-olustur
```

E-posta, ad ve parola sorulur; parola ekranda görünmez. Giriş sistemi eklenmeden önceki
verileriniz (Ana CV, başvurular, üretilen CV'ler) **ilk geliştirici hesabına aktarılır**, kaybolmaz.

Diğer komutlar:

| Komut | Ne yapar |
|---|---|
| `python -m jobmatch.manage kullanicilar` | Hesapları listeler |
| `python -m jobmatch.manage rol-ver <e-posta> admin` | Kayıtlı bir kullanıcıyı geliştirici yapar (`user` ile geri alınır) |
| `python -m jobmatch.manage parola-sifirla <e-posta>` | Unutulan parolayı değiştirir, açık oturumları kapatır |
| `python -m jobmatch.manage kurulum-kodu` | İlk yönetici için yeni kurulum kodu üretir (sahip yoksa) |

Kayıtları kapatmak için `.env` içinde `ALLOW_REGISTRATION=false` yapın; o zaman hesapları
yalnızca geliştiriciler açar.

**Yönetici olmak: kurulum kodu ve sahip onayı.**

- **İlk yönetici:** Henüz yönetici yokken uygulama her açılışta terminale tek kullanımlık bir
  **YÖNETİCİ KURULUM KODU** yazar (24 saat geçerli). Yönetici giriş adresinde
  (`http://127.0.0.1:8000/#/yonetim`) **İlk yöneticiyi kurulum koduyla belirle** formuna e-posta, parola ve bu kodu girin. Bu hesap
  uygulamanın **sahibi** olur. Kodu kaçırırsanız yenisini üretin:
  `python -m jobmatch.manage kurulum-kodu`. Kod veritabanında yalnızca özet olarak tutulur.
- **Sonraki yöneticiler:** Yönetici giriş adresindeki **Yönetici başvurusu** formundan veya **Hesabım ›
  Yönetici yetkisi** kartından başvurulur. Sahibin zilinde bildirim çıkar. Başvuruyu yalnızca
  sahip, **Yönetim Paneli › Yönetici başvuruları** kartından onaylar veya reddeder.
- Diğer yöneticiler başvuruları görebilir ama onaylayamaz. Yönetici yetkisi veremez ve sahibin
  hesabına dokunamaz.

**Yönetici modu.** Yönetim alanına (Yönetim Paneli, Proxy & Kaynaklar) yalnızca yönetici modunda
girilir. Parola, yönetici hesabının kendi parolasıdır ve bir kez sorulur:

- Yönetici girişi kullanıcı girişinden ayrı bir ekrandır (`…/#/yonetim`). Kullanıcı giriş
  kartının altındaki ayrı **Yönetici girişi** düğmesiyle ya da bu adresle açılır; ekran
  turuncu yönetici renklerine geçer. Normal kullanıcılar bu girişi kullanamaz.
- Yönetici hesabı parolasıyla giriş yaptığında (hangi giriş ekranından olursa olsun) yönetici
  modu kendiliğinden açılır; Yönetim Paneli'nde parola ikinci kez sorulmaz.
- Parola yalnızca Google/LinkedIn ile açılmış oturumlarda ya da yönetici modundan çıkıldıktan
  sonra bir kez daha sorulur.
- Yönetici modu oturum boyunca (en çok 7 gün) açık kalır; hareketsizlik zaman aşımı yoktur.
  Çıkış yapınca ya da **Yönetici modundan çık** düğmesiyle kapanır.

**Bildirimler.** Geliştiriciler üst çubuktaki zil simgesinden sistem olaylarını anında görür:

- Sunucu hataları (500), başarısız gönderimler, PDF üretim hataları
- Hatalı veya yarım kalan kaynak taramaları, otomatik toplamanın çökmesi
- Gönderilemeyen e-posta özetleri, art arda hatalı giriş nedeniyle kilitlenen hesaplar
- Yeni kayıtlar

Zil 20 saniyede bir yenilenir. Yeni hata ve uyarılar ekranda kısa bir uyarı olarak belirir;
izin verilirse masaüstü bildirimi olarak da gelir. Aynı olay 10 dakika içinde tekrarlanırsa tek
bildirimde sayılır. Yönetim Paneli'nde bildirim listesinin yanında **tüm kullanıcıların
etkinlikleri** de (başvurular, üretilen CV'ler, gönderimler) görülür.

### 6. İlk kullanım

**Giriş ve kayıt ekranı:** site açılınca önce giriş/kayıt kartı gelir; solda yaşayan kristal K
durur. Bu tarayıcıda hiç giriş yapılmadıysa kart **Kayıt ol** sekmesiyle açılır. Kayıt olunca
oturum kendiliğinden açılır. Google ve LinkedIn düğmeleri her zaman görünür; sunucuda anahtarları
yoksa pasif görünürler.

**Karşılama:** her girişten ya da kayıttan (e-posta, Google, LinkedIn) sonra ve oturum açıkken
her sayfa yüklemesinde (yenileme dahil) kristal K açılış animasyonu oynar; yalnızca yönetici
adresinden (`#/yonetim`) girişin hemen ardından doğrudan Yönetim Paneli açılır (ayak izleri yedi taşa basar, yıldızdan kapı silüeti açılır, K parçalanıp yeni
ışıkta yeniden kurulur). Hesabın ilk
girişinde ardından 4 adımlı rehber açılır: *Ana CV yükle → Otomatik ilan toplama → Eşleştirme & seçim → İnsan onayı &
ATS PDF*. **Geç** animasyonu, **Rehberi Atla** rehberi atlar; **Ana Sayfaya Başla** Genel Bakış'ı
açar. Profil menüsündeki ve Genel Bakış'taki **İzi Tekrar İzle** karşılamayı yeniden oynatır.
Rehberdeki yükleme, mevcut Referans Ana CV'yi asla değiştirmez; **Demo CV kullan** yalnızca Ana CV
yokken görünür. İşletim sisteminde "hareketi azalt" açıksa animasyon yerine son sahne gösterilir.

**Genel Bakış:** *Yeni gelen ilanlar* kartı son 3 günde gelen ilanları uyum puanına göre yüksekten
düşüğe sıralar; ilana tıklayınca ilan detayı açılır. *Etkinlikler* tıklanabilir: hazırlanan CV Onay
ekranını, onaylanan başvuru Üretilen CV'leri açar. Toplama turlarının canlı kayıt geçmişi yalnızca
yöneticilere, Yönetim Paneli'nde görünür (sunucu da yönetici girişi ister).

**Geri tuşu:** tarayıcının ya da telefonun Geri tuşu önce açık katmanı (karşılama, ilan detayları,
CV önizlemesi, bildirimler) kapatır, sonra bir önceki ekrana döner. Genel Bakış'ta uygulamadan
çıkmadan önce "tekrar Geri'ye basın" uyarısı çıkar.

Gezinme üstteki cam menü çubuğundan yapılır (sol menü yoktur): **Genel Bakış · Ana CV · İlanlar ·
Üretilen CV'ler · Otomasyon**. Alt ekranı olan başlıkların üzerine fareyle gelince menü açılır.
Genel Bakış'ın ortasındaki üç telemetri düğümü (Ana CV durumu, eşleşen ilan sayısı ve ortalama uyum,
hazır ATS PDF sayısı) gerçek verinizden hesaplanır ve tıklanınca ilgili ekrana götürür:

| Menü | Ekran | Ne yapılır |
|---|---|---|
| Genel Bakış | **Genel Bakış** | İlan sayısı, CV'ye uygun ilanlar, ortalama uyum puanı, son 7 günün grafiği, en uygun fırsatlar |
| İlanlar | **İlan bul** | Kaynak ve arama terimi seçimi, yeni ilan çekme ve CV'ye göre puanlama |
| İlanlar | **İncele & seç** | İlanlar tek tek, okunaklı bir sayfada; her ilanda **Seç** veya **Geç**. Kısayollar: ← → gezin, S seç, G geç |
| İlanlar | **Seçtiğim ilanlar** | Yalnızca seçtikleriniz; buradan ilana özel CV üretilir |
| Ana CV | **Referans Ana CV** | CV dosyası yükleme, ayrıştırılan bölümleri kontrol edip kaydetme |
| Üretilen CV'ler | **CV & Kapak Yazısı** | İlana özel CV ve kapak yazısı üretimi ve düzenlemesi |
| Üretilen CV'ler | **Üretilen CV'lerim** | İlana özel CV'lerin PDF'i: oluşturma, önizleme, indirme, yeniden üretme, silme |
| Üretilen CV'ler | **Onay ve Başvuru** | İnsan onayı ve ilanın kendi bağlantısından başvuru |
| Ayarlar (profil menüsü) | **Ayarlar** | Otomatik toplama zamanlayıcısı, AI seçim, günlük e-posta özeti, gelen kutusu. İlan seç ekranı ilk açılışta "E-posta ile bildirim almak ister misiniz?" diye bir kez sorar ve buraya yönlendirir |
| Yönetici | **Yönetim Paneli**, **Proxy & Kaynaklar** | Yalnızca yöneticiler |

Sağ üstte:

- **Seçtiklerim** kısayolu: fareyle üzerine gelince seçtiğiniz ilanlar açılır; oradan doğrudan CV
  üretebilir, ilanı açabilir veya listeden çıkarabilirsiniz.
- **Profil menüsü** (baş harfiniz): Hesabım, açık/koyu tema, dil modeli durumu ve **Çıkış yap**.

Seç/Geç kararları hesabınıza kaydedilir; başka kullanıcılar göremez. Tarayıcının **Geri** düğmesi
her zaman yalnızca bir adım geri gider (bir önceki ilan veya ekran). Filtreler, sıralama ve
kararlar korunur, hiçbir işlem geri alınmaz.

1. **Referans Ana CV** ekranından kendi CV'nizi yükleyin. PDF, Word (.docx), ODT, RTF ve TXT
   desteklenir; Türkçe ve İngilizce CV'ler ayrıştırılır (ayrıntı: "Desteklenen CV dosyaları").
   **İlk CV'niz** okunur okunmaz hesabınıza kaydedilir (rehberde ya da Ana CV ekranında); sayfadan
   ayrılsanız ya da çıkış yapsanız da yeniden yüklemeniz gerekmez. Kayıtlı bir Ana CV'niz varken
   yeni dosya yüklerseniz eskisinin üzerine sessizce yazılmaz: bölümleri kontrol edip **kaydedin**.
   Demo CV varken analiz demo bilgilere göre yapılır.
2. Otomatik toplama açılıştan birkaç saniye sonra ilk turu çalıştırır, sonra her
   `AUTO_COLLECT_INTERVAL_MINUTES` dakikada (varsayılan 15) tekrarlar. Arama terimleri CV'nizdeki
   son unvan ve ilk iki beceriden türetilir; `AUTO_COLLECT_QUERY` terimleri bunlara eklenir.
3. Her tur: çek → tekilleştir → analiz et → **seçildi / inceleme / elendi**. Sonuçları
   **Genel Bakış**, **İlanlar** ve **Ayarlar** ekranlarında görürsünüz.
4. **İlanlar › İncele & seç** ekranında ilanları okuyup beğendiklerinizi seçin. Seçtiğiniz ilan için
   **CV & Kapak Yazısı** ekranında ilana özel CV ve ön yazı üretin;
   Ana CV değişmez.
5. **Üretilen CV'lerim** ekranında ilanı ve dili seçip **PDF oluştur**'a basın; PDF'i önizleyip
   bilgisayarınıza indirin (ayrıntı: "Üretilen CV'lerim (PDF)").
6. Başvuru, **Onay ve Başvuru** ekranında **onayınızdan sonra** ilanın kendi bağlantısı üzerinden yapılır.

### Desteklenen CV dosyaları

| Biçim | Ayrıntı |
|---|---|
| PDF | Metin tabanlı PDF'ler. Yalnızca kopyalama/yazdırma kısıtlı (açma parolası olmayan) PDF'ler de açılır; parola korumalı PDF'te açık bir hata mesajı çıkar. Taranmış (görüntü) PDF'ten metin çıkarılamaz |
| Word (.docx) | Gövde, tablolar, **üst/alt bilgi**, içerik denetimleri (şablon alanları) ve **metin kutuları** okunur. Alt bilgideki iletişim bilgileri de algılanır |
| ODT | LibreOffice / Google Dokümanlar belgeleri |
| RTF | Türkçe karakterler dahil; `.doc` uzantısıyla kaydedilmiş RTF dosyaları da okunur |
| TXT / MD | Kodlama otomatik tanınır: UTF-8 (BOM'lu/BOM'suz), Not Defteri "Unicode" (UTF-16) ve ANSI (Türkçe Windows-1254); Windows satır sonları düzeltilir |
| Kariyer Kapısı "Kariyer Özeti" | kariyerkapisi.gov.tr'den indirilen özet dosyası (TXT) ayrıca tanınır: öğrenim, deneyim (bordro dönemleri tek deneyimde birleşir), program bilgileri → beceriler, projeler, seminer/eğitimler → sertifikalar. Bu dosyada ad, e-posta ve telefon **bulunmaz**; kimlik alanlarını elle doldurun. Ücret talebi ve "Diğer Bilgiler" hiçbir alana taşınmaz |
| Eski Word (.doc) | Desteklenmez; Word'de **Farklı Kaydet → .docx** ile dönüştürün |

En fazla dosya boyutu 10 MB'tır.

### Üretilen CV'lerim (PDF)

Her ilan için Ana CV'nizden uyarlanan özgeçmiş, gerçek bir PDF dosyası olarak üretilir ve saklanır.

* **İçerik:** mevcut ilana özel üretim kullanılır; Ana CV'nizdeki bilgiler ilana göre sıralanır ve
  öne çıkarılır, deneyim / beceri / sertifika **eklenmez**. PDF, **CV & Kapak Yazısı** ekranındaki
  metinden oluşur; orada yaptığınız düzenlemeler PDF'e yansır. Seçilen ilan için uyarlanmış içerik
  yoksa Ana CV'den otomatik hazırlanır.
* **Düzen:** ATS uyumlu tek sütun; tablo ve görsel yok. Sistemdeki Unicode yazı tipi (Windows'ta
  Arial) PDF'e gömülür, böylece Türkçe karakterler (ç, ğ, ı, İ, ö, ş, ü) her bilgisayarda doğru görünür.
  Bölümler: kişisel bilgiler, profesyonel özet, iş deneyimi, projeler, eğitim, teknik yetkinlikler,
  sertifikalar, diller, gönüllülük ve etkinlikler.
* **Dil:** *Otomatik* ilan metninin diline göre seçer. **İngilizce**'de bölüm başlıkları ve kalıplar
  İngilizce olur ("WORK EXPERIENCE", "Present"); içerik metni Ana CV'nizdeki dilde kalır, çeviri yapılmaz.
* **Liste:** ilan başlığı, şirket, oluşturma tarihi, dil, durum (**Oluşturuldu / Güncellendi / Başarısız**),
  dosya adı ve boyutu. Her satırda **Önizle**, **PDF indir**, **Yeniden üret** ve **Sil** düğmeleri vardır.
* **Dosya adı:** `CV_SirketAdi_IlanBasligi_YYYY-AA-GG.pdf` — Türkçe karakterler ve özel işaretler
  Windows/macOS/Linux için güvenli hale getirilir.
* **Saklama:** PDF'ler `data/generated_cvs/` klasöründe tutulur (git'e girmez) ve yeniden başlatmada
  korunur. Aynı ilan ve dil için tek kayıt tutulur; yeniden üretim kaydı günceller, çoğaltmaz.
  Dosya kaybolmuşsa indirme sırasında yeniden oluşturulur.
* **Uyarılar:** Ana CV bu PDF'ten sonra değişirse "yeniden üretebilirsiniz" uyarısı, CV metni
  düzenlenirse **PDF'i güncelle** bağlantısı çıkar.
* **Yeniden üret:** CV'yi güncel Ana CV'den baştan uyarlar; o ilan için **CV & Kapak Yazısı**
  ekranında yaptığınız elle düzenlemeler silinir (düğme önce onay ister).
* **Sil:** yalnızca PDF'i ve kaydını siler; Referans Ana CV ve başvuru kaydı korunur.
* Uygulamada oturum açma olmadığı için kayıtların kullanıcı kimliği `local`'dır.

### Sorun giderme

| Belirti | Çözüm |
|---|---|
| `python` / `npm` bulunamadı | Programı kurduktan sonra PowerShell'i kapatıp yeniden açın; Python kurulumunda PATH kutusu işaretli olmalı |
| "running scripts is disabled" | `.ps1` yerine `.\baslat.bat` kullanın (betiği yalnızca o çalıştırma için izinli başlatır) |
| `8000` veya `5173` portu kullanımda | Önceki pencerede uygulama hâlâ açık; o pencerede `Ctrl+C` yapın |
| Arayüz açılıyor ama veri yok | Backend penceresinin açık olduğundan emin olun (http://127.0.0.1:8000/health) |
| Bir kaynaktan ilan gelmiyor | **Otomasyon & E-posta** ekranındaki notlara bakın: kaynaklar asgari istek aralığına uyar, engelleyen siteler 6 saat, yanıt vermeyenler 1 saat beklenir |
| Jooble 0 ilan | `.env` içinde `JOOBLE_API_KEY` dolu mu kontrol edin |
| CV yüklendi ama alanlar boş veya karışık | Dosyayı kaydettiğiniz biçimi kontrol edin (yukarıdaki tablo). Kariyer Kapısı Kariyer Özeti'nde kimlik bilgileri yoktur; elle doldurun. Taranmış PDF yerine Word veya metin tabanlı PDF yükleyin |
| "Eski Word (.doc) biçimi desteklenmiyor" | Word'de **Farklı Kaydet → Word Belgesi (.docx)** ile kaydedip yeniden yükleyin |
| Üretilen CV "Başarısız" | Hata metni satırda görünür. "Yazı tipi bulunamadı" ise `.env` içine `CV_PDF_FONT=C:\yol\yazi-tipi.ttf` (Türkçe karakterli bir .ttf) ekleyin |
| PDF önizleme açılmıyor | Backend'i yeniden başlattıysanız sayfayı yenileyin; **PDF indir** ile dosyayı doğrudan açabilirsiniz |

Testleri çalıştırmak için: `.\.venv\Scripts\python.exe -m pytest -q`

Kaynak çekimini komut satırından denemek için:

```powershell
$env:SCRAPER_LIVE_ENABLED = 'true'; .\.venv\Scripts\python.exe -m jobmatch.sources.scraper remotive python 5
```

### Kaynaklar

| Kaynak | Tür | Not |
|---|---|---|
| `jooble` | JSON API | Türkiye için en iyi seçenek; ücretsiz `JOOBLE_API_KEY` gerekir, yoksa atlanır |
| `remotive`, `arbeitnow`, `remoteok` | JSON API | Anahtarsız; uzaktan/Avrupa ağırlıklı |
| `kariyer_kapisi` | JSON API | Kamu ilanları (kariyerkapisi.gov.tr); anahtarsız. Başlıklar genel olduğundan `AUTO_COLLECT_QUERY=bilişim` gibi bir terim ekleyin. KPSS sayfası ilanların ayrıntısını (ilan metni, kadrolar) da okur |
| `kariyer.net`, `iskur`, `isin_olsun` | HTML | Sayfa yapısına bağlıdır; `robots.txt` izin vermezse çekilmez. Kariyer.net ve İŞKUR yalnızca başlık verir; bu ilanlar en fazla **inceleme**ye düşer |
| `linkedin` | HTML | Varsayılan kapalı (`SCRAPER_ENABLE_LINKEDIN`); kullanım koşullarını kontrol edin |

API kaynakları proxy gerektirmez ve site tasarımı değişince kırılmaz. HTML kaynaklarında seçiciler
tutmazsa genel bağlantı kalıbı yedeği devreye girer; yine de 0 ilan dönerse scraper logunda
(`GET /logs/scraper`) nedeni yazar. Her kaynağın kendi kullanım koşulları geçerlidir.

### Gerçek zamanlı akış nasıl çalışır

| Konu | Davranış |
|---|---|
| Sürekli güncelleme | Zamanlayıcı her `AUTO_COLLECT_INTERVAL_MINUTES` dakikada bir çeker; panel 30 sn'de bir listeyi yeniler |
| Veritabanını güncelleme | Zaten kayıtlı ilan (kaynak + dış kimlik) tekrar eklenmez; başlık/şirket/yer/açıklama değiştiyse **yerinde güncellenir** (`updated_at`), her görülmede `last_seen_at` yenilenir |
| Yeniden analiz | İlan içeriği değişince önceki analiz eskimiş sayılır ve otomatik yeniden analiz edilir |
| Kaynak sınırları | Her API kaynağı için asgari istek aralığı (Jooble 1 sa — günlük kota aşılırsa 3 sa beklenir, Remotive 6 sa, Arbeitnow 15 dk, RemoteOK 30 dk, Kariyer Kapısı 1 sa); HTML kaynaklarında sorgu başına aralık (Kariyer.net 1 sa). Aralık dolmadan ağa çıkılmaz, önceki yanıt kullanılır. Engelleyen (403/429) siteler 6 saat, yanıt vermeyenler 1 saat beklenir. Ayarlama: `SOURCE_MIN_INTERVAL_MINUTES` |
| Proxy yedeği | Doğrudan bağlantı 429/403/5xx/zaman aşımı verirse aynı istek sizin proxy havuzunuzdan yeniden denenir (`SCRAPER_PROXY_FALLBACK`). 401/404 yeniden denenmez. Havuz boşsa çalışma raporunda `PROXY_URLS` ipucu görünür |
| Demo veri | Yalnızca bir kez yüklenir; gerçek ilan gelince otomatik silinir (`AUTO_PURGE_DEMO`). Elle: `POST /jobs/clear-demo` |
| Günlük düzen | Bugün çekilen ilanların tamamı seçilmeden/geçilmeden yeni **otomatik** çekim yapılmaz. Gece 00:00'dan (İstanbul) sonraki ilk döngüde **seçilmemiş** eski ilanlar (geçilenler ve hiç bakılmayanlar) silinir, yenileri çekilir; seçilen ve CV/başvuru hazırlanan ilanlar korunur. Kapatmak için `DAILY_JOB_CYCLE=false` |
| Elle çekim | İlan seç sayfasındaki (ve mobildeki) **Yeni ilan çek** düğmesi günlük beklemeyi atlar (`POST /jobs/fetch-now`, 2 dk'da bir); kaynakların asgari istek aralığı yine geçerlidir |
| Süresi geçmiş ilanlar | Son başvuru tarihi kaynaktan veya ilan metninden okunur (`expires_at`); süresi geçmiş ilanlar çekilmez. Kayıtlı ilanlar "Süresi geçmiş" / "Eski olabilir" (10 gündür kaynakta görünmeyen veya 45 günden eski) olarak işaretlenir; Seçtiklerim sayfasında süzülebilir |
| Türkçeye çevir | Yabancı dildeki ilanlarda **Türkçeye çevir** düğmesi ilanı dil modeliyle çevirir (`POST /jobs/{id}/translate`); çeviri saklanır, ikinci açılışta anında gelir. İlan metni değişirse çeviri sıfırlanır |
| Eski veritabanı | Yeni sütunlar açılışta otomatik eklenir; veri kaybı olmaz |

Önemli sınırlar: proxy yalnızca **sizin** tanımladığınız proxy'leri kullanır; `robots.txt`
yasaklıyorsa HTML kaynağı proxy ile de çekilmez; JavaScript ile yüklenen sayfalar HTML
kaynaklarında 0 ilan verebilir — bu durumda API kaynaklarını (özellikle Jooble) kullanın.

## Elle kurulum (macOS / Linux veya betiksiz)

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env                       # ayarları düzenleyin
.venv/bin/python -m jobmatch                # = uvicorn jobmatch.main:app, 127.0.0.1:8000
```

Arayüz (ayrı terminalde):

```bash
cd ui && npm install && npm run dev        # http://127.0.0.1:5173 (API isteklerini 8000'e yönlendirir)
```

Tek sunucudan servis etmek isterseniz `cd ui && npm run build` ile `ui/dist` üretin; FastAPI bunu
http://127.0.0.1:8000/ adresinden sunar. OpenAPI şeması: `/openapi.json`.

## Veri modelleri

| Varlık | Alanlar |
|---|---|
| `base_cv` | `id, full_name, contact_info, summary, education, experience, projects, skills, certifications, languages, activities, updated_at` |
| `job_postings` | `id, source, external_id, title, company, location, employment_type, description, apply_url, content_hash, status, created_at` |
| `job_analyses` | `id, job_id, match_score, matched_skills, gap_skills, fit_summary, recommended_action, created_at` |
| `job_selections` | `id, job_id, verdict, match_score, rank, reasons, matched_skills, gap_skills, provider, model, created_at` |
| `scrape_runs` | `id, started_at, finished_at, mode, sources, query, requested, fetched, inserted, duplicates, errors, status, trigger, analyzed, selected` |
| `tailored_applications` | `id, job_id, tailored_cv_text, tailored_cv_structured, cover_letter, grounding_audit, approval_status, approved_at` |
| `dispatch_logs` | `id, application_id, channel, recipient_or_endpoint, delivery_status, response_payload, dispatched_at` |
| `generated_cvs` | `id, user_id, job_id, application_id, company, job_title, language, status, pdf_path, error, source_fingerprint, base_cv_fingerprint, created_at, updated_at` — (`user_id`, `job_id`, `language`) tekildir |

`status` değerleri: `new | analyzed | tailored | approved | submitted | skipped | error`
`recommended_action`: `strong_apply | tailor_and_review | skip`
`approval_status`: `pending | approved | rejected`
`channel`: `email | ats_api | manual_portal` · `delivery_status`: `queued | sent | failed`
`verdict`: `selected | review | rejected` · `trigger`: `manual | auto | selection`
`generated_cvs.status`: `generated | updated | failed` · `language`: `tr | en`

## API uçları

| Uç | Açıklama |
|---|---|
| `POST /scrape` | Kaynaklardan ilan çeker, (kaynak + dış kimlik) ve `content_hash` ile tekilleştirir, yalnızca **yeni** ilanları döndürür, isteğe bağlı analiz yapar |
| `POST /analyze` | Ana CV'ye göre `match_score` / `gap_skills` / `recommended_action` üretir |
| `POST /select-jobs` | Toplanan ilanları Ana CV'ye uygunluğa göre `selected / review / rejected` olarak seçer |
| `GET /selections` · `GET /selections/{job_id}` | Seçim kararları listesi / tek ilan kararı |
| `GET /auto-collect` · `PUT /auto-collect` | Otomatik toplama durumu ve kalıcı ayarlar (zamanlayıcıyı başlatır/durdurur) |
| `POST /auto-collect/run` · `GET /auto-collect/runs` | Toplama + analiz + seçim döngüsünü elle çalıştırır / canlı kayıt geçmişi (yalnızca yönetici modu) |
| `POST /tailor` | İlana özel ATS CV + kapak yazısı + `grounding_audit` üretir |
| `POST /approve-dispatch` | Onay doğrulaması ve e-posta / ATS / manuel portal aktarımı |
| `GET /logs` | Aktarım logları · `GET /logs/scraper` scraper logları |
| `GET /base-cv` · `PUT /base-cv` | Referans Ana CV okuma / güncelleme |
| `POST /base-cv/upload` | CV dosyasını (PDF, DOCX, ODT, RTF, TXT/MD; en fazla 10 MB ve 120.000 karakter) okuyup ayrıştırır; **kaydetmez** (arayüz ilk CV'yi hemen `PUT /base-cv` ile kaydeder) |
| `POST /admin/smtp-test` | Uygulama göndericisine bağlanıp giriş yapar; e-posta göndermez (yönetici) |
| `GET/PUT/DELETE /admin/email-sender` | Uygulama geneli e-posta göndericisi (yazma: yalnızca uygulama sahibi; PUT önce girişi dener) |
| `GET/PUT/DELETE /email-sender` | Kullanıcının kendi e-posta gönderici hesabı (PUT önce girişi dener) |
| `POST /email-sender/test` | Kullanıcının kayıtlı gönderici hesabına giriş dener; e-posta göndermez |
| `GET /generated-cvs` | Üretilen CV'lerin listesi (dosya adı, boyut, "profil değişti" uyarıları dahil) |
| `POST /generated-cvs` | `{job_id, language: auto/tr/en, retailor}` ile ilana özel CV'yi PDF olarak üretir veya günceller |
| `POST /generated-cvs/{id}/regenerate` | `retailor=true`: güncel Ana CV'den yeniden uyarlar · `false`: mevcut metinle PDF'i yeniler |
| `GET /generated-cvs/{id}/pdf` | PDF'i önizleme için (`download=false`, inline) veya indirme için (`download=true`) döndürür |
| `DELETE /generated-cvs/{id}` | Yalnızca PDF'i ve kaydını siler |
| `GET /jobs` · `GET /jobs/{id}` | İlan listesi ve detayı (her ilanda kullanıcının `pick` kararı) |
| `POST /base-cv/demo` | Sentetik örnek Ana CV yükler; yalnızca Ana CV yoksa (kendi Ana CV'niz varsa 409, asla üzerine yazılmaz) |
| `POST /jobs/fetch-now` | Yeni ilanları hemen çeker (her kullanıcı; 2 dk'da bir) |
| `POST /jobs/{id}/translate` | İlanı Türkçeye çevirir; çeviri saklanır (`cached: true` ise anında döner) |
| `PUT /jobs/{id}/pick` | `{decision: "picked" \| "passed" \| ""}`: ilanı seçer, geçer veya kararı geri alır (kişiye özel) |
| `GET /proxy` · `GET /proxy/stats` | Proxy havuzu durumu ve toplu istatistik |
| `POST /proxy` · `DELETE /proxy/{url}` | Havuza proxy ekleme / çıkarma (panelden yönetim) |
| `POST /proxy/{url}/validate` · `POST /proxy/health-check` | Tek proxy / tüm havuz sağlık kontrolü |
| `POST /proxy/{url}/toggle` · `PATCH /proxy/settings` | Etkinlik, rotasyon stratejisi, doğrudan bağlantı izni |
| `GET /health` · `GET /sources` | Sağlık durumu ve kaynak listesi |
| `GET /kpss/profile` · `PUT /kpss/profile` | KPSS puanları ve başvuru şartı bilgileri (tüm alanlar isteğe bağlı; kullanıcıya özel) |
| `GET /kpss/jobs` | Yalnızca KPSS / EKPSS isteyen ilanlar; her biri için karar, puan, şart listesi ve karşılanmayan şartların gerekçeleri (`?verdict=uygun\|kontrol\|uygun_degil`) |
| `POST /kpss/collect` | Kariyer Kapısı'ndan kamu ilanlarını çeker, en çok 12 ilanın ayrıntısını okur, yalnızca KPSS isteyenleri kaydeder (kaynağın istek aralığına uyulur) |
| `POST /kpss/check` | Yapıştırılan ilan / kadro metnini kaydetmeden değerlendirir (ör. ÖSYM tercih kılavuzu nitelikleri) |

## Güvenlik ve doğruluk kuralları

1. **Ana CV değişmezdir.** Eğitim, mezuniyet tarihi, unvan, proje, staj/iş deneyimi, sertifika ve
   teknik yetkinlikler uydurulamaz, abartılamaz veya değiştirilemez.
2. **Yalnızca gerçek vurgu.** Deneyim/proje/beceriler ilan anahtar kelimelerine göre yeniden
   sıralanır ve ifade edilir; bölüm bütünlüğü ve tarih doğruluğu korunur.
3. **Boşluk şeffaflığı.** Ana CV'de olmayan ilan gereksinimleri `gap_skills` olarak raporlanır;
   hiçbir koşulda uydurulmaz.
4. **İnsan onayı zorunluluğu.** `POST /approve-dispatch` çağrısı `approval_confirmed=true` ve
   güncel `content_fingerprint` olmadan dış gönderim yapmaz. Panelde onay kutusu işaretlenmeden
   gönderim düğmesi etkinleşmez.
5. **Çift denetimli CrowdAI çıktısı.** Modelin "eşleşti" dediği her yetkinlik Ana CV metninde
   doğrulanır; doğrulanamayanlar `gap_skills`’e taşınır. İçerik üretiminde doğrulama
   başarısızsa yerel deterministik üretime düşülür.
6. **Yalnızca yerel erişim.** Sunucu yalnızca `127.0.0.1`'i dinler. Tarayıcıda açık başka bir
   web sitesi API'yi kullanamaz: izinli arayüz adresleri dışından gelen istekler (`Origin`)
   ve tarayıcının "başka site" olarak işaretlediği değiştirici istekler `403` ile, yabancı
   `Host` başlıkları (DNS rebinding) `400` ile reddedilir. `CORS_ALLOW_ORIGINS` içindeki `*`
   yok sayılır; ek bir arayüz adresi gerekirse tam adres yazılır.
7. **Giriş zorunlu, veriler kişiye özel.** Giriş/kayıt dışındaki tüm uçlar oturum ister (`401`).
   Parolalar `scrypt` ile tuzlanarak özetlenir; oturum anahtarı `HttpOnly` ve `SameSite=Strict`
   çerezde tutulur, veritabanında yalnızca özeti saklanır; oturumlar 7 gün sonra sona erer.
   Art arda 5 hatalı giriş 15 dakika engellenir. Yönetim, proxy, outbox ve ortak toplama
   ayarları yalnızca geliştirici rolüne açıktır (`403`). Kullanıcıya ait kayıtlar başka bir
   hesaptan kimlik numarasıyla da açılamaz (`404`).
8. **Saldırı yüzeyi sınırlı.** İstek gövdesi dosya yüklemelerinde 12 MB, diğer isteklerde 2 MB ile
   sınırlıdır (aşılırsa `413`, gövde belleğe alınmaz). Proxy havuzuna bulut meta veri servisi
   (`169.254.169.254`), bağlantı-yerel ve belirsiz adresler eklenemez. Yayında (`APP_ENV=production`)
   `/docs`, `/redoc` ve `/openapi.json` kapalıdır (`ENABLE_API_DOCS=true` ile açılır). Ayrıntılı
   saldırı testi sonuçları: [GUVENLIK_RAPORU.md](GUVENLIK_RAPORU.md).
9. **Varsayılan olarak kapalı.** Canlı çekim (`SCRAPER_LIVE_ENABLED`), LinkedIn, gerçek e-posta
   (`EMAIL_MODE=smtp`), özel ağ ATS uç noktaları ve otomatik toplama zamanlayıcısı
   (`AUTO_COLLECT_ENABLED`) varsayılan olarak devre dışıdır.
10. **Seçim kararı doğrulanır.** Otomatik seçimde modelin `selected` kararı yerel puan eşiğini
   geçmiyorsa düşürülür; modelin yetenlik listeleri ve gerekçesi Ana CV'ye karşı denetlenir.
   Ayrıntılar için aşağıdaki "Otomatik ilan toplama" bölümüne bakınız.

## Otomatik ilan toplama ve yapay zekâ destekli seçim

Sistem artık ilanları **elle değil, periyodik olarak** toplayıp Referans Ana CV'ye göre
seçebilir. Zamanlayıcı FastAPI uygulamasının yaşam döngüsüne bağlıdır: uygulama açılınca
etkinse kendiliğinden devam eder, kapanırken durur.

| Yetenek | Nerede |
|---|---|
| Kaynak / sorgu / limit / periyot ayarları | `PUT /auto-collect` · panel "Otomasyon & E-posta" ekranı |
| Canlı çekim açık-kapalı | `AutoCollectConfig.live` — **canlı çekim için `SCRAPER_LIVE_ENABLED=true` da gerekir**; ortam anahtarı kapalıyken yalnızca kayıtlı ilanlar işlenir |
| Analiz ve seçim açık-kapalı | `AutoCollectConfig.analyze` / `.select` |
| Elle tetikleme | `POST /auto-collect/run` · panel "Şimdi Çalıştır" |
| Canlı kayıt geçmişi (Yönetim Paneli) | `GET /auto-collect/runs` · `scrape_runs` tablosu |
| Kalıcı ayarlar | `app_settings` tablosu (`auto_collect` anahtarı) |
| Seçim kararları | `job_selections` tablosu · `GET /selections` |

### Karar modeli

Her ilan `selected`, `review` veya `rejected` olarak sınıflandırılır:

* `selected` → uygun; panelde öne çıkarılır, ilan `skipped` olmaktan çıkar,
* `review` → kararsız; insan incelemesi bekler,
* `rejected` → uyumsuz; ilan `skipped` olarak işaretlenir (istenirse `apply=false` ile yalnızca
  kayıt tutulur).

Eşikler `min_score` ve `review_score` ile belirlenir: puan `min_score` üstündeyse `selected`,
`review_score` üstündeyse `review`, altındaysa `rejected`.

### Doğrulama katmanı (uydurma koruması)

1. **Sunulan ilan kümesi sınırı.** Model yalnızca sunucuda verilen `job_id` değerleri hakkında
   karar verebilir; listede olmayan kimlik yok sayılır.
2. **Eşik koruması.** Model `selected` dese bile yerel analiz puanı `min_score` altındaysa karar
   düşürülür; yerel puandan yüksek puanı `selected` ilan etmesi engellenir.
3. **Yetenlik doğrulaması.** Modelin `matched_skills` / `gap_skills` listeleri yerel analizin Ana
   CV'ye karşı doğruladığı maddelerle kesişir; model yeni yetkinlik uyduramaz.
4. **Gerekçe denetimi.** Model gerekçesi Ana CV'de bulunmayan bir yetkinlik içeriyorsa gerekçe
   düşürülür, yerine "doğrulanamadı" notu ve yerel analiz gerekçesi yazılır.
5. **Deterministik yedek.** CrowdAI yapılandırılmamışsa veya hata verirse kararlar yerel
   deterministik motorla (`deterministic-v1`) verilir; panelde hangi sağlayıcının kullanıldığı
   görünür.

## KPSS atama

Menüdeki **KPSS Atama** bölümü genel ilan akışından ayrıdır ve iki sayfadan oluşur.

**KPSS ilanları** — Yalnızca KPSS (veya EKPSS) puanı isteyen kamu ilanları listelenir. Sayfa
açıldığında son çekimin üzerinden 60 dakika geçtiyse Kariyer Kapısı API'sinden ilanlar kendiliğinden
yenilenir; **Kamu ilanlarını yenile** düğmesiyle de çekilebilir. Kariyer Kapısı'nda iki arama yapılır
("KPSS" araması ve tüm aktif ilanlar). Liste yanıtında başvuru şartları bulunmadığı için her
yenilemede en çok 12 ilanın **ayrıntısı** da okunur (ilan detay sayfasının kullandığı
`ilan/GetIlanPreviewPublic` ve `altilan/GetAltIlanInfoByIlanIdPublic` uçları: ilan metni, kadrolar,
kontenjanlar ve "Değerleme puanı: KPSS (%100)" gibi değerleme aşamaları); önce "KPSS" aramasında
çıkanlar okunur. Ayrıntısı okunan ilanın açıklamasına "İlan ayrıntısı (Kariyer Kapısı):" bölümü
eklenir; ayrıntısı okunup KPSS istemediği görülen ilan hatırlanır ve yeniden istenmez. Yalnızca KPSS
araması sonucunda gelen ya da metninde KPSS / EKPSS / merkezi atama geçen ilanlar kaydedilir.
Kaynağın asgari istek aralığı (1 saat) dolmadan listeye ağdan çıkılmaz; `SCRAPER_LIVE_ENABLED=false`
iken hiçbir dış istek atılmaz. Bu sayfanın kaydettiği ilanlar
günlük düzende "incelenmeyi bekleyen" sayılmaz, yani otomatik çekimi durdurmaz.

**KPSS bilgilerim** — Tüm alanlar isteğe bağlıdır:

| Bilgi | Kullanıldığı şart | Boşsa |
|---|---|---|
| KPSS puanları (puan türü, puan, sınav yılı) | Puan türü, asgari puan, sınav yılı | "Bilgi eksik" |
| Cinsiyet | "Yalnızca kadın / erkek adaylar", cinsiyete göre boy şartı | "Bilgi eksik" |
| Doğum tarihi | Yaş (son başvuru tarihine göre) | "Bilgi eksik" |
| Eğitim düzeyi, bölüm | Lisans / önlisans / ortaöğretim, "üst öğrenim mezunu olmamak", bölüm şartı | Ana CV'den okunur |
| Askerlik durumu | "Askerlikle ilişiği olmamak", "askerliğini yapmış olmak" (erkek adaylar) | "Bilgi eksik" |
| Sürücü belgesi | "B sınıfı sürücü belgesi" | Ana CV'den okunur |
| Boy, ikamet ili, YDS / YÖKDİL | Güvenlik / zabıta boy şartı, "… ilinde ikamet", yabancı dil puanı | "Bilgi eksik" (YDS Ana CV'den) |

Bilgiler kullanıcı hesabına özel saklanır (`app_settings` › `kpss_profile@<kullanıcı>`).
Değerlendirme sunucuda kurallarla yapılır; dil modeline veya dışarıya gönderilmez. Ana CV yalnızca
okunur, değiştirilmez.

Aynı sayfadaki **İlan veya kadro metniyle kontrol et** kartına ÖSYM merkezi atama tercih
kılavuzundaki kadro nitelikleri ya da bir kurum duyurusu yapıştırılabilir; metin kaydedilmez.

### Şart sonuçları ve puan

Her şart için dört sonuçtan biri gösterilir; ilandaki ilgili cümle gerekçe olarak alıntılanır:

| Sonuç | Anlamı |
|---|---|
| Karşılıyorsunuz | Şart karşılanıyor |
| Karşılamıyorsunuz | Şart karşılanmıyor (ör. "İlan yalnızca kadın adaylara açık; profilinizdeki cinsiyet: Erkek") |
| Bilgi eksik | Profilde gereken bilgi yok |
| Kontrol edin | Metin kesin karar için yeterli değil (ör. bölüm adı birebir eşleşmedi, kadrolar cinsiyete göre ayrılmış) |

İlanın KPSS uygunluk puanı (0–100):

- Karşılanmayan bir şart varsa ilan **Uygun değilsiniz** olarak işaretlenir (puan 0).
- Asgari puan biliniyorsa: `60 + (puanınız − asgari puan) × 2` (en çok 100).
- Asgari puan yazmıyorsa puanınızın kendisi (50–100 arasına sıkıştırılır); puan girilmemişse 50.
- Bilgisi eksik her şart 8, kontrol gerektiren her şart 5 puan düşürür (en az 10).

Puan türü ilanda yazmıyorsa eğitim düzeyine göre olağan tür varsayılır (lisans → P3, önlisans → P93,
ortaöğretim → P94) ve sonuç "Kontrol edin" olur.

### Sınırlar

- Şartlar ilan metninden kurallarla okunur; başvurmadan önce ilanın tamamını kurumun sayfasından okuyun.
  Ayrıntısı henüz okunmamış Kariyer Kapısı ilanlarında yalnızca liste bilgisi (başlık, kurum, ilan
  türü, tarihler) bulunduğundan çoğu zaman yalnızca KPSS şartı görünür ve ilan "Kontrol edin" olarak
  işaretlenir; sonraki yenilemelerde ayrıntısı okunur.
- Kariyer Kapısı API'si yurt dışı bağlantıları kesebilir; bu durumda ilanlar ve ayrıntıları
  alınamaz, sayfada uyarı gösterilir.
- ÖSYM merkezi atama (KPSS tercih) kılavuzları PDF olarak yayımlanır ve bir API'si yoktur; kadro
  niteliklerini **İlan veya kadro metniyle kontrol et** kartına yapıştırarak değerlendirin.

## Proxy entegrasyonu

| Yetenek | Nerede |
|---|---|
| Proxy ekleme / çıkarma (çalışma zamanında) | `POST /proxy`, `DELETE /proxy/{url}` · panelde "Proxy ekle" |
| Adres normalizasyonu | `host:port`, `http://host:port`, `socks5://kullanici:sifre@host:port` |
| Sağlık kontrolü & tek proxy doğrulama | `POST /proxy/health-check`, `POST /proxy/{url}/validate` |
| Rotasyon stratejileri | `random`, `round_robin`, `least_failures` (`PROXY_ROTATION_STRATEGY`) |
| 403/429 otomatik rotasyonu | Engel yanıtında proxy devre dışı bırakılır, sıradaki denemede başka proxy kullanılır |
| Jitter + üstel backoff | `SCRAPER_MIN/MAX_DELAY_SECONDS`, `SCRAPER_BACKOFF_BASE_SECONDS` |
| IP sızıntısı koruması | `PROXY_ALLOW_DIRECT=false` → trafik yalnızca proxy üzerinden akar |
| Kalıcı istatistik & proxy listesi | `app_settings` tablosu (`PROXY_PERSIST_STATS=true`) |

Havuzdaki proxy'ler `PROXY_URLS` ortam değişkeninden **ve** panelden eklenenlerden birleşerek
oluşur; panelde eklenenler veritabanında saklanır ve yeniden başlatmada korunur. SOCKS proxy
desteklenebilir ancak ayrıca `pip install httpx-socks` gerekir (yoksa doğrulamada açık hata
mesajı verilir).

### Webshare entegrasyonu

Webshare hesabındaki proxy listesi sisteme iki kanaldan bağlanabilir:

1. **Ortam değişkeni (önerilen).** `.env` dosyasında:

   ```bash
   PROXY_URLS=http://<kullanici-adi>:<parola>@p.webshare.io:80
   PROXY_ALLOW_DIRECT=false
   ```

   `p.webshare.io` Webshare'in Backbone / Rotating Proxy Endpoint adresidir ve hesaptaki
   listenin tamamına tek bir giriş noktası olarak hizmet eder. Alternatif portlar:
   `1080`, `3128` veya `9999-29999` arası.

2. **Panel.** "Proxy & Kaynaklar → Proxy ekle" kutusuna tam adres yazılır
   (`http://kullanici:parola@p.webshare.io:80`); adres `app_settings` tablosunda saklanır ve
   yeniden başlatmada korunur.

| Webshare yeteneği | Sistemdeki karşılığı |
|---|---|
| Proxy listesi / Backbone adresi | Havuza tek giriş (`p.webshare.io:80`) |
| IP rotasyonu | Kullanıcı adına `-rotate` eklenir: `http://<kullanici>-rotate:<parola>@p.webshare.io:80` |
| Ülke hedefleme | Kullanıcı adına ülke kodu: `<kullanici>-tr-rotate` (desteklenen planlar) |
| Sticky oturum | Kullanıcı adına sayı: `<kullanici>-1234` |
| Kimlik doğrulama | `http://kullanici:parola@host:port` biçiminde havuza alınır |
| Engel (403/429) | Proxy devre dışı bırakılır, sıradaki denemede başka proxy seçilir |

**Güvenlik notları**

* `PROXY_ALLOW_DIRECT=false` iken trafik **hiçbir koşulda** doğrudan bağlantıya düşmez;
  kullanılabilir proxy yoksa istek hata ile sonlanır (IP sızıntısı olmaz).
* Proxy parolaları API yanıtlarında, panelde ve scraper loglarında maskelenir
  (`masked_url` alanı). Panel işlemleri (doğrula / kaldır / etkin-pasif) maskeli adresle
  yapılır; sunucu bunu gerçek havuz kaydına çözer (`ProxyPool.resolve`).
* `.env` dosyası `.gitignore` içindedir; kimlik bilgileri depoya girmez.
* **Ayar önceliği:** `PROXY_URLS` ve `PROXY_ALLOW_DIRECT` ortam değişkenleri **ilk kurulumda**
  temel değerleri belirler. Panelden yapılan değişiklikler `app_settings` tablosunda saklanır
  ve yeniden başlatmada **panel değerleri kazanır**. Ortam değişkenini değiştirdikten sonra
  etkinleştirmek için aynı ayarı panelden de güncellemeniz gerekir.

## Testler

```bash
.venv/bin/python -m pytest        # Windows: .\.venv\Scripts\python.exe -m pytest
```

416 test: yetenlik taksonomisi, deep link normalizasyonu, yerel/CrowdAI analiz ve halüsinasyon
denetimi, Ana CV bütünlüğü, grounding kayıtları, proxy havuzu (normalizasyon, rotasyon
stratejileri, doğrulama, kalıcılık, IP sızıntısı koruması), otomatik toplama yaşam döngüsü ve
seçim mantığı (eşik kovaları, uydurma koruması, `skipped` işaretleme), içerik tekilleştirme,
uçtan uca API + onay akışı, CV dosya biçimleri (TXT kodlamaları, Word şablon öğeleri, ODT, RTF,
şifreli PDF), Kariyer Kapısı Kariyer Özeti ve PDF üretimi (Türkçe karakter, önizleme/indirme,
yeniden başlatma sonrası erişim, yol güvenliği, silme), KPSS şart çıkarma ve uygunluk değerlendirmesi
(cinsiyet, yaş, puan türü, asgari puan, sınav yılı, eğitim, bölüm, askerlik, ehliyet, boy, ikamet, YDS,
EKPSS), Kariyer Kapısı ilan ayrıntısı okuma ve KPSS uçları. Testlerde yalnızca sentetik veri kullanılır.

## Klasör düzeni

```
cv-uygulama/
├── baslat.bat                 Tek tıkla kurulum + başlatma (Windows)
├── scripts/baslat.ps1         baslat.bat'ın çalıştırdığı PowerShell betiği
├── jobmatch/                  Backend (Python paketi)
│   ├── main.py                FastAPI uygulaması: router'lar, /docs, /openapi.json
│   ├── __main__.py            `python -m jobmatch` ile sunucuyu başlatır
│   ├── demo_data.py           Demo Ana CV ve demo ilanlar
│   ├── api/
│   │   ├── dependencies.py    Paylaşılan depo, scraper, toplayıcı, özet zamanlayıcısı
│   │   └── routers/           jobs, kpss, analysis, automation, tailoring, approval,
│   │                          digest, logs, base_cv, generated_cvs, system
│   ├── core/
│   │   ├── config.py          Ortam değişkeni ayarları (.env)
│   │   ├── models.py          Pydantic sözleşmesi (varlıklar + istek/yanıt gövdeleri)
│   │   ├── storage.py         SQLite depolama katmanı
│   │   └── utils.py           Metin/zaman/özet yardımcıları
│   ├── cv/
│   │   ├── parser.py          PDF/Word/ODT/RTF/metin CV ayrıştırma (Türkçe + İngilizce)
│   │   ├── kariyer_ozeti.py   Kariyer Kapısı "Kariyer Özeti" dökümü okuyucusu
│   │   ├── skills.py          Beceri taksonomisi ve eş anlamlılar
│   │   ├── analyzer.py        Eşleştirme analizi: match_score, matched/gap skills
│   │   ├── tailoring.py       İlana özel ATS CV + kapak yazısı + grounding denetimi
│   │   ├── pdf_export.py      ATS uyumlu PDF çıktısı (fpdf2, gömülü Unicode yazı tipi)
│   │   └── generated_cvs.py   Üretilen CV'ler: üretim, saklama, güvenli dosya yolu, silme
│   ├── sources/
│   │   ├── scraper.py         Çekim servisi: proxy, jitter, backoff, istek aralıkları, dedup
│   │   ├── html_sources.py    HTML kaynak adaptörleri (Kariyer.net, İŞKUR, İşin Olsun)
│   │   ├── api_sources.py     JSON API kaynakları (Jooble, Remotive, Arbeitnow, RemoteOK, Kariyer Kapısı)
│   │   ├── proxy_pool.py      Proxy havuzu: sağlık kontrolü, rotasyon, cooldown, maskeleme
│   │   └── deep_links.py      Başvuru bağlantısı normalizasyonu
│   ├── kpss/
│   │   ├── requirements.py    İlan metninden KPSS şartlarını çıkarır (puan türü, yaş, cinsiyet…)
│   │   └── eligibility.py     Şartları KPSS bilgileri + Ana CV ile karşılaştırır ve puanlar
│   ├── automation/
│   │   ├── collector.py       Periyodik toplama: çek → analiz et → seç
│   │   ├── selection.py       CV'ye uygunluğa göre seçim (seçildi / inceleme / elendi)
│   │   ├── digest.py          İstanbul saatine göre günlük e-posta özeti
│   │   └── dispatch.py        Onaylı aktarım: e-posta / ATS / manuel portal paketi
│   └── integrations/
│       └── crowdai.py         OpenAI uyumlu CrowdAI istemcisi
├── ui/                        React + TypeScript arayüz (Vite)
│   └── src/                   App, components/, hooks/, lib/, services/api.ts, types/
├── mobile/                    Android / iOS uygulaması (Flutter)
├── tests/                     pytest testleri
├── docs/
│   ├── MOBIL.md               Mobil uygulamayı çalıştırma
│   ├── KILAVUZ.md             Bu kılavuz: ayrıntılı kurulum ve teknik başvuru
│   ├── YAYIN.md               Render / Railway'e yayına alma
│   ├── KARAKTERLER.md         Karakter görsellerinin istemleri
│   └── images/                README görselleri (logo, ekran görüntüleri)
├── data/                      SQLite veritabanı, outbox ve generated_cvs/ PDF'leri (git'e girmez)
├── Dockerfile, render.yaml,   Yayına alma dosyaları (platformlar bunları kök klasörde arar)
│   railway.json
├── requirements.txt           Python bağımlılıkları
├── pyproject.toml             Proje bilgisi ve pytest ayarları
├── CLAUDE.md                  Proje kuralları
└── .env.example               Ayar şablonu: değer içermez, git'te durur (.env git'e girmez)
```

## Google ve LinkedIn ile giriş

Giriş ekranında **Google ile devam et** ve **LinkedIn ile devam et** düğmeleri bulunur. Bir
sağlayıcının düğmesi, `.env` içine o sağlayıcının istemci kimliği ve sırrı girilince görünür.
Girilmezse e-posta ve parolayla giriş her zamanki gibi çalışır.

Nasıl çalışır:

- Standart OpenID Connect yetkilendirme kodu akışı kullanılır. İstemci sırrı yalnızca sunucuda
  kalır. Sağlayıcıdan yalnızca ad, e-posta, e-postanın doğrulanıp doğrulanmadığı ve kimlik
  numarası okunur. Erişim anahtarı saklanmaz.
- Sahte girişleri engellemek için tek kullanımlık, 10 dakika geçerli bir `state` değeri hem
  sunucuda hem tarayıcı çerezinde tutulur ve ikisi eşleşmelidir. Google'da ayrıca PKCE kullanılır.
- **Hesap eşleştirme:** Sağlayıcı hesabı daha önce bağlandıysa aynı hesap açılır. Bağlı değilse
  ve sağlayıcının **doğruladığı** e-posta adresiyle kayıtlı bir hesap varsa, sağlayıcı hesabı ona
  bağlanır. Hiç hesap yoksa (kayıtlar açıksa) yeni bir **kullanıcı** hesabı açılır. Doğrulanmamış
  e-postayla giriş reddedilir.
- Google/LinkedIn ile açılan hesabın parolası yoktur. Yönetici başvurusu ve yönetici modu parola
  ister. Bu yüzden **Hesabım › Parola belirle** ile önce bir parola belirlenir.
- Google/LinkedIn ile giriş hiçbir zaman doğrudan yönetici yetkisi vermez.

**Google kurulumu** (ücretsiz):

1. [Google Cloud Console](https://console.cloud.google.com/)'da bir proje oluşturun.
2. **Google Auth Platform › Branding** bölümünde uygulama adını ve destek e-postasını girin.
   **Audience** bölümünde *External* seçin. Uygulama "Testing" durumundayken yalnızca **Test
   users** listesine eklediğiniz hesaplar giriş yapabilir. Herkese açmak için **Publish app**
   kullanın. `openid`, `email` ve `profile` izinleri hassas olmadığından Google incelemesi
   gerekmez.
3. **Clients › Create client › Web application** oluşturun. **Authorized redirect URIs**
   alanına şunları ekleyin:
   - yerel (Vite): `http://localhost:5173/auth/oauth/google/callback`
   - yerel (`baslat.bat`, mobil uygulama): `http://127.0.0.1:8000/auth/oauth/google/callback`
   - yayın: `https://<adresiniz>/auth/oauth/google/callback`
4. Verilen değerleri `.env` dosyasına `GOOGLE_CLIENT_ID` ve `GOOGLE_CLIENT_SECRET` olarak yazın.
   Uygulamayı yeniden başlatın.

**LinkedIn kurulumu** (ücretsiz):

1. [LinkedIn Developers](https://www.linkedin.com/developers/apps)'ta **Create app** seçin.
   LinkedIn, uygulamanın bir **LinkedIn şirket sayfasına** bağlanmasını ister; yoksa önce bir
   sayfa oluşturun.
2. **Products** sekmesinde **Sign In with LinkedIn using OpenID Connect** ürününü ekleyin.
3. **Auth** sekmesinde **Authorized redirect URLs** alanına şunları ekleyin:
   - yerel (Vite): `http://localhost:5173/auth/oauth/linkedin/callback`
   - yerel (`baslat.bat`, mobil uygulama): `http://127.0.0.1:8000/auth/oauth/linkedin/callback`
   - yayın: `https://<adresiniz>/auth/oauth/linkedin/callback`
4. **Client ID** ve **Primary Client Secret** değerlerini `.env` dosyasına
   `LINKEDIN_CLIENT_ID` ve `LINKEDIN_CLIENT_SECRET` olarak yazın.

Uygulama, sağlayıcıya açtığınız adresin dönüş adresini gönderir (`127.0.0.1:8000` veya
`localhost:5173`); bu adres sağlayıcıda kayıtlı değilse giriş sayfası "redirect_uri does not
match" / `redirect_uri_mismatch` hatası verir. Başka bir adres kullanıyorsanız
`OAUTH_REDIRECT_BASE` ile belirtin.

**LinkedIn'den eğitim ve sertifika bilgisi neden çekilmiyor?** LinkedIn, herkese açık
"Sign In with LinkedIn" ürününde yalnızca ad, e-posta ve profil fotoğrafı verir. Eğitim,
deneyim, sertifika ve yetkinlik verileri yalnızca LinkedIn'in onayladığı iş ortaklığı
programlarına açıktır. Bu verileri sağlayan "Member Data Portability" API'si yalnızca konumu
AB/AET veya İsviçre olan üyeler için çalışır. LinkedIn sayfalarını otomatik okumak (scraping)
kullanım koşullarına aykırıdır ve bu projede yapılmaz.

## Dil modeli (ilana özel CV'nin yapay zekâyla yazılması)

İlana özel CV ve kapak yazısı, tanımlıysa bir **dil modeliyle üretilir**. Model, Referans Ana
CV'deki gerçek bilgileri ilana göre yeniden yazar ve sıralar. Doğrulama katmanı modelin Ana CV'de
olmayan bir yetkinlik, deneyim veya kurum eklemesine izin vermez. Model tanımlı değilse ya da hata
verirse deterministik yerel motor kullanılır. **CV & Kapak Yazısı** ekranının üstünde modelin durumu
görünür; model hazırsa ana düğme **Dil modeliyle yaz** olur ve modelin hatası (ör. Ana CV'de olmayan
bir yetkinlik yazması) açıkça gösterilir, sessizce şablona düşülmez.

Herhangi bir **OpenAI uyumlu** servis çalışır. `.env` dosyasına ekleyin:

| Servis | `LLM_BASE_URL` | `LLM_MODEL` örneği | `LLM_API_KEY` |
|---|---|---|---|
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` | gerekli |
| OpenRouter | `https://openrouter.ai/api/v1` | sağlayıcı/model adı | gerekli |
| Groq | `https://api.groq.com/openai/v1` | servis listesindeki model | gerekli |
| Ollama (yerel) | `http://localhost:11434/v1` | `llama3.1` | gerekmez |

Eski `CROWDAI_*` adları da okunur; `LLM_*` tanımlıysa önceliklidir.

### Ücretsiz yerel model: Ollama

1. [ollama.com](https://ollama.com) adresinden Windows sürümünü kurun.
2. Bir model indirin. 4 GB ekran kartı belleğinde Türkçe için küçük modeller uygundur:

   ```powershell
   ollama pull qwen2.5:3b
   ```

3. `.env` dosyasına ekleyin ve uygulamayı yeniden başlatın:

   ```
   LLM_BASE_URL=http://localhost:11434/v1
   LLM_MODEL=qwen2.5:3b
   ```

Yerel model bir CV'yi bulut servislerinden yavaş yazar; bu yüzden yerel adreslerde zaman aşımı en az
180 saniyedir (`LLM_TIMEOUT_SECONDS` ile değiştirilebilir).

## E-posta gelen kutusu (IMAP)

Profil menüsündeki **Ayarlar › E-posta gelen kutusu (IMAP)** sekmesinden kendi e-posta hesabınızı bağlarsınız.
Bağlantı salt okunurdur ve her kullanıcı yalnızca kendi kutusunu görür. Uygulama iki iş yapar:

1. **Başvuru yanıtları:** İşverenden gelen e-postaları başvurularınızla eşleştirir. Eşleştirmede
   şirket adı, gönderen alan adı ve ilan başlığı kullanılır. Yanıtın türünü belirler: mülakat
   daveti, olumsuz yanıt, başvuru alındı veya diğer.
2. **İlan e-postaları:** Kariyer sitelerinin (Kariyer.net, LinkedIn, Indeed, İşin Olsun,
   Eleman.net…) "size uygun ilanlar" e-postalarındaki ilanları listeye ekler (kaynak: `email`).
   İlan sayfası çekilmez; yalnızca e-postadaki başlık ve bağlantı alınır.

Güvenlik ve gizlilik:

- Kutuda hiçbir şey değiştirilmez: e-postalar okunmuş işaretlenmez, silinmez, taşınmaz. E-posta
  gönderilmez.
- Bu iki türe girmeyen kişisel e-postalar kaydedilmez.
- Parola veritabanında **şifreli** (Fernet) saklanır ve yanıtlarda dönmez. Anahtar
  `APP_SECRET_KEY` değişkeninden ya da veri klasöründeki `.secret_key` dosyasından gelir.
  Bu dosyayı silerseniz IMAP parolasını yeniden girmeniz gerekir.
- Yalnızca 993 (SSL) ve 143 (STARTTLS) portlarına bağlanılır; parola düz metin gitmez.
- Elle kontrol en fazla dakikada bir sunucuya bağlanır; otomatik kontrol aralığı en az 5 dakikadır.

Gmail ve Outlook hesap parolası kabul etmez: 2 adımlı doğrulamayı açıp bir **uygulama parolası**
oluşturun. Hızlı seçim düğmeleri sunucu adresini doldurur (`imap.gmail.com`,
`outlook.office365.com`…).

## Yayına alma (Render / Railway)

Adım adım rehber: [docs/YAYIN.md](YAYIN.md). Depoda hazır dosyalar:

- `Dockerfile`: arayüzü derler ve FastAPI ile birlikte sunar.
- `render.yaml`: Render Blueprint.
- `railway.json`: Railway yapılandırması.

## CrowdAI hakkında

CrowdAI için herhangi bir kamuya açık LLM API dokümanı bulunmadığından istemci
**OpenAI uyumlu** olarak tasarlanmıştır: `POST {CROWDAI_BASE_URL}/chat/completions`,
`Authorization: Bearer {CROWDAI_API_KEY}`, yanıt `choices[0].message.content` içinden okunur.
Sağlayıcı adresi, model adı ve anahtar tamamen ortam değişkenlerinden gelir; hiçbir uç nokta
kodda sabitlenmemiştir. Anahtar yoksa ya da sağlayıcı hata verirse sistem
**deterministik yerel motor**a düşer ve panelde "yerel mod" olarak gösterir.
