# Uzbek AI Eval — o‘zbekcha AI javoblarini tekshirish

[English](README.md) · [Sinovlar haqida](docs/DATASET_CARD.md) · [Hissa qo‘shish](CONTRIBUTING.md)

**Maqsad:** o‘zbek tilida ishlaydigan sun’iy intellekt dasturlaridagi xatolarni
topish va keyingi yangilanishda shu xatolar qaytmaganini tekshirish.

Masalan, dastur lotincha savolga to‘g‘ri javob berib, xuddi shu savol kirillcha
yozilganda adashishi mumkin. Yoki matnda javob bo‘lmasa ham, biror qiymatni o‘ylab
topishi mumkin. Uzbek AI Eval shunday holatlarni takrorlanadigan sinovga aylantiradi.

## Hozir nimalar ishlaydi?

| Qism | Vazifasi |
| --- | --- |
| 30 ta asosiy vaziyat | Oltita yo‘nalish bo‘yicha boshlang‘ich sinovlar |
| 90 ta savol varianti | Har bir vaziyat: lotin, kirill va boshqa apostroflar |
| Javobni tekshiruvchi dastur | To‘g‘ri qiymat, maydonlar va ma’lumot turini tekshiradi |
| HTML va JSON hisobot | Har bir xato va kutilgan javobni ko‘rsatadi |
| Modelga ulanish | Ollama, Claude API yoki mos chat serveri |
| Avtomatik tekshiruvlar | Dastur kodining o‘zidagi xatolarni aniqlashga yordam beradi |

**Bu ishlaydigan dastlabki versiya.** Savollar AI yordamida yozilgan; ularni
mustaqil o‘zbek tili mutaxassisi hali tekshirmagan. 90 ta variant — 30 ta
vaziyatning turli yozilishidir. Bu to‘plam bilan modelning umumiy bilimini yoki
xavfsizligini to‘liq baholab bo‘lmaydi.

## API kalitisiz sinab ko‘rish

Kompyuterga Python 3.10 yoki yangiroq versiyasini o‘rnating. Loyihani yuklab,
uning papkasida terminalni oching:

```bash
python -m pip install .
uzbek-eval validate
uzbek-eval demo --out results/demo
```

`results/demo/report.html` faylini brauzerda oching. Bu namuna internetga
ulanmaydi. Undagi javoblar hisobot qanday ishlashini ko‘rsatish uchun ataylab
tuzilgan: **ular Claude yoki boshqa modelning haqiqiy natijasi emas**.

## Haqiqiy modelni tekshirish

Ollama ishga tushirilgan va unda model o‘rnatilgan bo‘lsa:

```bash
uzbek-eval run --provider ollama --model MODEL_NOMI \
  --limit-groups 2 --out results/birinchi-sinov
```

`MODEL_NOMI` o‘rniga o‘rnatilgan modelingiz nomini yozing. `--limit-groups 2`
oltita savol yuboradi. Bu parametr olib tashlansa, barcha 90 ta savol yuboriladi.

Claude uchun `ANTHROPIC_API_KEY` muhit o‘zgaruvchisini sozlash va hisobingizda
mavjud model nomini ko‘rsatish kerak. API ishlatish xarajati xizmat hisobingizga
bog‘liq. Kalitni kodga yoki GitHub’ga yozmang. Batafsil buyruqlar
[inglizcha qo‘llanmada](README.md#run-an-actual-model) bor.

## Hisobot nimani anglatadi?

- **Task success:** barcha savollar ichida to‘g‘ri javob berilgan ulush.
- **Coverage:** javobi olingan savollar ulushi.
- **Valid JSON:** javobning talab qilingan JSON shaklida kelgan ulushi.
- **All-variant robustness:** bir vaziyatning uchala yozilishida ham to‘g‘ri
  javob bergan holatlar ulushi.

Bir xil noto‘g‘ri javobni uch marta qaytarish yaxshi natija hisoblanmaydi.
Javobsiz qolgan savollar va ulanishdagi xatolar umumiy natijadan chiqarilmaydi.

## Loyihaga qanday foydali hissa qo‘shish mumkin?

Savollarning o‘zbekchasini tekshiring, noto‘g‘ri javob kalitini tuzating yoki
o‘z AI dasturingizda uchragan haqiqiy xatoga yangi sinov yozing. Shaxsiy
ma’lumotlarni olib tashlang va matndan foydalanish huquqiga ega bo‘ling.

Birinchi ustuvor vazifa — mavjud 30 ta vaziyatni mustaqil tekshirtirish.
Keyingisi — haqiqiy modellar bilan tekshiruv o‘tkazib, model nomi, sozlamalar,
sana va sinov to‘plami versiyasi bilan birga natijani qayta tekshirishga
imkon berish. Rivojlantirish rejasi: [IMPACT_PLAN.md](docs/IMPACT_PLAN.md).

Kod: MIT litsenziyasi. Boshlang‘ich savollar: CC0-1.0. Loyihada soxta model
reytingi yoki foydalanuvchilar soni ko‘rsatilmagan.
