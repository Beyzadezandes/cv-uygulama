"""KPSS atama: ilan şartlarının çıkarılması ve adayın uygunluk değerlendirmesi.

* ``requirements`` — ilan / kadro metninden KPSS puan türü, asgari puan, sınav yılı,
  cinsiyet, yaş, eğitim düzeyi, bölüm, askerlik, sürücü belgesi, boy, ikamet ve YDS
  şartlarını kural tabanlı olarak çıkarır.
* ``eligibility`` — bu şartları kullanıcının KPSS profili ve Referans Ana CV'si ile
  karşılaştırır; her şart için "uygun / uygun değil / bilgi eksik / kontrol edin" sonucu
  ve gerekçe üretir, ilanı KPSS puanına göre puanlar.

Değerlendirme tamamen yereldir: dil modeline veya dışarıya hiçbir kişisel bilgi gönderilmez.
"""
