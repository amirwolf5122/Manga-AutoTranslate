<div align="center">

# 📖 Automatic Manga and Manhwa Translator

[راهنمای فارسی](README.md) · [Full list of supported languages](LANGUAGES.md)

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/amirwolf5122/Manga-AutoTranslate/blob/main/Manga_Translator_Colab.ipynb)
[![Open In marimo](https://marimo.io/shield.svg)](https://molab.marimo.io/github/amirwolf5122/Manga-AutoTranslate/blob/main/Manga-AutoTranslate.py/server)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![APK](https://img.shields.io/badge/APK-Download-3DDC84?logo=android&logoColor=white)](https://github.com/amirwolf5122/Manga-AutoTranslate/releases/tag/app)
[![License](https://img.shields.io/badge/license-Non--Commercial-blue.svg)](LICENSE)

![Manga AutoTranslate interface](examples/app.webp)

**Input** (folder / images / ZIP / PDF / URL) · **Bubble detection** RT-DETR · **OCR** Paddle / RapidOCR / OpenOCRv2 · **Single-request chapter translation** · **Two-image cleanup** · **Multilingual rendering** · **Output** PDF / ZIP / HTML / PSD

</div>

```sh
python manga.py -i chapter.zip -o chapter.pdf --ocr-lang en --target-lang ja
```

## 🖼️ Example output

<table>
<tr><th>Before</th><th>Debug</th><th>Cleaned</th><th>After</th></tr>
<tr align="center">
<td><img src="examples/before.jpg" width="190" alt="Original page before translation"/></td>
<td><img src="examples/debug.jpg" width="190" alt="Colored boxes mark detected text"/></td>
<td><img src="examples/clear.jpg" width="190" alt="Bubbles after text removal"/></td>
<td><img src="examples/after.jpg" width="190" alt="Persian translation in the original bubbles"/></td>
</tr>
</table>

---

## ✨ Features

<table>
<tr>
<td width="50%" valign="top">

**🌐 Translation**

- **One request for the chapter** in the standard streaming flow, with a live count of completed dialogue lines.
- **Story brief** (`--brief`) can generate a synopsis and character voices before translation to keep the dialogue consistent. A separate brief adds a model request.
- **Name glossary** (`--glossary`) locks one `source=translation` pair per line. The app can remember new names and reuse them in later chapters.
- **Safety settings** (`--safety-settings`) request Google's `BLOCK_NONE` where supported. Provider rules still apply.
- **Deep thinking** is on by default. Supported Gemini models can use `thinkingLevel=high` and OpenAI-compatible models can use `reasoning_effort=high`.
- **Prompt style** supports `professional` and `lite`. Replace the entire prompt with `--instruction`.
- Style guidance and checks for placeholder translations, with adjustable temperature and top-p.

</td>
<td width="50%" valign="top">

**🔑 API management**

- **Multiple keys and models** form a fallback chain. Separate entries with commas.
- **Gemini quotas** include request pacing, daily quota detection and a refresh button for available free models.
- **Providers** include Gemini and custom services in the interface. The CLI also offers OpenAI, DeepSeek, Groq, xAI, Together, OpenRouter and Ollama.
- **Endpoint detection** recognizes OpenAI Chat Completions, OpenAI Responses, Anthropic Messages and Google API formats from the URL.

</td>
</tr>
<tr>
<td valign="top">

**🧹 Two-image cleanup**

- The app cleans a working copy and transfers masked text areas to the output line by line. This limits changes to artwork and bubble borders.
- Simple backgrounds can use flat fills. More complex areas use LaMa in patches, with OpenCV available as a fallback on CPU, GPU and mobile builds.
- Glyph masks, a second pass for Latin and CJK remnants, and checks for visible text help prevent unnecessary inpainting.

</td>
<td valign="top">

**✍️ Multilingual rendering**

- Different fonts for shouts, whispers, thoughts, system text and other styles. Text sizing uses the measured height of OCR lines.
- Support for rotated text and headings that follow a curved baseline.
- Status and quest panels are typeset line by line with a dedicated font.

</td>
</tr>
<tr>
<td colspan="2" valign="top">

**🧰 More tools**

- **Stage caching and resume** reuse completed work when changing the model, prompt, story brief or glossary.
- Combine English, Korean, Japanese and Chinese OCR. Keep page images in order so the app can recognize text split across adjacent edges.
- Multi-chapter input supports `*` for all, `,` for several links, `1 > 14.jpg` for a range from the start and `1 < 14.jpg` for a range from the end.
- For sites that request verification, complete it in the browser, then use the image extraction bookmarklet to collect chapter links. On Android, use the 🌐 button.
- Debug mode draws colored boxes and saves an extra output. The live reader supports before-and-after comparison.
- Shared interface strings live in [`manga_sections/05_ui_texts.py`](manga_sections/05_ui_texts.py).

</td>
</tr>
</table>

## ⚡ Run the app

| Method | Link or command |
|---|---|
| 📓 **Google Colab** (recommended) | [Open the notebook](https://colab.research.google.com/github/amirwolf5122/Manga-AutoTranslate/blob/main/Manga_Translator_Colab.ipynb) and run `!bash manga.sh` |
| 🌐 **Molab / marimo** (recommended) | [Open the project](https://molab.marimo.io/github/amirwolf5122/Manga-AutoTranslate/blob/main/Manga-AutoTranslate.py/server) and run `bash manga.sh` |
| 🤖 **Full Android app** | [Download the APK](https://github.com/amirwolf5122/Manga-AutoTranslate/releases/tag/app) for ARM64 (~85.5 MB), ARMv7 (~66.6 MB) or Universal (~122.3 MB). See [the Android guide](android/README.md). |
| ☁️ **Manga Cloud with GitHub sign-in** | [Android · Windows x64/x86 · Linux x64/arm64/armhf](https://github.com/amirwolf5122/Manga-AutoTranslate/releases/tag/clouds) |
| 🛠 **Codespaces / Actions** | `bash manga.sh` can generate a public web link. Keep it private. |
| 💻 **Local** | Follow the commands below. |

```bash
git clone https://github.com/amirwolf5122/Manga-AutoTranslate.git
cd Manga-AutoTranslate
Manga.bat        # Windows menu with App / Web / CLI
bash manga.sh    # Linux or macOS

# Or launch an interface directly
python manga_app.py --web      # Web interface
python manga_app.py            # Desktop window
python manga_app.py --cli      # Interactive terminal
```

> Supported environments include Windows, Linux and macOS desktop windows, Colab, Molab, Codespaces and Actions web sessions, and Android. Allow time for model downloads on first use.

### 📱 Which Android version should I choose?

| | 🌐 Browser | ☁️ Cloud | 🏋️ Full app |
|---|:---:|:---:|:---:|
| **Download** | None | 18–21 MB or 75 MB for Universal | 67–123 MB |
| **Processing** | Server | Server | Phone |
| **Internet** | Required | Required | First downloads and online services |
| **Best for** | Quick trial | Limited storage | Regular on-device use |

<details>
<summary><b>⚙️ CLI options — full reference</b></summary>

| Option | Purpose | Default |
|---|---|---|
| `-i` / `-o` | Input and output paths (`.pdf` `.zip` `.html` `.psd`) | Required |
| `--font` | TTF or OTF suitable for the target language | Optional |
| `--api-key` | Translation key. Separate multiple keys with commas for rotation. | Provider environment variable, e.g. `GEMINI_API_KEY` |
| `--model` | Comma-separated fallback models | Provider preset |
| `--provider` | Gemini, custom or another CLI provider | `gemini` |
| `--api-base` | Custom service URL | — |
| `--ocr-lang` | One or more source codes separated by spaces, e.g. `ja en` | `en` |
| `--target-lang` | Output language code or name | `fa` |
| `--brief` | Generate a story brief before translation | Off |
| `--glossary` | Text file with one `source=translation` pair per line | — |
| `--safety-settings` | Request `BLOCK_NONE` where supported | Off |
| `--deep-thinking` / `--no-deep-thinking` | Enable or disable model reasoning | On |
| `--max-tokens` | Output limit. Choose auto, 8192, 16384, 32768, 65536 or custom. | `auto` |
| `--temperature` / `--top-p` | Sampling settings, selected automatically by model | `auto` / `auto` |
| `--prompt-mode` | Professional or lite instructions | Automatic selection |
| `--instruction` | File replacing the full translator instruction | — |
| `--clean-method` | `lama-manga`, `lama-big` or `opencv` | `lama-manga` |
| `--clean-only` | Remove text without translation or a key | Off |
| `--fake-translate` | Preview the layout with sample text and no API call | Off |
| `--clean-sfx` | Remove sound effects and stylized text outside bubbles | Off |
| `--active-tones` | Comma-separated list of enabled styles | — |
| `--gpu` / `--cpu` | Force hardware selection | Automatic |
| `--debug` | Save an extra output with color-coded boxes | Off |
| `--workers` / `--batch-workers` | Processing workers and parallel translation batches | 3 / 3 |
| `--max-retries` | Translation retry limit across the model chain | 8 |
| `--api-timeout` | Request timeout in seconds | 30 |
| `--no-resume` / `--translate-retranslate` | Start over or redo translation while reusing OCR and cleanup | Resume |
| `--input` / `--output` | Long forms of -i and -o | Required |
| `--reading-order` | Reading direction, rtl or ltr | Target language |
| `--device` | Choose auto, cpu or gpu | auto |
| `--lama` / `--lama-all` | Enable Big LaMa on CPU or use LaMa ONNX for all regions | Off |
| `--keep-old` | Keep old output | Off |
| `--request-delay` | Seconds between requests | 0 |
| `--bubbles-per-request` / `--min-translate-batch` | Batch size and minimum dialogue count for batched translation | 15 / 15 |
| `--det-confidence` / `--min-confidence` | Detection and recognition thresholds | 0.16 / 0.12 |
| `--max-chunk-height` | Maximum segment height in pixels | 3500 |
| `--no-seam-repair` | Disable split bubble repair | Off |
| `--img-format` / `--quality` / `--max-width` | Image format, quality and width limit. Zero keeps original width. | jpg / 90 / 0 |
| `--mask-padding` / `--pad-ratio` / `--inpaint-radius` | Mask margin, padding ratio and inpainting radius | 3 / 0.06 / 3 |
| `--mag-ratio` | Magnification ratio | 1.35 |
| `--no-two-pass-ocr` | Disable the second OCR pass | Off |
| `--no-brief` | Disable the story brief | Off |
| `--no-style-fonts` | Disable style-specific fonts | Off |
| `--max-tokens-custom` | Output token limit in custom mode | 4096 |

**Style fonts** — `--font-normal` · `--font-shout` · `--font-comedy-shout` · `--font-whisper` · `--font-sun-thought` · `--font-thought` · `--font-free` · `--font-free-text` · `--font-system` · `--font-monster` · `--font-cry` · `--font-fear` · `--font-broadcast` · `--font-letter` · `--font-narrator` · `--font-square-thought` · `--font-black` · `--font-explosion` · `--font-sfx`

</details>

> **Gemini free-tier limits** depend on the model and project. The app spaces requests, checks daily quota errors and can try the next key or model on HTTP 429. Keys within one project may share limits.

---

## ⚠️ Limitations

- Large titles intertwined with artwork can leave traces. Artistic sound effects may remain untranslated. Use `--clean-sfx` to remove them where possible.
- LaMa inpainting on the CPU can be slow, especially on tall strips processed in bands.
- Partial watermarks can be mistaken for dialogue.
- Translation quality depends on OCR and the model. For occasional malformed JSON, adjust `--max-retries`. Persistent failures may require a model with better structured output support.

---

## ☕ Support the project

<div align="center">

ヾ(•ω•`)o

| 💎 **TON** | `UQBScvayaxagwTfRBhlLNaqw-sZuadlnBjSvn8OJz7XZJJzT` |
|:---:|:---|
| 🪙 **TRX** | `TMmLTaCjaW1L2xWZmpR2EBeNyCawCzEkwa` |

</div>

---

<div align="center">

**[Non-Commercial Share-Alike License](LICENSE)** — Non-commercial use only. Modified versions must make their source publicly available under the same license. Manga and manhwa rights belong to their creators and publishers. This tool is intended for personal reading.

**Developer** [amirwolf5122](https://github.com/amirwolf5122) · **Telegram** [@Amir_wolf512](https://t.me/Amir_wolf512)

</div>
