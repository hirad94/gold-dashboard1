# 📊 داشبورد صندوق‌های طلا | شاگرد تنبل بازار

داشبورد ارزش معاملات روزانه صندوق‌های طلا با به‌روزرسانی خودکار از TSETMC.

## 🚀 راه‌اندازی روی GitHub Pages

### مرحله ۱ — ساخت Repository
1. روی GitHub یه repository جدید بساز (مثلاً `gold-dashboard`)
2. گزینه **Public** رو انتخاب کن

### مرحله ۲ — آپلود فایل‌ها
تمام این فایل‌ها رو آپلود کن:
```
gold-dashboard/
├── index.html              ← صفحه اصلی داشبورد
├── historical_data.json    ← داده‌های تاریخی
├── update_data.py          ← اسکریپت آپدیت روزانه
└── .github/
    └── workflows/
        └── update.yml      ← تنظیم GitHub Actions
```

### مرحله ۳ — فعال‌سازی GitHub Pages
1. برو به **Settings → Pages**
2. در بخش Source، **Deploy from a branch** رو انتخاب کن
3. Branch: **main** | Folder: **/ (root)**
4. روی **Save** کلیک کن

### مرحله ۴ — فعال‌سازی GitHub Actions
1. برو به تب **Actions**
2. روی **I understand my workflows** کلیک کن (اگه لازم بود)
3. برای تست دستی: **Actions → Update Gold Fund Dashboard → Run workflow**

## ⚙️ نحوه کارکرد

- هر روز شنبه تا چهارشنبه ساعت **۱۷:۰۵ تهران**، GitHub Action اجرا می‌شه
- اسکریپت Python داده هر صندوق رو از TSETMC می‌گیره
- مجموع ارزش معاملات همه صندوق‌های طلا محاسبه می‌شه
- `historical_data.json` و `index.html` آپدیت می‌شن و commit می‌شن
- سایت GitHub Pages خودکار deploy می‌شه

## 📊 صندوق‌های پوشش‌داده‌شده
- طلا (لوتوس)
- عیار (مفید)
- گوهر (کیان)
- مثقال (آگاه)
- کهربا
- زر
- گنج (کاردان)
- آلتون
- نفیس (صبا)

## 🔗 لینک‌ها
- کانال: [t.me/shagerdebazar](https://t.me/shagerdebazar)
- منبع داده: [tsetmc.com](https://tsetmc.com)
