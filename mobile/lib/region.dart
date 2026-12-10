// İlan konumundan bölge ve şehir: Türkiye'deki 81 il tanınır, gerisi "Yurt dışı" sayılır.
// Web'deki ui/src/lib/region.ts ile aynı kurallar (Türkçe karakter ve büyük/küçük harften bağımsız,
// kelime sınırına bakar: "Van" ≠ "Vancouver").

const trCities = [
  'Adana', 'Adıyaman', 'Afyonkarahisar', 'Ağrı', 'Aksaray', 'Amasya', 'Ankara', 'Antalya', 'Ardahan', 'Artvin',
  'Aydın', 'Balıkesir', 'Bartın', 'Batman', 'Bayburt', 'Bilecik', 'Bingöl', 'Bitlis', 'Bolu', 'Burdur', 'Bursa',
  'Çanakkale', 'Çankırı', 'Çorum', 'Denizli', 'Diyarbakır', 'Düzce', 'Edirne', 'Elazığ', 'Erzincan', 'Erzurum',
  'Eskişehir', 'Gaziantep', 'Giresun', 'Gümüşhane', 'Hakkari', 'Hatay', 'Iğdır', 'Isparta', 'İstanbul', 'İzmir',
  'Kahramanmaraş', 'Karabük', 'Karaman', 'Kars', 'Kastamonu', 'Kayseri', 'Kilis', 'Kırıkkale', 'Kırklareli',
  'Kırşehir', 'Kocaeli', 'Konya', 'Kütahya', 'Malatya', 'Manisa', 'Mardin', 'Mersin', 'Muğla', 'Muş', 'Nevşehir',
  'Niğde', 'Ordu', 'Osmaniye', 'Rize', 'Sakarya', 'Samsun', 'Şanlıurfa', 'Siirt', 'Sinop', 'Şırnak', 'Sivas',
  'Tekirdağ', 'Tokat', 'Trabzon', 'Tunceli', 'Uşak', 'Van', 'Yalova', 'Yozgat', 'Zonguldak',
];

/// Türkçe karakterleri ASCII'ye indirip küçültür: "İstanbul" → "istanbul".
String fold(String text) {
  const map = {
    'İ': 'i', 'I': 'i', 'ı': 'i', 'Ğ': 'g', 'ğ': 'g', 'Ü': 'u', 'ü': 'u', 'Ş': 's', 'ş': 's',
    'Ö': 'o', 'ö': 'o', 'Ç': 'c', 'ç': 'c', 'Â': 'a', 'â': 'a', 'Î': 'i', 'î': 'i', 'Û': 'u', 'û': 'u',
    'ä': 'a', 'Ä': 'a', 'é': 'e', 'É': 'e', 'è': 'e', 'ß': 'ss',
  };
  final out = StringBuffer();
  for (final ch in text.split('')) {
    out.write(map[ch] ?? ch.toLowerCase());
  }
  return out.toString();
}

const _aliases = {
  'istanbul': 'İstanbul', 'kadikoy': 'İstanbul', 'besiktas': 'İstanbul', 'sisli': 'İstanbul', 'maslak': 'İstanbul',
  'atasehir': 'İstanbul', 'umraniye': 'İstanbul', 'levent': 'İstanbul', 'gebze': 'Kocaeli', 'izmit': 'Kocaeli',
  'antep': 'Gaziantep', 'urfa': 'Şanlıurfa', 'maras': 'Kahramanmaraş', 'adapazari': 'Sakarya', 'icel': 'Mersin',
  'afyon': 'Afyonkarahisar', 'antakya': 'Hatay', 'iskenderun': 'Hatay', 'bodrum': 'Muğla', 'alanya': 'Antalya',
  'cesme': 'İzmir', 'corlu': 'Tekirdağ',
};

final Map<String, String> _cityByKey = {for (final c in trCities) fold(c): c, ..._aliases};
final _country = RegExp(r'\b(turkiye|turkey|turkei|tuerkei|turquie)\b');
final _foreign = RegExp(
    r'\b(usa|us|uk|united|kingdom|england|london|germany|deutschland|berlin|munich|france|paris|netherlands|amsterdam|spain|italy|canada|australia|india|poland|ireland|dublin|sweden|portugal|lisbon|austria|switzerland|europe|emea|latam|americas|apac|dubai|uae)\b');

/// Konumdaki Türkiye şehri (il adı) ya da null.
String? cityOf(String location) {
  final folded = fold(location);
  if (_foreign.hasMatch(folded) && !_country.hasMatch(folded)) return null;
  for (final word in folded.split(RegExp(r'[^a-z]+'))) {
    final city = _cityByKey[word];
    if (city != null) return city;
  }
  return null;
}

/// true: Türkiye'de (il adı ya da ülke adı geçiyor); false: yurt dışı.
bool isTurkey(String location) {
  if (location.trim().isEmpty) return false;
  return cityOf(location) != null || _country.hasMatch(fold(location));
}
