# Kariyerİzin karakterleri — 3D görsel istemleri

Dört karakter aynı "çizgi film 3D" tarzında olmalı. Her istemin başına **ortak tarif** bloğunu ekleyin;
böylece dördü aynı filmden çıkmış gibi görünür. İstemler İngilizce çünkü görsel üreten yapay zekâ
araçları İngilizceyi daha iyi anlıyor.

## Ortak tarif (her istemin başına)

```
3D animated movie character, stylized cartoon realism like a modern feature animation film,
soft subsurface-scattered skin and fluffy detailed fur/feathers, big expressive eyes,
cute chunky proportions, full body, standing, centered, soft studio lighting with gentle rim light,
subtle pastel palette of teal (#62b5b8), lilac (#8e86d8) and peach (#f29a6b) accents,
plain pure white background, no text, no logo, 1:1 square
```

## 1. Karar — gözlüklü bilge baykuş

```
A small wise owl named "Karar". Round tortoiseshell glasses perched on its beak, one eyebrow tuft
raised knowingly, calm confident half-smile. Soft lilac-blue feathers with a cream chest.
Holds a small teal hardcover book under one wing, the other wing tip raised as if making a point.
Looks clever, trustworthy and a bit professorial.
```

## 2. Döngü — göbekli, bıkkın ördek

```
A chubby yellow duck named "Döngü" with a round pot belly. Exhausted, fed-up expression:
heavy droopy eyelids, puffy eyes with lilac bags under them, messy ruffled feathers sticking out
on top of its head. Slouched posture, wings hanging limp, flat orange bill slightly drooping,
letting out a long sigh (small faint sigh puff). Funny and relatable, not sad or sick.
```

## 3. Azim — jet gibi neşeli sincap

```
A tiny energetic squirrel named "Azim" bursting with joy. Mid-jump with both arms thrown up in
celebration, eyes squeezed shut in happiness, huge open-mouth grin with two buck teeth, rosy cheeks.
Big fluffy peach-orange tail swooshing behind, motion trail and a few small teal sparkles around it.
Radiates excitement and unstoppable motivation.
```

## 4. Acaba — meraklı ama çekingen kedi

```
A small curious but shy kitten named "Acaba". Head tilted to one side, huge glossy wondering eyes
looking sideways, ears slightly back, one paw raised to its mouth thoughtfully, tail curled around
its feet. Soft mint-teal fur with a white chest and pink inner ears, a tiny blush on the cheeks.
Inquisitive, questioning, a little timid. A small lilac question mark floats near its head.
```

## Üretirken

- Araç örnekleri: ChatGPT (görsel), Microsoft Designer / Bing Image Creator, Midjourney, Leonardo,
  Ideogram. Hangisini kullanırsanız dördünü **aynı araçla** üretin.
- Tutarlılık için: ilk beğendiğiniz karakteri "stil referansı" olarak diğerlerine verin
  (ChatGPT'de "aynı tarzda" deyin, Midjourney'de `--sref` kullanın).
- Kullanım hakları aracın koşullarına bağlı; ticari kullanıma izin veren bir araç seçin.

## Dosyaları nereye koymalı

Arka planı saydam (veya beyaz) **PNG**, en az **1024×1024**:

```
ui/public/mascots/ (klasörü oluşturun) karar.png
ui/public/mascots/ (klasörü oluşturun) dongu.png
ui/public/mascots/ (klasörü oluşturun) azim.png
ui/public/mascots/ (klasörü oluşturun) acaba.png
```

Dosyaları koyduğunuzda arka planı temizleyip küçük boyutları ve mobil sürümleri hazırlayıp
uygulamadaki yerlerine bağlayacağım.
