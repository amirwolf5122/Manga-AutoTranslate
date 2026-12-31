# Supported languages · زبان‌های پشتیبانی‌شده

[فارسی](README.md) · [English](README.en.md)

هر ردیف یک زبان خروجی است. ستون OCR برای ورودی عکس و ستون Home برای زبان رابط برنامه است.

- **OCR** has four source choices in the main interface. English (`en`), Chinese (`zh`), Japanese (`ja`) and Korean (`ko`).
- **Translation** offers 254 language and regional choices, plus custom names. Quality and availability depend on your translation model. The target controls the direction of translated text, including pencil edits. Selecting a translation language also sets **Reading order** to RTL or LTR. You can override it for the current chapter. Changing only the interface language leaves reading order untouched.
- **Interface** offers 163 choices, including Persian. Labels for uploads, sources, the reader and Neko are bundled with the app. Many are machine translated. Some labels fall back to English, particularly in Zulu. Technical logs and some native dialogs may appear in Persian.

The renderer tries the selected font and installed fonts first. For unsupported scripts it fetches a matching regular font from [Noto](https://github.com/notofonts/noto-fonts) or [Noto CJK](https://github.com/notofonts/noto-cjk) (SIL OFL), checks its SHA-256 digest and caches it on the machine that renders the chapter. Only the font is requested. The first download needs internet access and CJK fonts can be about 16 MB each. Set `MANGA_FONT_CACHE` to choose a cache directory or `MANGA_FONT_OFFLINE=1` to disable these fallback downloads. You can also supply your own font. Complex shaping depends on the platform’s Pillow build and available glyphs.

Every row is a preset translation target. **OCR** and **Home** show which entries are also available as image input and home screen languages. The two Chinese writing systems share one Chinese OCR setting.

| Language or variant | Native name | Target code | OCR | Home |
| --- | --- | --- | :---: | :---: |
| Abkhazian | Аԥсшәа | `ab` | — | — |
| Acehnese | Acehnese | `ace` | — | Yes |
| Acoli | Acoli | `ach` | — | Yes |
| Afar | Qafar | `aa` | — | — |
| Afrikaans | Afrikaans | `af` | — | Yes |
| Akan | Akan | `ak` | — | Yes |
| Albanian | shqip | `sq` | — | Yes |
| Amharic | አማርኛ | `am` | — | Yes |
| Arabic | العربية | `ar` | — | Yes |
| Aragonese | aragonés | `an` | — | — |
| Armenian | հայերեն | `hy` | — | Yes |
| Assamese | অসমীয়া | `as` | — | Yes |
| Avaric | Avaric | `av` | — | — |
| Avestan | Avestan | `ae` | — | — |
| Awadhi | Awadhi | `awa` | — | — |
| Aymara | Aymara | `ay` | — | Yes |
| Azerbaijani | azərbaycan | `az` | — | Yes |
| Balinese | Balinese | `ban` | — | Yes |
| Baluchi | بلۆچی | `bal` | — | — |
| Bambara | bamanakan | `bm` | — | Yes |
| Bangla | বাংলা | `bn` | — | Yes |
| Banjar | Banjar | `bjn` | — | — |
| Bashkir | башҡорт | `ba` | — | Yes |
| Basque | euskara | `eu` | — | Yes |
| Belarusian | беларуская | `be` | — | — |
| Bemba | Ichibemba | `bem` | — | Yes |
| Betawi | Betawi | `bew` | — | — |
| Bhojpuri | भोजपुरी | `bho` | — | Yes |
| Bikol | Bikol | `bik` | — | — |
| Bislama | Bislama | `bi` | — | — |
| Bodo | बर’ | `brx` | — | — |
| Bosnian | bosanski | `bs` | — | Yes |
| Brazilian Portuguese | Português do Brasil | `pt-BR` | — | — |
| Breton | brezhoneg | `br` | — | Yes |
| British English | British English | `en-GB` | — | — |
| Bulgarian | български | `bg` | — | Yes |
| Burmese | မြန်မာ | `my` | — | Yes |
| Canadian French | Français canadien | `fr-CA` | — | — |
| Cantonese | 粵語 | `yue` | — | Yes |
| Catalan | català | `ca` | — | Yes |
| Cebuano | Cebuano | `ceb` | — | Yes |
| Central Kurdish | کوردیی ناوەندی | `ckb` | — | Yes |
| Chamorro | Chamorro | `ch` | — | — |
| Chechen | нохчийн | `ce` | — | — |
| Chiga | Rukiga | `cgg` | — | Yes |
| Church Slavic | церковнослове́нскїй | `cu` | — | — |
| Chuvash | чӑваш чӗлхи | `cv` | — | — |
| Cornish | kernewek | `kw` | — | — |
| Corsican | corsu | `co` | — | Yes |
| Cree | Cree | `cr` | — | — |
| Crimean Tatar | Crimean Tatar | `crh` | — | Yes |
| Croatian | hrvatski | `hr` | — | — |
| Czech | čeština | `cs` | — | Yes |
| Danish | dansk | `da` | — | Yes |
| Dari | دری | `prs` | — | — |
| Dinka | Dinka | `din` | — | Yes |
| Divehi | ދިވެހިބަސް | `dv` | — | Yes |
| Dogri | डोगरी | `doi` | — | Yes |
| Dutch | Nederlands | `nl` | — | Yes |
| Dyula | Dyula | `dyu` | — | Yes |
| Dzongkha | རྫོང་ཁ | `dz` | — | Yes |
| Egyptian Arabic | العربية المصرية | `ar-EG` | — | — |
| English | English | `en` | Yes | Yes |
| Esperanto | Esperanto | `eo` | — | Yes |
| Estonian | eesti | `et` | — | Yes |
| Ewe | eʋegbe | `ee` | — | Yes |
| Faroese | føroyskt | `fo` | — | Yes |
| Fijian | Fijian | `fj` | — | — |
| Filipino | Filipino | `fil` | — | Yes |
| Finnish | suomi | `fi` | — | Yes |
| Fon | Fon | `fon` | — | Yes |
| French | français | `fr` | — | Yes |
| Friulian | furlan | `fur` | — | Yes |
| Fula | Pulaar | `ff` | — | — |
| Galician | galego | `gl` | — | Yes |
| Ganda | Luganda | `lg` | — | Yes |
| Georgian | ქართული | `ka` | — | Yes |
| German | Deutsch | `de` | — | Yes |
| Gilaki | Gilaki | `glk` | — | — |
| Gothic | Gothic | `got` | — | — |
| Greek | Ελληνικά | `el` | — | Yes |
| Guarani | avañe’ẽ | `gn` | — | Yes |
| Gujarati | ગુજરાતી | `gu` | — | Yes |
| Haitian Creole | Kreyòl Ayisyen | `ht` | — | Yes |
| Hakka Chinese | Hakka Chinese | `hak` | — | — |
| Hausa | Hausa | `ha` | — | Yes |
| Hebrew | עברית | `he` | — | Yes |
| Herero | Herero | `hz` | — | — |
| Hiligaynon | Hiligaynon | `hil` | — | — |
| Hindi | हिन्दी | `hi` | — | Yes |
| Hiri Motu | Hiri Motu | `ho` | — | — |
| Hmong | Hmong | `hmn` | — | Yes |
| Hungarian | magyar | `hu` | — | Yes |
| Icelandic | íslenska | `is` | — | Yes |
| Ido | Ido | `io` | — | — |
| Igbo | Asụsụ Igbo | `ig` | — | Yes |
| Iloko | Iloko | `ilo` | — | Yes |
| Indonesian | Indonesia | `id` | — | Yes |
| Interlingua | interlingua | `ia` | — | — |
| Interlingue | Interlingue | `ie` | — | — |
| Inuktitut | ᐃᓄᒃᑎᑐᑦ | `iu` | — | Yes |
| Inupiaq | Inupiaq | `ik` | — | — |
| Irish | Gaeilge | `ga` | — | Yes |
| Italian | italiano | `it` | — | Yes |
| Japanese | 日本語 | `ja` | Yes | Yes |
| Javanese | Jawa | `jv` | — | Yes |
| Kabyle | Taqbaylit | `kab` | — | — |
| Kalaallisut | kalaallisut | `kl` | — | — |
| Kannada | ಕನ್ನಡ | `kn` | — | Yes |
| Kanuri | Kanuri | `kr` | — | — |
| Kashmiri | کٲشُر | `ks` | — | — |
| Kazakh | қазақ тілі | `kk` | — | Yes |
| Khmer | ខ្មែរ | `km` | — | Yes |
| Kikuyu | Gĩgĩkũyũ | `ki` | — | — |
| Kinyarwanda | Ikinyarwanda | `rw` | — | Yes |
| Komi | Komi | `kv` | — | — |
| Kongo | Kongo | `kg` | — | — |
| Konkani | कोंकणी | `kok` | — | Yes |
| Korean | 한국어 | `ko` | Yes | Yes |
| Krio | Krio | `kri` | — | Yes |
| Kuanyama | Kuanyama | `kj` | — | — |
| Kyrgyz | кыргызча | `ky` | — | Yes |
| Lao | ລາວ | `lo` | — | Yes |
| Latin | Latina | `la` | — | Yes |
| Latvian | latviešu | `lv` | — | Yes |
| Ligurian | ligure | `lij` | — | Yes |
| Limburgish | Limburgish | `li` | — | — |
| Lingala | lingála | `ln` | — | Yes |
| Lithuanian | lietuvių | `lt` | — | Yes |
| Lombard | Lombard | `lmo` | — | Yes |
| Low German | Neddersass’sch | `nds` | — | — |
| Luba-Katanga | Tshiluba | `lu` | — | — |
| Luo | Dholuo | `luo` | — | Yes |
| Luxembourgish | Lëtzebuergesch | `lb` | — | Yes |
| Macedonian | македонски | `mk` | — | Yes |
| Madurese | Madurese | `mad` | — | — |
| Maithili | मैथिली | `mai` | — | Yes |
| Malagasy | Malagasy | `mg` | — | Yes |
| Malay | Melayu | `ms` | — | Yes |
| Malayalam | മലയാളം | `ml` | — | Yes |
| Maltese | Malti | `mt` | — | Yes |
| Manipuri | মৈতৈলোন্ | `mni` | — | — |
| Manx | Gaelg | `gv` | — | — |
| Marathi | मराठी | `mr` | — | Yes |
| Marshallese | Marshallese | `mh` | — | — |
| Marwari | Marwari | `mwr` | — | — |
| Mazanderani | مازرونی | `mzn` | — | — |
| Mexican Spanish | Español de México | `es-MX` | — | — |
| Min Nan Chinese | Min Nan Chinese | `nan` | — | — |
| Minangkabau | Minangkabau | `min` | — | Yes |
| Mizo | Mizo | `lus` | — | Yes |
| Mongolian | монгол | `mn` | — | Yes |
| Māori | Māori | `mi` | — | Yes |
| Nauru | Nauru | `na` | — | — |
| Navajo | Diné Bizaad | `nv` | — | — |
| Ndonga | Ndonga | `ng` | — | — |
| Neapolitan | Neapolitan | `nap` | — | — |
| Nepali | नेपाली | `ne` | — | Yes |
| Nigerian Pidgin | Naijíriá Píjin | `pcm` | — | — |
| North Ndebele | isiNdebele | `nd` | — | — |
| Northern Kurdish | Kurdî | `ku` | — | Yes |
| Northern Luri | لۊری شومالی | `lrc` | — | — |
| Northern Sami | davvisámegiella | `se` | — | Yes |
| Northern Sotho | Sesotho sa Leboa | `nso` | — | Yes |
| Norwegian | norsk | `no` | — | Yes |
| Norwegian Bokmål | norsk bokmål | `nb` | — | — |
| Norwegian Nynorsk | norsk nynorsk | `nn` | — | — |
| Nyanja | Nyanja | `ny` | — | Yes |
| N’Ko | ߒߞߏ | `nqo` | — | — |
| Occitan | occitan | `oc` | — | Yes |
| Odia | ଓଡ଼ିଆ | `or` | — | Yes |
| Ojibwa | Ojibwa | `oj` | — | — |
| Oromo | Oromoo | `om` | — | Yes |
| Ossetic | ирон | `os` | — | — |
| Pali | Pali | `pi` | — | — |
| Pampanga | Pampanga | `pam` | — | — |
| Pangasinan | Pangasinan | `pag` | — | — |
| Pashto | پښتو | `ps` | — | Yes |
| Persian | فارسی | `fa` | — | Yes |
| Polish | polski | `pl` | — | Yes |
| Portuguese | português | `pt` | — | Yes |
| Punjabi | ਪੰਜਾਬੀ | `pa` | — | Yes |
| Quechua | Runasimi | `qu` | — | Yes |
| Romanian | română | `ro` | — | Yes |
| Romansh | rumantsch | `rm` | — | — |
| Romany | Romany | `rom` | — | Yes |
| Rundi | Ikirundi | `rn` | — | — |
| Russian | русский | `ru` | — | Yes |
| Samoan | Samoan | `sm` | — | Yes |
| Sango | Sängö | `sg` | — | — |
| Sanskrit | संस्कृत भाषा | `sa` | — | Yes |
| Santali | ᱥᱟᱱᱛᱟᱲᱤ | `sat` | — | Yes |
| Sardinian | sardu | `sc` | — | — |
| Saudi Arabic | العربية السعودية | `ar-SA` | — | — |
| Scottish Gaelic | Gàidhlig | `gd` | — | Yes |
| Serbian | српски | `sr` | — | Yes |
| Serbo-Croatian | Serbo-Croatian | `sh` | — | — |
| Shona | chiShona | `sn` | — | Yes |
| Sichuan Yi | ꆈꌠꉙ | `ii` | — | — |
| Sicilian | sicilianu | `scn` | — | Yes |
| Silesian | ślōnski | `szl` | — | Yes |
| Simplified Chinese | 简体中文 | `zh` | Yes | Yes |
| Sindhi | سنڌي | `sd` | — | Yes |
| Sinhala | සිංහල | `si` | — | Yes |
| Slovak | slovenčina | `sk` | — | Yes |
| Slovenian | slovenščina | `sl` | — | Yes |
| Somali | Soomaali | `so` | — | Yes |
| South Ndebele | isiNdebele | `nr` | — | — |
| Southern Sotho | Sesotho | `st` | — | Yes |
| Spanish | español | `es` | — | Yes |
| Sundanese | Basa Sunda | `su` | — | Yes |
| Swahili | Kiswahili | `sw` | — | Yes |
| Swati | siSwati | `ss` | — | — |
| Swedish | svenska | `sv` | — | Yes |
| Syriac | ܣܘܪܝܝܐ | `syr` | — | — |
| Tagalog | Tagalog | `tl` | — | Yes |
| Tahitian | Tahitian | `ty` | — | — |
| Tajik | тоҷикӣ | `tg` | — | Yes |
| Tamil | தமிழ் | `ta` | — | Yes |
| Tatar | татар | `tt` | — | Yes |
| Telugu | తెలుగు | `te` | — | Yes |
| Tetum | Tetum | `tet` | — | Yes |
| Thai | ไทย | `th` | — | Yes |
| Tibetan | བོད་སྐད་ | `bo` | — | Yes |
| Tigrinya | ትግርኛ | `ti` | — | Yes |
| Tiv | Tiv | `tiv` | — | Yes |
| Tongan | lea fakatonga | `to` | — | Yes |
| Traditional Chinese | 繁體中文 | `zh-Hant` | — | Yes |
| Tsonga | Xitsonga | `ts` | — | Yes |
| Tswana | Setswana | `tn` | — | — |
| Tumbuka | Tumbuka | `tum` | — | Yes |
| Turkish | Türkçe | `tr` | — | Yes |
| Turkmen | türkmen dili | `tk` | — | Yes |
| Twi | Twi | `tw` | — | — |
| Ukrainian | українська | `uk` | — | Yes |
| Urdu | اردو | `ur` | — | Yes |
| Uyghur | ئۇيغۇرچە | `ug` | — | Yes |
| Uzbek | o‘zbek | `uz` | — | Yes |
| Venda | Tshivenḓa | `ve` | — | — |
| Venetian | veneto | `vec` | — | Yes |
| Vietnamese | Tiếng Việt | `vi` | — | Yes |
| Volapük | Volapük | `vo` | — | — |
| Walloon | walon | `wa` | — | — |
| Waray | Waray | `war` | — | — |
| Welsh | Cymraeg | `cy` | — | Yes |
| Western Frisian | Frysk | `fy` | — | Yes |
| Wolof | Wolof | `wo` | — | — |
| Xhosa | IsiXhosa | `xh` | — | Yes |
| Yakut | саха тыла | `sah` | — | Yes |
| Yiddish | ייִדיש | `yi` | — | Yes |
| Yoruba | Èdè Yorùbá | `yo` | — | Yes |
| Zaza | Zaza | `zza` | — | — |
| Zhuang | Vahcuengh | `za` | — | — |
| Zulu | isiZulu | `zu` | — | Yes |
