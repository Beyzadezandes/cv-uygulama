/**
 * İlan konumundan bölge ve şehir çıkarır: Türkiye'deki 81 il tanınır, gerisi "Yurt dışı" sayılır.
 * Eşleşme büyük/küçük harf ve Türkçe karakterden bağımsızdır, kelime sınırına bakar
 * ("Van" ≠ "Vancouver").
 */
export const TR_CITIES = [
  'Adana', 'Adıyaman', 'Afyonkarahisar', 'Ağrı', 'Aksaray', 'Amasya', 'Ankara', 'Antalya', 'Ardahan', 'Artvin',
  'Aydın', 'Balıkesir', 'Bartın', 'Batman', 'Bayburt', 'Bilecik', 'Bingöl', 'Bitlis', 'Bolu', 'Burdur', 'Bursa',
  'Çanakkale', 'Çankırı', 'Çorum', 'Denizli', 'Diyarbakır', 'Düzce', 'Edirne', 'Elazığ', 'Erzincan', 'Erzurum',
  'Eskişehir', 'Gaziantep', 'Giresun', 'Gümüşhane', 'Hakkari', 'Hatay', 'Iğdır', 'Isparta', 'İstanbul', 'İzmir',
  'Kahramanmaraş', 'Karabük', 'Karaman', 'Kars', 'Kastamonu', 'Kayseri', 'Kilis', 'Kırıkkale', 'Kırklareli',
  'Kırşehir', 'Kocaeli', 'Konya', 'Kütahya', 'Malatya', 'Manisa', 'Mardin', 'Mersin', 'Muğla', 'Muş', 'Nevşehir',
  'Niğde', 'Ordu', 'Osmaniye', 'Rize', 'Sakarya', 'Samsun', 'Şanlıurfa', 'Siirt', 'Sinop', 'Şırnak', 'Sivas',
  'Tekirdağ', 'Tokat', 'Trabzon', 'Tunceli', 'Uşak', 'Van', 'Yalova', 'Yozgat', 'Zonguldak',
] as const

export type Region = 'tr' | 'abroad'

/** Türkçe karakterleri ASCII'ye indirip küçültür: "İstanbul" → "istanbul". */
export function fold(text: string): string {
  return text
    .toLocaleLowerCase('tr')
    .replace(/ı/g, 'i')
    .replace(/ğ/g, 'g')
    .replace(/ü/g, 'u')
    .replace(/ş/g, 's')
    .replace(/ö/g, 'o')
    .replace(/ç/g, 'c')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
}

// İngilizce / yaygın yazımlar ve ilçe adları
const ALIASES: Record<string, string> = {
  istanbul: 'İstanbul', constantinople: 'İstanbul', kadikoy: 'İstanbul', besiktas: 'İstanbul', sisli: 'İstanbul',
  maslak: 'İstanbul', atasehir: 'İstanbul', umraniye: 'İstanbul', levent: 'İstanbul', gebze: 'Kocaeli',
  izmit: 'Kocaeli', antep: 'Gaziantep', urfa: 'Şanlıurfa', maras: 'Kahramanmaraş', adapazari: 'Sakarya',
  icel: 'Mersin', afyon: 'Afyonkarahisar', antakya: 'Hatay', iskenderun: 'Hatay', bodrum: 'Muğla',
  alanya: 'Antalya', cesme: 'İzmir', corlu: 'Tekirdağ',
}
const CITY_BY_KEY = new Map<string, string>([
  ...TR_CITIES.map((c) => [fold(c), c] as [string, string]),
  ...Object.entries(ALIASES),
])
const COUNTRY = /\b(turkiye|turkey|turkei|tuerkei|turquie)\b/
// Açıkça yurt dışını gösteren sözcükler: "Batman Street, London" Türkiye sayılmasın.
const FOREIGN =
  /\b(usa|us|uk|united|kingdom|england|london|germany|deutschland|berlin|munich|france|paris|netherlands|amsterdam|spain|italy|canada|australia|india|poland|ireland|dublin|sweden|portugal|lisbon|austria|switzerland|europe|emea|latam|americas|apac|dubai|uae)\b/

/** Konumdaki Türkiye şehri (il adı) ya da null. */
export function cityOf(location: string): string | null {
  const folded = fold(location)
  if (FOREIGN.test(folded) && !COUNTRY.test(folded)) return null
  const words = folded.split(/[^a-z]+/).filter(Boolean)
  for (const word of words) {
    const city = CITY_BY_KEY.get(word)
    if (city) return city
  }
  return null
}

/** "tr": Türkiye'de (il adı ya da ülke adı geçiyor); aksi halde "abroad". */
export function regionOf(location: string): Region {
  if (!location.trim()) return 'abroad'
  return cityOf(location) || COUNTRY.test(fold(location)) ? 'tr' : 'abroad'
}
