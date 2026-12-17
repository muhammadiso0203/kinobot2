# 🎬 Kino bot

Foydalanuvchi kod yuboradi, bot kinoni tashlaydi. Hamma narsa Telegram ichidagi admin paneldan boshqariladi.

## Ishga tushirish (Windows)

1. **Python** o'rnating: https://www.python.org/downloads/ ("Add python.exe to PATH" belgisini qo'ying).
2. [@BotFather](https://t.me/BotFather) da `/newbot` orqali bot oching va tokenni oling.
3. [@userinfobot](https://t.me/userinfobot) dan o'z ID raqamingizni oling.
4. `start.bat` ni ikki marta bosing. Birinchi safar token va ID so'raydi, keyin `.env` fayliga saqlaydi.
5. Botingizga `/start`, so'ng `/admin` yuboring.

Bot faqat shu oyna ochiq turganda ishlaydi. 24/7 ishlashi uchun serverga (VPS) qo'ying.

> `.env` va `data` papkasini hech kimga bermang: birida bot tokeni, ikkinchisida butun baza bor.

## Birinchi sozlash (tavsiya)

1. **⚙️ Sozlamalar → 🗄 Baza kanal**: alohida maxfiy kanal oching va ulang. Har bir kino shu yerga nusxalanadi,
   bot bloklansa yoki token almashsa ham kinolar qoladi. Kinolarni qo'shishdan **oldin** ulang.
   Bu kanalda "saqlashni cheklash"ni yoqmang, aks holda bot nusxa ololmaydi.
2. **📢 Majburiy obuna**: kanallarni qo'shing.
3. **➕ Kino qo'shish**: birinchi kinoni yuklang.

## Kanal turlari

| Turi | Qanday ishlaydi |
|---|---|
| 📢 Oddiy | @username'i bor kanal. A'zo bo'lgani tekshiriladi |
| 🔒 Maxfiy | Yopiq kanal. Taklif havolasini bot o'zi yaratadi, a'zolik tekshiriladi |
| 📨 Zayafka | Odam so'rov yuborishi bilan kino ochiladi. Avto-tasdiqlashni yoqish mumkin |
| 🔗 Tashqi havola | Instagram, YouTube va h.k. Tekshirib bo'lmaydi, bir marta ko'rsatiladi |

Oddiy, maxfiy va zayafka kanallarda bot **admin** bo'lishi va "Invite users" huquqi bo'lishi shart.
Adminlardan obuna so'ralmaydi, shuning uchun obunani **boshqa akkauntdan** sinang.
Bot ulanishidan oldin yuborilgan zayafkalarni Telegram botga bildirmaydi.

Har bir kanalga odam soni bo'yicha **limit** va vaqt bo'yicha **muddat** qo'yish mumkin: qaysi biri oldin tugasa,
kanal o'zi olib tashlanadi va adminga hisobot keladi.

## Reklama havolalari

**🔗 Reklama havolalari → ➕ Yangi havola.** Har bir reklama uchun alohida havola oling va shuni tarqating.
Faqat botga birinchi marta kirganlar "yangi odam" hisoblanadi.

## Premium emoji

**⚙️ Sozlamalar → 💎 Premium emoji.** Bot emojilarini premium nusxasiga almashtiradi (matnda ham, tugmada ham).
Bot egasida, ya'ni @BotFather'da botni ochgan akkauntda, Telegram Premium bo'lishi shart.
Kanalga joylanadigan postlarda Telegram bunga ruxsat bermaydi, u yerda oddiy emoji qoladi.

## Ko'p kinoni birdan yuklash

**⚡️ Tez qo'shish** ni bosing va videolarni forward qiling. Nomi izohning birinchi qatoridan olinadi,
izohda `kod: 123` bo'lsa shu kod beriladi, bo'lmasa avtomatik.

## Saqlashdan himoya

Sozlamalarda "Saqlash/uzatishni taqiqlash" yoqilgan: forward, yuklab olish va nusxalash yopiladi.
Ekranni boshqa telefon bilan suratga olishni hech qanday bot to'xtata olmaydi.

## Zaxira va tiklash

Har kuni bosh adminga baza nusxasi keladi. Tiklash: botni to'xtating, `data` ichidagi `kinobot.db-wal` va
`kinobot.db-shm` ni o'chiring, zaxira faylni `kinobot.db` nomi bilan `data` ga qo'ying, botni yoqing.

## Serverga (VPS) qo'yish

**Ubuntu 24.04** o'rnatilgan VPS kerak, eng arzon tarif (1 GB xotira) yetadi. Serverga kirib, shularni yozing:

```bash
sudo apt update && sudo apt install -y git
cd ~
git clone https://github.com/muhammadiso0203/kinobot2.git
bash kinobot2/server_install.sh
```

Birinchi safar bot tokeni va ID raqamingiz so'raladi. `TAYYOR!` chiqsa, bot ishlayapti va server o'chib yonsa ham o'zi yoqiladi.

Keyin serverda boshqarish:

| Buyruq | Vazifasi |
|---|---|
| `kinobot2 status` | Holati va oxirgi yozuvlar |
| `kinobot2 update` | GitHub'dan yangilash (baza va token saqlanadi) |
| `kinobot2 restart` | Qayta yoqish |
| `kinobot2 stop` / `kinobot2 start` | To'xtatish / yoqish |
| `kinobot2 token` | Token yoki admin ID ni almashtirish |

Windows'dan shularning o'zini `server.bat` menyusi orqali ham qilish mumkin. Baza (kinolar, kanallar, foydalanuvchilar)
GitHub'da yo'q, uni kompyuterdan ko'chirish uchun: `server.bat` → **6**.

Hamma narsa `kinobot2` nomi bilan alohida turadi (`/opt/kinobot2`), serverdagi boshqa botlarga tegmaydi.

Bot bir vaqtda faqat **bitta** joyda ishlasin: serverga qo'ygach `start.bat` ni ochmang, aks holda Telegram
"Conflict" xatosini beradi.
