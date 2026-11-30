"""Realistic demo content for `seed_data`: people, stores, price table and listing texts.

All people and stores are fictional. Phone numbers use the "000" block
(+998 XX 000-XX-XX) and e-mails use example.com, so no real person is contacted.
Prices are approximate Uzbekistan market prices (November 2026) in UZS.
"""

USD_UZS = 12_800

# username, full name, region slug, preferred description language
PRIVATE_SELLERS = [
    ("jasur_tursunov", "Jasur Tursunov", "toshkent-shahri", "uz"),
    ("dilshod.karimov", "Dilshod Karimov", "toshkent-shahri", "uz"),
    ("aziza_rahimova", "Aziza Rahimova", "toshkent-shahri", "uz"),
    ("timur.akhmedov", "Тимур Ахмедов", "toshkent-shahri", "ru"),
    ("nigora.saidova", "Nigora Saidova", "toshkent-shahri", "uz"),
    ("bobur_m", "Bobur Mahmudov", "toshkent-shahri", "uz"),
    ("elena.kim", "Елена Ким", "toshkent-shahri", "ru"),
    ("sherzod_x", "Sherzod Xolmatov", "toshkent-shahri", "uz"),
    ("rustam.yusupov", "Рустам Юсупов", "toshkent-shahri", "ru"),
    ("madina.ergasheva", "Madina Ergasheva", "toshkent-shahri", "uz"),
    ("akmal_n", "Akmal Normatov", "toshkent-shahri", "uz"),
    ("artur.li", "Артур Ли", "toshkent-shahri", "ru"),
    ("sardor.qodirov", "Sardor Qodirov", "toshkent-viloyati", "uz"),
    ("feruza_a", "Feruza Abdullayeva", "toshkent-viloyati", "uz"),
    ("oybek.samarqand", "Oybek Nazarov", "samarqand", "uz"),
    ("kamola_r", "Kamola Rustamova", "samarqand", "uz"),
    ("anvar.shukurov", "Анвар Шукуров", "samarqand", "ru"),
    ("ulugbek_f", "Ulug‘bek Fayziyev", "fargona", "uz"),
    ("gulnoza.t", "Gulnoza Tojiboyeva", "fargona", "uz"),
    ("doniyor_a", "Doniyor Alimov", "andijon", "uz"),
    ("zarina.m", "Zarina Mirzayeva", "andijon", "uz"),
    ("islom_n", "Islom Nurmatov", "namangan", "uz"),
    ("muhammadali.u", "Muhammadali Usmonov", "namangan", "uz"),
    ("bekzod.buxoro", "Bekzod Hamroyev", "buxoro", "uz"),
    ("svetlana.p", "Светлана Пак", "buxoro", "ru"),
    ("javlon_q", "Javlon Qurbonov", "qashqadaryo", "uz"),
    ("shahzod.e", "Shahzod Eshmurodov", "qashqadaryo", "uz"),
    ("otabek.xorazm", "Otabek Matyoqubov", "xorazm", "uz"),
    ("mansur_n", "Mansur Ne’matov", "navoiy", "uz"),
    ("sanjar.t", "Sanjar To‘rayev", "surxondaryo", "uz"),
    ("lola_j", "Lola Jo‘rayeva", "jizzax", "uz"),
    ("aziz.guliston", "Aziz Rajabov", "sirdaryo", "uz"),
    ("ravshan.nukus", "Ravshan Seytmuratov", "qoraqalpogiston", "uz"),
    ("maxim.t", "Максим Тен", "toshkent-shahri", "ru"),
]

# username, owner name, store data
STORES = [
    ("smartpoint_uz", "Smart Point", {
        "legal_name": "“SMART POINT TRADE” MChJ", "stir": "305481927", "business_type": "mchj",
        "region": "toshkent-shahri", "district": "Chilonzor", "lat": "41.285900", "lng": "69.203400",
        "address": "Toshkent sh., Chilonzor tumani, Bunyodkor shoh ko‘chasi, 18-uy",
        "hours": "Du–Sha 10:00–21:00", "director": "Farrux Ismoilov",
        "about": "Yangi smartfonlar rasmiy kafolat bilan. Muddatli to‘lov va trade-in xizmati mavjud.",
    }),
    ("phonelab_tashkent", "PhoneLab", {
        "legal_name": "YaTT Komilov Sanjar Baxtiyorovich", "stir": "418273645", "business_type": "yatt",
        "region": "toshkent-shahri", "district": "Yunusobod", "lat": "41.364500", "lng": "69.288900",
        "address": "Toshkent sh., Yunusobod tumani, Amir Temur shoh ko‘chasi, 108-uy",
        "hours": "Har kuni 10:00–20:00", "director": "Sanjar Komilov",
        "about": "Tekshirilgan ishlatilgan iPhone va Samsung smartfonlari. Har bir qurilmaga 3 oy kafolat.",
    }),
    ("gadgethouse_smr", "Gadget House Samarqand", {
        "legal_name": "“GADGET HOUSE” MChJ", "stir": "307719354", "business_type": "mchj",
        "region": "samarqand", "district": "Samarqand shahri", "lat": "39.657200", "lng": "66.960100",
        "address": "Samarqand sh., Mirzo Ulug‘bek ko‘chasi, 45-uy",
        "hours": "Du–Sha 09:00–20:00", "director": "Shavkat Rasulov",
        "about": "Samarqanddagi smartfonlar do‘koni. Yangi va kafolatli ishlatilgan qurilmalar.",
    }),
    ("mobicenter_andijon", "Mobi Center", {
        "legal_name": "“MOBI CENTER ANDIJON” MChJ", "stir": "306254819", "business_type": "mchj",
        "region": "andijon", "district": "Andijon shahri", "lat": "40.782600", "lng": "72.350400",
        "address": "Andijon sh., Navoiy shoh ko‘chasi, 27-uy",
        "hours": "Du–Sha 09:00–19:00", "director": "Akbarjon Valiyev",
        "about": "Andijon va Farg‘ona vodiysi bo‘ylab yetkazib berish. Rasmiy kafolat 12 oy.",
    }),
    ("telefonolami_buxoro", "Telefon Olami", {
        "legal_name": "YaTT Sharipov Nodir Olimovich", "stir": "421907386", "business_type": "yatt",
        "region": "buxoro", "district": "Buxoro shahri", "lat": "39.768300", "lng": "64.421600",
        "address": "Buxoro sh., Bahouddin Naqshband ko‘chasi, 62-uy",
        "hours": "Du–Sha 09:30–19:30", "director": "Nodir Sharipov",
        "about": "Buxorodagi telefon do‘koni: yangi smartfonlar, aksessuarlar va trade-in.",
    }),
]

# model full name -> (ram, storages, new_usd or None, used_usd, colors)
PRICE_TABLE = {
    "Apple iPhone 17 Pro Max": (12, (256, 512, 1024), 1450, 1250, ("orange", "blue", "silver")),
    "Apple iPhone 17 Pro": (12, (256, 512), 1300, 1120, ("orange", "blue", "silver")),
    "Apple iPhone Air": (12, (256, 512), 1050, 880, ("blue", "gold", "white", "black")),
    "Apple iPhone 16 Pro Max": (8, (256, 512), 1150, 950, ("titanium", "black", "white", "gold")),
    "Apple iPhone 16 Pro": (8, (128, 256, 512), 1000, 820, ("titanium", "black", "white", "gold")),
    "Apple iPhone 16": (8, (128, 256), 760, 620, ("black", "white", "pink", "blue", "green")),
    "Apple iPhone 15 Pro Max": (8, (256, 512), None, 760, ("titanium", "blue", "black", "white")),
    "Apple iPhone 15 Pro": (8, (128, 256), None, 640, ("titanium", "blue", "black", "white")),
    "Apple iPhone 15": (6, (128, 256), 620, 500, ("black", "blue", "green", "pink", "yellow")),
    "Apple iPhone 14 Pro Max": (6, (128, 256), None, 590, ("purple", "gold", "black", "silver")),
    "Apple iPhone 14 Pro": (6, (128, 256), None, 500, ("purple", "gold", "black", "silver")),
    "Apple iPhone 14": (6, (128, 256), None, 390, ("blue", "purple", "black", "white", "red")),
    "Apple iPhone 13 Pro Max": (6, (128, 256), None, 470, ("gray", "blue", "gold", "silver", "green")),
    "Apple iPhone 13 Pro": (6, (128, 256), None, 410, ("gray", "blue", "gold", "silver")),
    "Apple iPhone 13": (4, (128, 256), None, 330, ("pink", "blue", "black", "white", "red")),
    "Apple iPhone 12 Pro": (6, (128, 256), None, 290, ("blue", "gray", "gold", "silver")),
    "Apple iPhone 12": (4, (64, 128), None, 220, ("black", "white", "blue", "purple")),
    "Apple iPhone 11 Pro": (4, (64, 256), None, 210, ("green", "gray", "gold", "silver")),
    "Apple iPhone 11": (4, (64, 128), None, 170, ("black", "white", "purple", "red", "yellow")),
    "Apple iPhone XR": (3, (64, 128), None, 115, ("black", "white", "red", "blue")),
    "Samsung Galaxy S25 Ultra": (12, (256, 512), 1150, 950, ("titanium", "black", "gray", "silver")),
    "Samsung Galaxy S24 Ultra": (12, (256, 512), 900, 700, ("gray", "black", "purple", "yellow")),
    "Samsung Galaxy S24": (8, (128, 256), 600, 450, ("black", "gray", "purple", "yellow")),
    "Samsung Galaxy S23 Ultra": (12, (256, 512), None, 520, ("black", "green", "purple")),
    "Samsung Galaxy S23": (8, (128, 256), None, 360, ("black", "green", "purple")),
    "Samsung Galaxy A15": (6, (128,), 160, 120, ("black", "blue", "yellow")),
    "Xiaomi Xiaomi 14": (12, (256, 512), 700, 520, ("black", "white", "green")),
    "Xiaomi Xiaomi 14 Ultra": (16, (512,), None, 850, ("black", "white")),
    "Xiaomi Xiaomi 13T": (8, (256,), None, 330, ("black", "blue", "green")),
    "Redmi Note 14": (8, (256,), 210, 170, ("black", "blue", "purple")),
    "Redmi Note 13": (8, (128, 256), 190, 140, ("black", "blue", "green")),
    "Redmi Note 12": (6, (128,), None, 115, ("gray", "blue", "green")),
    "Google Pixel 9 Pro": (16, (128, 256), 950, 760, ("black", "white", "pink")),
    "Google Pixel 9": (12, (128, 256), 700, 560, ("black", "white", "pink", "green")),
    "Google Pixel 8 Pro": (12, (128, 256), None, 470, ("black", "white", "blue")),
    "Google Pixel 8": (8, (128,), None, 330, ("black", "white", "pink")),
    "Google Pixel 7a": (8, (128,), None, 230, ("black", "white", "blue")),
    "Huawei Pura 70": (12, (256,), None, 520, ("black", "white", "pink")),
    "Huawei Mate 60 Pro": (12, (256, 512), None, 600, ("black", "white", "green", "purple")),
}

# Relative popularity of models among private sellers (higher = more listings)
POPULARITY = {
    "Apple iPhone 15 Pro Max": 5, "Apple iPhone 14 Pro Max": 4, "Apple iPhone 13 Pro Max": 3, "Apple iPhone 13": 4,
    "Apple iPhone 11": 4, "Apple iPhone 12": 3, "Apple iPhone 14": 3, "Apple iPhone 15 Pro": 3, "Apple iPhone 15": 3,
    "Apple iPhone 16 Pro Max": 3, "Apple iPhone 16 Pro": 2, "Apple iPhone 16": 2, "Apple iPhone 13 Pro": 2,
    "Apple iPhone 14 Pro": 2, "Apple iPhone 12 Pro": 2, "Apple iPhone 11 Pro": 1, "Apple iPhone XR": 2,
    "Apple iPhone 17 Pro Max": 1, "Apple iPhone Air": 1,
    "Samsung Galaxy S24 Ultra": 4, "Samsung Galaxy S23 Ultra": 3, "Samsung Galaxy S25 Ultra": 2, "Samsung Galaxy S24": 2,
    "Samsung Galaxy S23": 2, "Samsung Galaxy A15": 2,
    "Redmi Note 13": 3, "Redmi Note 12": 2, "Xiaomi Xiaomi 13T": 1, "Xiaomi Xiaomi 14": 1, "Xiaomi Xiaomi 14 Ultra": 1,
    "Google Pixel 8 Pro": 2, "Google Pixel 8": 1, "Google Pixel 7a": 2, "Google Pixel 9": 1, "Google Pixel 9 Pro": 1,
    "Huawei Mate 60 Pro": 1, "Huawei Pura 70": 1,
}

# Models official stores sell new (store username -> models)
STORE_STOCK = {
    "smartpoint_uz": ["Apple iPhone 17 Pro Max", "Apple iPhone 17 Pro", "Apple iPhone Air", "Samsung Galaxy S24 Ultra",
                      "Apple iPhone 16", "Google Pixel 9 Pro"],
    "phonelab_tashkent": ["Apple iPhone 15 Pro Max", "Apple iPhone 14 Pro Max", "Apple iPhone 13 Pro", "Apple iPhone 15 Pro",
                          "Samsung Galaxy S23 Ultra", "Apple iPhone 12"],
    "gadgethouse_smr": ["Apple iPhone 16 Pro", "Samsung Galaxy S24", "Samsung Galaxy A15", "Xiaomi Xiaomi 14", "Apple iPhone 15"],
    "mobicenter_andijon": ["Samsung Galaxy A15", "Google Pixel 9 Pro", "Apple iPhone 16 Pro Max", "Google Pixel 9", "Samsung Galaxy S24 Ultra"],
    "telefonolami_buxoro": ["Apple iPhone 16", "Samsung Galaxy A15", "Samsung Galaxy S24", "Apple iPhone Air"],
}

# Stores marked "phonelab_tashkent" sell checked used devices instead of new ones
USED_STORES = {"phonelab_tashkent"}

# ---------------------------------------------------------------------------
# Listing texts (assembled from sentences so every listing reads differently)
# ---------------------------------------------------------------------------
USED_TEXT = {
    "uz": {
        "intro": ["{model} sotiladi.", "{model} sotaman.", "Shaxsiy {model} telefonimni sotaman.",
                  "{model}, o‘zim ishlatganman.", "Sotuvda {model}."],
        "state": ["Holati a’lo, hech qayeri urilmagan va ochilmagan.", "Holati yaxshi, faqat ramkasida kichik izlar bor.",
                  "Doim chexol va himoya oynasida ishlatilgan, chizilgan joyi yo‘q.",
                  "Orqa qopqog‘ida kichik chiziq bor, rasmlarda ko‘rinadi.", "Ekranida mayda chiziqlar bor, ishlashiga ta’sir qilmaydi.",
                  "Hech qachon ta’mirlanmagan, barcha qismlari original."],
        "battery_iphone": ["Batareya holati {battery}%.", "Batareya {battery}%, kuni bilan bemalol yetadi."],
        "battery_other": ["Batareya yaxshi ushlaydi, bir kunga yetadi.", "Batareya almashtirilmagan, yaxshi ishlaydi."],
        "unlock_iphone": ["Face ID va barcha funksiyalari ishlaydi.", "Face ID, True Tone joyida."],
        "unlock_other": ["Barmoq izi skaneri va barcha funksiyalari ishlaydi.", "Kamera, dinamik, mikrofon — hammasi joyida."],
        "box_yes": ["Quti va hujjatlari bor.", "Quti, kabel va hujjatlari bilan beriladi."],
        "box_no": ["Faqat telefon, qutisi yo‘q.", "Qutisi saqlanmagan."],
        "imei": ["UzIMEI’dan o‘tgan, istalgan SIM-karta ishlaydi.", "IMEI ro‘yxatdan o‘tkazilgan."],
        "reason": ["Yangi telefon olganim uchun sotyapman.", "Pul kerak bo‘lib qoldi.", "Boshqa modelga o‘tmoqchiman.", ""],
        "deal": ["Narxi kelishiladi.", "Real xaridorga ozgina chegirma qilaman.", "Narxi oxirgi.",
                 "Almashtirish ko‘rib chiqiladi.", "Uchrashib, tekshirib olishingiz mumkin."],
    },
    "ru": {
        "intro": ["Продаю {model}.", "Продаётся {model} в хорошем состоянии.", "Продаю свой {model}.", "{model}, один владелец."],
        "state": ["Состояние отличное, не падал, не вскрывался.", "Состояние хорошее, есть небольшие потёртости на рамке.",
                  "Всегда был в чехле и защитном стекле, царапин нет.", "На задней крышке небольшая царапина, видно на фото.",
                  "Мелкие царапины на экране, на работу не влияют.", "Никогда не ремонтировался, все детали оригинальные."],
        "battery_iphone": ["Ёмкость аккумулятора {battery}%.", "Аккумулятор {battery}%, держит весь день."],
        "battery_other": ["Батарея держит хорошо, на день хватает.", "Аккумулятор не менялся, работает отлично."],
        "unlock_iphone": ["Face ID и все функции работают.", "Face ID, True Tone на месте."],
        "unlock_other": ["Сканер отпечатка и все функции работают.", "Камеры, динамики, микрофон — всё работает."],
        "box_yes": ["Полный комплект: коробка, документы, кабель.", "Есть коробка и документы."],
        "box_no": ["Только телефон, без коробки.", "Коробка не сохранилась."],
        "imei": ["Зарегистрирован в UzIMEI, работает с любой SIM-картой.", "IMEI зарегистрирован."],
        "reason": ["Причина продажи — купил новый.", "Срочно, нужны деньги.", "Перехожу на другую модель.", ""],
        "deal": ["Торг уместен.", "Реальному покупателю небольшая скидка.", "Цена окончательная.",
                 "Рассмотрю обмен.", "Можно встретиться и проверить."],
    },
}

NEW_TEXT = {
    "uz": ["Yangi, qadoqlangan, plyonkasi ochilmagan.", "Sovg‘aga olingan edi, qutisi ochilmagan.",
           "Yangi telefon, faqat qutisi ochilib tekshirilgan.", "Global versiya, barcha tillar va xizmatlar ishlaydi.",
           "UzIMEI’dan o‘tkazilgan.", "Narxi kelishiladi."],
    "ru": ["Новый, в плёнке, коробка не вскрыта.", "Брал в подарок, не пригодился, коробка запечатана.",
           "Новый, коробка вскрыта только для проверки.", "Глобальная версия, все сервисы работают.",
           "Зарегистрирован в UzIMEI.", "Торг уместен."],
}

STORE_TEXT_NEW = [
    "Yangi, rasmiy kafolat 12 oy.", "Muddatli to‘lov: 3, 6 va 12 oyga.",
    "Eski telefoningizni trade-in orqali topshirib, chegirma olishingiz mumkin.",
    "Barcha qurilmalar UzIMEI’dan o‘tkazilgan.", "Do‘konimizga kelib, ko‘rib olishingiz mumkin: {address}.",
    "Shahar bo‘ylab yetkazib berish bepul.",
]
STORE_TEXT_USED = [
    "Ishlatilgan, do‘konimiz mutaxassislari tomonidan to‘liq tekshirilgan.", "Do‘kon kafolati 3 oy.",
    "Batareya holati {battery}%.", "Original ekran va kameralar, ta’mirlanmagan.",
    "Trade-in va muddatli to‘lov mavjud.", "Manzil: {address}.",
]

# Deliberately poor listings that a moderator rejects (shows the feedback flow)
REJECTED_SAMPLES = [
    ("Sotiladi. Narxi kelishiladi.",
     "Iltimos, telefonning holati haqida batafsil yozing (batareya holati, nuqsonlari, komplekti) va qurilmaning barcha tomonlaridan aniq rasmlar yuklang."),
    ("Telefon zo‘r, qo‘ng‘iroq qiling: 90 123 45 67, telegramda ham yozing.",
     "Tavsifda telefon raqami va kontaktlar ko‘rsatilishi mumkin emas — xaridorlar «Bog‘lanish» tugmasi orqali bog‘lanadi. Iltimos, raqamni olib tashlang."),
    ("Срочно продаю, цена ниже рынка!",
     "Narx bozor narxidan juda past ko‘rsatilgan. Iltimos, haqiqiy narxni kiriting va qurilma holatini batafsil yozing."),
    ("Yangi telefon, internetdan olingan rasmlar.",
     "Rasmlar sotilayotgan qurilmaga tegishli bo‘lishi kerak. Iltimos, telefoningizning haqiqiy rasmlarini yuklang."),
]

# Models that look the same from outside can share photo pools (more variety per listing)
PHOTO_SIBLINGS = {
    "Apple iPhone 17 Pro Max": ["Apple iPhone 17 Pro"], "Apple iPhone 17 Pro": ["Apple iPhone 17 Pro Max"],
    "Apple iPhone 16 Pro Max": ["Apple iPhone 16 Pro"], "Apple iPhone 16 Pro": ["Apple iPhone 16 Pro Max"],
    "Apple iPhone 15 Pro Max": ["Apple iPhone 15 Pro"], "Apple iPhone 15 Pro": ["Apple iPhone 15 Pro Max"],
    "Apple iPhone 14 Pro Max": ["Apple iPhone 14 Pro"], "Apple iPhone 14 Pro": ["Apple iPhone 14 Pro Max"],
    "Apple iPhone 13 Pro Max": ["Apple iPhone 13 Pro"], "Apple iPhone 13 Pro": ["Apple iPhone 13 Pro Max"],
}
