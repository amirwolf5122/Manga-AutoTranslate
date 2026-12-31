<div align="center">

# 📖 مترجم خودکار مانگا / مانهوا

[English README](README.en.md) · [فهرست کامل زبان‌ها](LANGUAGES.md)

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/amirwolf5122/Manga-AutoTranslate/blob/main/Manga_Translator_Colab.ipynb)
[![Open In marimo](https://marimo.io/shield.svg)](https://molab.marimo.io/github/amirwolf5122/Manga-AutoTranslate/blob/main/Manga-AutoTranslate.py/server)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![APK](https://img.shields.io/badge/APK-%D8%AF%D8%A7%D9%86%D9%84%D9%88%D8%AF-3DDC84?logo=android&logoColor=white)](https://github.com/amirwolf5122/Manga-AutoTranslate/releases/tag/app)
[![License](https://img.shields.io/badge/license-Non--Commercial-blue.svg)](LICENSE)

![app](examples/app.webp)

**ورودی** (پوشه / عکس / ZIP / PDF / URL) · **تشخیص حباب** RT-DETR · **OCR** Paddle / RapidOCR / OpenOCRv2 · **ترجمهٔ کل فصل در یک درخواست** · **پاکسازی دو-عکسی** · **رندر چندزبانه** · **خروجی:** PDF / ZIP / HTML / PSD

</div>


```sh
python manga.py -i chapter.zip -o chapter.pdf --ocr-lang en --target-lang ja
```

## 🖼️ نمونه خروجی

<table>
<tr><th>قبل</th><th>دیباگ</th><th>پاکسازی</th><th>بعد</th></tr>
<tr align="center">
<td><img src="examples/before.jpg" width="190" alt="صفحهٔ اصلی قبل از ترجمه"/></td>
<td><img src="examples/debug.jpg" width="190" alt="خروجی دیباگ با مربع رنگی"/></td>
<td><img src="examples/clear.jpg" width="190" alt="حباب پاک‌شده بدون آسیب به هنر"/></td>
<td><img src="examples/after.jpg" width="190" alt="صفحهٔ ترجمه‌شده به فارسی"/></td>
</tr>
</table>

---

## ✨ امکانات

<table>
<tr>
<td width="50%" valign="top">

**🌐 ترجمه**

- **یک درخواست برای کل فصل** + استریم با پیش‌نمایشِ زندهٔ «X/Y دیالوگ»
- **بریف داستان** (`--brief`) — AI یک‌بار کل فصل را می‌خواند و خلاصهٔ داستان + لحن شخصیت‌ها را می‌سازد تا لحن‌ها ثابت بمانند
- **واژه‌نامهٔ اسامی** (`--glossary`) — معادل‌های قفل‌شدهٔ `English=فارسی`؛ اسم‌های جدید خودکار یادشان می‌ماند و فصل بعد خودش خوانده می‌شود
- **تنظیمات ایمنی** (`--safety-settings`) در مدل‌های سازگار، تنظیم `BLOCK_NONE` را درخواست می‌کند. قوانین سرویس‌دهنده همچنان اعمال می‌شوند.
- **تفکر عمیق** (پیش‌فرض روشن) — Gemini: `thinkingLevel=high` · OpenAI-سازگارها: `reasoning_effort=high`
- سبک پرامپت: `professional` / `lite` + قابل‌ویرایش کامل (`--instruction`)
- لنگرِ سبک + ضدِ فیک · Temperature / Top-P قابل تنظیم

</td>
<td width="50%" valign="top">

**🔑 مدیریت API**

- **چرخش خودکار چند کلید و چند مدل** — لیست با کاما = زنجیرهٔ فال‌بک
- **ضدلیمیت Gemini** — پیسینگِ نرخ + تشخیص سهمیهٔ روزانه + دکمهٔ ↻ برای مدل‌های **رایگانِ** زنده
- **هر سرویسی** — Gemini + custom در همهٔ رابط‌ها؛ در CLI: OpenAI، DeepSeek، Groq، xAI، Together، OpenRouter، Ollama
- **تشخیص خودکار ۴ فرمت API** از روی لینک — OpenAI Chat / Responses / Anthropic / Google

</td>
</tr>
<tr>
<td valign="top">

**🧹 پاکسازی (دو-عکسی)**

- خروجی هرگز مستقیم اینپینت نمی‌شود: نسخهٔ اول خوب پاک می‌شود → نواحی متن **خط‌به‌خط** به نسخهٔ دوم (خروجی) منتقل می‌شوند → هنر و دیوارِ حباب **بیت‌به‌بیت همان عکس اصلی** می‌ماند
- پلکانِ خودکار: پرکردنِ صاف → LaMa (پچ‌به‌پچ) → OpenCV — یکسان روی GPU / CPU / گوشی
- ماسکِ فقط-حروف · دور دومِ جارو (لاتین + CJK) · گیتِ شاهدِ متن (جای بی‌متن هرگز اینپینت نمی‌شود)

</td>
<td valign="top">

**✍️ رندر چندزبانه**

- فونتِ جداگانه برای هر لحن (فریاد / زمزمه / فکر / system / …)؛ اندازه از ارتفاعِ واقعی خطوطِ OCR
- متنِ چرخیده و تیترهای **خمیده (قوسی)** با قوسِ واقعی
- پنجرهٔ سیستم (Status / Quest) خط‌به‌خط با فونتِ مخصوص

</td>
</tr>
<tr>
<td colspan="2" valign="top">

**🧰 سایر**

- **کشِ مرحله‌ای** — هر چیزی عوض شود فقط همان بخش دوباره اجرا می‌شود؛ «ادامهٔ هوشمند» با عوض‌شدنِ مدل / پرامپت / بریف / واژه‌نامه
- زبان OCR: انگلیسی / کره‌ای / ژاپنی / چینی (هر ترکیب)
- ورودیِ چندفصل: `*` همه · `,` چند لینک · `1 > 14.jpg` بازه از اول · `1 < 14.jpg` از آخر
- نشانکِ «استخراج عکس» برای سایت‌های کپچادار — لینکِ همهٔ عکس‌های فصل خودکار می‌نشیند (اندروید: دکمهٔ 🌐)
- دیباگ (مربعِ رنگی + خروجی) · خوانندهٔ زنده با مقایسهٔ قبل/بعد
- متن‌های مشترک رابط در [`manga_sections/05_ui_texts.py`](manga_sections/05_ui_texts.py) قرار دارند.

</td>
</tr>
</table>
## ⚡ اجرا

| روش | لینک / دستور |
|---|---|
| 📓 **Google Colab** (پیشنهادی) | [باز کردن نوت‌بوک](https://colab.research.google.com/github/amirwolf5122/Manga-AutoTranslate/blob/main/Manga_Translator_Colab.ipynb) ← `!bash manga.sh` |
| 🌐 **Molab Marimo** (پیشنهادی) | [باز کردن](https://molab.marimo.io/github/amirwolf5122/Manga-AutoTranslate/blob/main/Manga-AutoTranslate.py/server) ← `bash manga.sh` |
| 🤖 **اندروید — کامل** | [دانلود APK](https://github.com/amirwolf5122/Manga-AutoTranslate/releases/tag/app) (arm64 ~۸۵٫۵MB / armv7a ~۶۶٫۶MB / universal ~۱۲۲٫۳MB) — راهنما: [`android/README.md`](android/README.md) |
| ☁️ **مانگا کلود با ورود GitHub** | [Android · Windows x64/x86 · Linux x64/arm64/armhf](https://github.com/amirwolf5122/Manga-AutoTranslate/releases/tag/clouds) |
| 🛠 **Codespaces / Actions** | `bash manga.sh` — لینکِ عمومیِ خودکار |
| 💻 **لوکال** | پایین ⬇️ |

```bash
git clone https://github.com/amirwolf5122/Manga-AutoTranslate.git
cd Manga-AutoTranslate
Manga.bat        # ویندوز — منو: App / Web / CLI
bash manga.sh    # لینوکس / مک

# یا مستقیم:
python manga_app.py --web      # رابط وب
python manga_app.py            # پنجرهٔ دسکتاپ
python manga_app.py --cli      # CLI تعاملی
```

> محیط‌های پشتیبانی‌شده: ویندوز / لینوکس / مک (پنجرهٔ نیتیو) · Colab / Molab / Codespaces / Actions (وب + لینک عمومی) · اندروید

### 📱 کدام نسخهٔ اندروید؟

| 🌐 **مرورگر** | ☁️ **کلود** | 🏋️ **کامل** | |
|:---:|:---:|:---:|---|
| بدون نصب | ۱۸ تا ۲۱ مگابایت یا ۷۵ برای نسخهٔ کامل | ۶۷ تا ۱۲۳ مگابایت | **حجم** |
| روی سرور | روی سرور | داخل گوشی | **پردازش** |
| لازم | لازم | دریافت اولیه و سرویس‌های آنلاین | **اینترنت** |
| سریع‌ترین امتحان | گوشیِ کم‌جا | استفادهٔ همیشگی | **مناسبِ** |

<details>
<summary><b>⚙️ پارامترهای CLI — مرجع کامل</b></summary>

| پارامتر | توضیح | پیش‌فرض |
|---|---|---|
| `-i` / `-o` | ورودی / خروجی (`.pdf` `.zip` `.html` `.psd`) | اجباری |
| `--font` | فونت مناسب زبان خروجی | اختیاری |
| `--api-key` | کلید API (چندتایی با کاما = چرخش) | یا env `GEMINI_API_KEY` |
| `--model` | لیست مدل‌ها با کاما = فال‌بک خودکار | لیست رایگان Gemini |
| `--provider` | gemini / custom (+ سایر در CLI) | gemini |
| `--api-base` | دامنهٔ سرویس custom | — |
| `--ocr-lang` | en / ko / ja / zh (چندتایی) | en |
| `--target-lang` | کد یا نام زبان خروجی | fa |
| `--brief` | بریف داستان قبل از ترجمه | خاموش |
| `--glossary` | فایل واژه‌نامه `English=فارسی` | — |
| `--safety-settings` | درخواست BLOCK_NONE در صورت پشتیبانی | خاموش |
| `--deep-thinking` / `--no-deep-thinking` | تفکر عمیق | روشن |
| `--max-tokens` | سقف توکن خروجی: auto/8192/16384/32768/65536/custom | auto |
| `--temperature` / `--top-p` | خلاقیت مدل | auto / auto |
| `--prompt-mode` | professional / lite | خودکار |
| `--instruction` | فایل دستور مترجم (جایگزین کامل پرامپت) | — |
| `--clean-method` | lama-manga / lama-big / opencv | lama-manga |
| `--clean-only` | فقط پاکسازی (بدون ترجمه و کلید) | — |
| `--fake-translate` | تست بدون API (متن الکی) | — |
| `--clean-sfx` | پاکسازی SFX و متن استایل‌دار بیرون حباب | خاموش |
| `--active-tones` | فقط لحن‌های مشخص فعال بمانند | — |
| `--gpu` / `--cpu` | انتخاب سخت‌افزار | خودکار |
| `--debug` | مربع رنگی + خروجی دیباگ | — |
| `--workers` / `--batch-workers` | ورکر موازی OCR / پاکسازی | 3 / 3 |
| `--max-retries` | حداکثر تلاش (پیمایش زنجیرهٔ مدل‌ها) | 8 |
| `--api-timeout` | تایم‌اوت درخواست (ثانیه) | 30 |
| `--no-resume` / `--translate-retranslate` | شروع دوباره / ترجمهٔ از نو | ادامه |
| `--input` / `--output` | نام کامل گزینه‌های ورودی و خروجی | اجباری |
| `--reading-order` | جهت خواندن rtl یا ltr | زبان خروجی |
| `--device` | انتخاب پردازنده، cpu یا gpu یا auto | auto |
| `--lama` / `--lama-all` | فعال‌سازی Big LaMa روی CPU یا LaMa ONNX برای همهٔ نواحی | خاموش |
| `--keep-old` | نگهداری خروجی قبلی | خاموش |
| `--request-delay` | فاصلهٔ درخواست‌ها بر حسب ثانیه | 0 |
| `--bubbles-per-request` / `--min-translate-batch` | اندازهٔ دسته و حداقل دیالوگ در ترجمهٔ دسته‌ای | 15 / 15 |
| `--det-confidence` / `--min-confidence` | آستانهٔ تشخیص و استخراج | 0.16 / 0.12 |
| `--max-chunk-height` | حداکثر ارتفاع قطعه بر حسب پیکسل | 3500 |
| `--no-seam-repair` | غیرفعال‌سازی ترمیم حباب بریده | خاموش |
| `--img-format` / `--quality` / `--max-width` | فرمت، کیفیت و حداکثر عرض عکس. صفر عرض اصلی را حفظ می‌کند. | jpg / 90 / 0 |
| `--mask-padding` / `--pad-ratio` / `--inpaint-radius` | حاشیهٔ ماسک، نسبت حاشیه و شعاع ترمیم | 3 / 0.06 / 3 |
| `--mag-ratio` | نسبت بزرگ‌نمایی | 1.35 |
| `--no-two-pass-ocr` | غیرفعال‌سازی دور دوم استخراج | خاموش |
| `--no-brief` | غیرفعال‌سازی خلاصهٔ داستان | خاموش |
| `--no-style-fonts` | غیرفعال‌سازی فونت‌های لحن | خاموش |
| `--max-tokens-custom` | سقف توکن خروجی در حالت دلخواه | 4096 |

**فونت‌های لحن** — `--font-normal` · `--font-shout` · `--font-comedy-shout` · `--font-whisper` · `--font-sun-thought` · `--font-thought` · `--font-free` · `--font-free-text` · `--font-system` · `--font-monster` · `--font-cry` · `--font-fear` · `--font-broadcast` · `--font-letter` · `--font-narrator` · `--font-square-thought` · `--font-black` · `--font-explosion` · `--font-sfx`

</details>

> **🔑 لیمیت رایگان Gemini:** هر مدل رایگان سهمیهٔ روزانه دارد (به‌ازای هر کلید). برنامه خودش مدیریت می‌کند — فاصلهٔ امن بین درخواست‌ها؛ روی 429 اول کلید بعدی، بعد مدل بعدی؛ خطای سهمیهٔ روزانه فوراً تشخیص داده می‌شود؛ چند کلید + لیست چند-مدلی = چند برابر سهمیه.

---

## ⚠️ محدودیت‌ها

- تایتل‌های خیلی بزرگِ درهم‌با-نقاشی ممکن است کامل پاک نشوند؛ SFXهای هنری ترجمه نمی‌شوند (پاکسازی با `--clean-sfx`)
- روی CPU اینپینت LaMa کند است (نوارهای بلند باندبه‌باند)
- واترمارک‌های نصفه‌کاره گاهی به‌اشتباه دیالوگ تشخیص داده می‌شوند
- کیفیت ترجمه به مدل و OCR بستگی دارد؛ مدل‌های JSON-ناسازگار با `--max-retries` بیشتر امتحان شوند

---

## ☕ حمایت مالی

<div align="center">

ヾ(•ω•`)o

| 💎 **TON** | `UQBScvayaxagwTfRBhlLNaqw-sZuadlnBjSvn8OJz7XZJJzT` |
|:---:|:---|
| 🪙 **TRX** | `TMmLTaCjaW1L2xWZmpR2EBeNyCawCzEkwa` |

</div>

---

<div align="center">

**[مجوز غیرتجاری و انتشار با مجوز یکسان](LICENSE)** — استفاده فقط برای اهداف غیرتجاری مجاز است. سورس نسخه‌های تغییریافته باید با همین مجوز عمومی شود. حقوق آثار متعلق به پدیدآورندگان و ناشران آن‌هاست. این ابزار برای مطالعهٔ شخصی است.

**توسعه‌دهنده:** [amirwolf5122](https://github.com/amirwolf5122) · **تلگرام:** [@Amir_wolf512](https://t.me/Amir_wolf512)

</div>
