# Проверка музыки на авторские права

Дата проверки: 2026-12-16. Проверялись только треки, которые реально звучат в миксе (`core/cue_sheet.py`).
Это оценка рисков по открытым источникам, а не юридическое заключение. Микс и `cue_sheet.py` не менялись.

## 1. Mixkit (9 треков) — риск низкий

| Сцена | Трек | Mixkit ID |
|---|---|---|
| 1 | A Decade in Beijing | 863 |
| 2 | Kodama Night Town | 114 |
| 2 | Skyline | 601 |
| 2 | Little Bells | 506 |
| 3 | Serene Moments | 27 |
| 4 | Kidding Around | 9 |
| 4 | Feeling Happy | 5 |
| 4 | Owies Ukulele | 1072 |
| 6 | Tinsel and Mistletoe | 93 |

Лицензия: [Mixkit Free License](https://mixkit.co/license/) — бесплатно, в т. ч. для коммерческих видеопроектов (YouTube, соцсети, реклама онлайн), титры не обязательны.
Ограничения: нельзя использовать для ТВ/радио-вещания, игр, на физических носителях (CD/DVD) и перепродавать как библиотеку.
Остаточный риск: автоматическая система YouTube (Content ID) иногда даёт ложные заявки на стоковую музыку. Если придёт заявка — отправить спор со ссылкой на страницу трека (URL лежат в `sounds/manifest.json` и `sounds/index.csv`, поля `page` / `url`).

## 2. `sounds/songs/` (4 файла) — лицензия в проекте не записана

В отличие от Mixkit, для этих файлов в `manifest.json`/`index.csv` нет источника и лицензии.

| Файл | Где звучит | Что известно | Риск |
|---|---|---|---|
| ⭐ Journey To The Stars (SavfkMusic) | сцена 5, `cue_sheet.py:229` | В названии файла «Copyright Free». Найден пост, где трек приписан Savfk под CC BY 4.0 (подтверждения на странице автора не найдено). | Низкий–средний. По CC BY нужны **титры**: автор, название, ссылка на лицензию. Без титров лицензия нарушена. |
| Carol of the Bells — EPIC VERSION (Samuel Kim) | сцена 5, `cue_sheet.py:230` | Мелодия (Леонтович, 1919) — общественное достояние, но **аранжировка и запись Samuel Kim защищены**. Лицензии на повторное использование не найдено. | **Высокий** (Content ID, блокировка/монетизация). Нужно письменное разрешение автора или замена трека. |
| Silent Night — Instrumental | сцена 5, `cue_sheet.py:232` | Композиция (1818) — PD. Исполнитель/запись неизвестны. | Средний: права на **запись** не подтверждены. |
| O Holy Night — Instrumental | сцена 6, `cue_sheet.py:322` | Композиция (1847) — PD. Исполнитель/запись неизвестны. | Средний: то же самое. |

## 3. Рекомендации

1. Если фильм будет публиковаться (YouTube и т. п.): заменить Carol of the Bells (Samuel Kim) и две «Instrumental» записи на треки из Mixkit (папки `music/05_ski_descent`, `music/06_market_cafe`, `music/07_credits`) либо на записи с явной PD/CC0-лицензией (проверять именно **запись**, не только мелодию).
2. Journey To The Stars: оставить только с титрами, например «Music: “Journey To The Stars” by Savfk, CC BY 4.0, https://creativecommons.org/licenses/by/4.0/». Перед публикацией открыть страницу автора и подтвердить лицензию.
3. Для каждого файла в `sounds/songs/` дописать источник и лицензию в `manifest.json`, чтобы проверка повторялась.
4. Места замены в `core/cue_sheet.py`: строки 229–232 (сцена 5), строка 322 (сцена 6); после замены пересобрать аудио (`tools/mix_soundtrack.py`).
5. Для личного, непубличного просмотра риска нет; он появляется при публикации.

## 4. Не проверялось
- SFX и эмбиент (Mixkit + 54 файла Generated/CC0) — это не музыка; лицензии записаны в `manifest.json`.
- Файлы `sounds/music_winter_theme.wav` и `sounds/generated/winter_film_mix.wav` — собственный синтез проекта (`core/audio.py`); в `cue_sheet.py` (финальный микс) они не участвуют, внешних авторских прав на них нет.

## 5. Свободные аналоги в `sounds/songs/` (скачаны 2026-12-16)

**В миксе не участвуют.** Это кандидаты на замену; `core/cue_sheet.py` не менялся, старые треки не удалялись. Имена начинаются с `FREE_`, чтобы `tools/mixlib.py:resolve()` по-прежнему находил исходные файлы по префиксам `songs/Carol`, `songs/Silent`, `songs/O Holy`, `songs/⭐` (проверено).

| Новый файл | Аналог для | Источник | Лицензия | Длина | MD5 |
|---|---|---|---|---|---|
| `FREE_01_Carol_of_the_Bells_orchestral_SheetSound.mp3` | Carol of the Bells — EPIC VERSION | [SheetSound SS 108](https://sheetsound.com/music/carol-of-the-bells-orchestral) · [MP3](https://sheetsound.com/media/music/carol-of-the-bells-orchestral.mp3) | Free to use, no credit required. Мелодия Леонтовича (1916) — PD; аранжировка и запись — SheetSound, 2026. Инструментал (английский текст Уилхауски 1936 г. не используется). | 63.6 с | `c8a1b72d866db4a85055f84706365061` |
| `FREE_02_Silent_Night_piano_HymnCommons_PD.mp3` | Silent Night — Instrumental | [Hymn Commons](https://hymncommons.org/hymn-commons-home/christmas-public-domain-carols) · [MP3](https://hymncommons.org/wp-content/uploads/2025/11/silent-night.mp3) | Public domain (автор сайта прямо заявляет, что все файлы, включая записи, общественное достояние). | 105.9 с | `1c1e96e04451a6f58754d5af450a5aec` |
| `FREE_03_O_Holy_Night_piano_HymnCommons_PD.mp3` | O Holy Night — Instrumental | [Hymn Commons](https://hymncommons.org/hymn-commons-home/christmas-public-domain-carols) · [MP3](https://hymncommons.org/wp-content/uploads/2025/11/o-holy-night.mp3) | Public domain (то же заявление автора; композиция Адама, 1847). | 280.8 с | `153471de0267f19f0cc663268826d877` |
| `FREE_04_Journey_With_No_Name_CC0.mp3` | ⭐ Journey To The Stars (Savfk) | [OpenGameArt, iamoneabe](https://opengameart.org/content/journey-with-no-name) | CC0 1.0 Universal (титры не нужны). | 128.0 с | `812995fe2ec8747817de674c47454790` |

Длительности проверены `ffprobe`. При замене в миксе учесть тайминг `cue_sheet.py` (24 fps): Journey — ~45 с с `src_in=118`, Carol — ~212 с (с вырезкой 88.4–122.0 с), Silent — ~64 с, O Holy — ~62 с. Короткие треки нужно заранее зациклить (например, `ffmpeg -stream_loop`) или сдвинуть `src_in`; `music_item()` цикла не делает.


## 6. Статус на 2026-12-19: публикация без титров

Требование: в фильме **нет титров**, музыка должна быть без авторских прав и без обязательной атрибуции. Полный разбор звука — `sounds/AUDIO_AUDIT_2026-12-19.md`. Файлы микса и `cue_sheet.py` этой проверкой не менялись.

| Музыка в миксе | Итог |
|---|---|
| 9 треков Mixkit (сцены 1, 2, 3, 4, 6) | **Годится**: титры не нужны. Перед публикацией перечитать лицензию и сохранить страницы треков. |
| Journey To The Stars (Savfk, сцена 5) | **Не годится**: CC BY 4.0 требует титры. Замена: `songs/Free/FREE_04_Journey_With_No_Name_CC0.mp3` (128 с, нужно ~45 с) или Mixkit «Vastness» (`music/03_cablecar/01`, 230 с). |
| Carol of the Bells EPIC (Samuel Kim, сцена 5) | **Не годится**: лицензии нет. `FREE_01_…SheetSound` — всего 64 с, а в миксе трек занимает кадры 1280–5400 (172 с) с «дропом» на арке (кадры 4633–4700). Одной заменой не обойтись: основная музыка спуска — две Mixkit-композиции встык («Ride the Waves» 114 с → «Golden Storm» 95 с, запасные: Epical Drums 01/05, Daredevil), а SheetSound-версию можно оставить коротким эпизодом (например, воссоединение, кадры 5461–5590). Кульминацию подогнать через `at` / `src_in`. |
| Silent Night — Instrumental (сцена 5) | **Не годится** (права на запись не подтверждены). Замена: `FREE_02_Silent_Night_piano_HymnCommons_PD` (106 с, нужно ~30 с). |
| O Holy Night — Instrumental (сцена 6) | **Не годится** (то же). Замена: `FREE_03_O_Holy_Night_piano_HymnCommons_PD` (281 с, нужно ~62 с: подобрать `src_in`, кульминация — на приветствии, кадр 1826). |

Что учесть:
- Заявления «общественное достояние» (HymnCommons) и «без указания автора» (SheetSound) — слова авторов сайтов, независимого подтверждения нет. Перед публикацией сохранить скриншоты страниц.
- `music_item()` треки не зацикливает: короткий трек нужно заранее подготовить или выбрать `src_in`.
- Папка `sounds/songs/` исключена из git (`.gitignore`), поэтому записи о лицензиях для неё живут только здесь и в `manifest.json` (после замены дописать туда источник и лицензию).
- Любая новая музыка и SFX: только Mixkit, CC0 (Freesound с фильтром CC0, OpenGameArt) или иное без атрибуции. **CC BY нельзя**: она требует титры.
- После замены треков пересобрать микс: `py -3 tools/mix_soundtrack.py` (с актуальным `render/audio/motion_cues.json`, см. `AUDIO_AUDIT_2026-12-19.md`, раздел 3.1).

## 7. Замена Carol of the Bells EPIC (Samuel Kim): поиск 2026-12-19, вечер

Отдельный запрос: замена именно этого трека на запись **без слов, в том же эпическом зимнем стиле и без обязательной атрибуции**. Текущий микс (`core/cue_sheet.py:233`): кадры 1280–5400 (171,7 с экрана; с учётом слоу-мо 4620–4780 на скорости 0,55 аудио расходуется ~168,7 с), провал-разгон перед аркой и «дроп» на губе арки (кадры 4633–4700, по звуку — 140,3 с от начала куска при `src_in=0`). Оригинал Samuel Kim — 189,4 с.

**Что проверялось и почему не подошло:**

- **Mixkit**: трека «Carol of the Bells» в каталоге нет (есть «A Christmas Carol» — другое сочинение).
- **Freesound, фильтр CC0**: «Carol of the Bells» и «epic christmas orchestral» — 0 результатов.
- **Internet Archive**: единственная версия с меткой CC0 (`CarolOfTheBells_710`, Ted Chen) по описанию загрузчика — аранжировка-«практика» с отрывком **саундтрека «The Rock» Ханса Циммера**; загрузчик не может отдать в CC0 чужую запись, поэтому файл отклонён, несмотря на метку. Остальные IA-записи либо без лицензии, либо CC BY-NC-ND, либо рипы коммерческих версий.
- **Sauniks — Carol Of The Bells (Wikimedia Commons)**: CC BY 3.0 (нужны титры) и стиль — дабстеп, не эпический оркестр.
- **Pixabay Music**: с этой сети сайт стабильно отвечает 403 — проверить каталог и скачать не удалось (не утверждение об отсутствии треков).

**Скачаны в `sounds/songs/Free/` (в микс пока не подключены, `resolve('songs/Carol')` по-прежнему находит Samuel Kim):**

| Новый файл | Что это | Лицензия | Длина | MD5 |
|---|---|---|---|---|
| `FREE_05_Carol_of_the_Bells_concert_band_USAF_PD.mp3` | Та же мелодия Carol of the Bells; концертный духовой оркестр **United States Air Force Band of the Rockies** (*Christmas from the Rockies*, 1993), без слов. Источник: [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Carol_of_the_Bells_-_Concert_Band_-_United_States_Air_Force_Band_of_the_Rockies.mp3), оригинал — `music.af.mil` (Public Domain Music) | **Public domain**: композиция Леонтовича (умер в 1921) — PD; исполнение и запись ВВС США — PD-USGov. Титры не нужны | 165,4 с, MP3 128 кбит/с | `3bfcf9a56f605f2847f26473ff6ef173` |
| `FREE_06_A_Christmas_Overture_concert_band_USAF_PD.mp3` | «A Christmas Overture» (MSgt Bruce Penticoff), USAF Reserve Band, концертный оркестр, без слов (*Sounds Of The Season*, 1993) — запасной длинный вариант в празднично-эпическом духе, не сама мелодия Carol. Источник: [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:A_Christmas_Overture_-_Concert_Band_-_United_States_Air_Force_Reserve_Band.mp3) | **Public domain** (PD-USGov: композиция, исполнение и запись) | 353,9 с, MP3 192 кбит/с | `8712a0d0d7a2eb962a1bb3eb1b5c29a1` |

**Fit под микс (замерено по RMS):**

- `FREE_05` при `src_in=0` ложится почти идеально: тихий разгон на 130–140 с и самая громкая часть трека на 140–160 с — это ровно «дроп» на губе арки (кадр 4646 = 140,3 с). Хватает на 165,4 с при нужных ~168,7 с — нехватка ~3 с приходится на 5-секундный фейдаут, где уже звучит Silent Night (старт с кадра 5270).
- `FREE_06` длиннее нужного: кусок на весь спуск берётся через `src_in` ≈ 183–190 (кульминация увертюры на 315–345 с соответственно попадает на арку), остаток не используется.
- Честная оговорка по стилю: оба файла — **концертный духовой оркестр**, а не трейлерный гибрид Samuel Kim (струнные остинато + хор + большие барабаны). Ближе всего по стилю к оригиналу остаётся `FREE_01` (SheetSound, оркестр с литаврами), но у неё только 63,6 с — на весь спуск её не хватает. Трейлерной оркестровой версии Carol длиной ≥170 с с чистой лицензией в открытых каталогах не нашлось.

## 8. Запасные варианты для остальных песен и новогодний пул: 2026-12-19

По запросу «ещё пару запасных вариантов для других песен» + поиск по тегам зима / новый год / рождество / Christmas / Xmas / winter holidays. Скачано 11 файлов в `sounds/songs/Free/` (`FREE_07`–`FREE_17`), в микс не подключены (`resolve()` по-прежнему находит оригиналы). Все — инструментал без слов и без обязательной атрибуции:

**Источники лицензий:** SheetSound — «Free to use · No credit required» (мелодии традиционные/PD, аранжировка и запись SheetSound; MP3 320 кбит/с). HymnCommons — заявление автора сайта, что все файлы включая записи в общественном достоянии (та же оговорка, что в разделе 6; MP3 128 кбит/с, 32 кГц). USAF — Wikimedia Commons: `LicenseShortName=Public domain`, `AttributionRequired=false`; композиция PD, исполнение и запись ВВС США — PD-USGov.

| Файл | Слот / куда подойдёт | Источник | Длина | MD5 |
|---|---|---|---|---|
| `FREE_07_Trailer_Dawn_epic_SheetSound.mp3` | Замена Journey (подъём сцены 5, нужно ~58 с; эпичный трейлерный инструментал, `src_in=0`) | SheetSound, «Trailer Dawn» (cinematic trailer) | 72,8 с | `b3ac1525cb31e09a819ccc56b65a75d7` |
| `FREE_08_Silent_Night_piano_SheetSound.mp3` | Запасной Silent Night (сумерки сцены 5, нужно ~30 с) | SheetSound, solo piano | 136,6 с | `a97f394b19f6bdd3d0b0da2ec77613c6` |
| `FREE_09_Silent_Night_organ_HymnCommons_PD.mp3` | Запасной Silent Night, органная версия (другая запись, не дубль `FREE_02` — проверено корреляцией) | HymnCommons | 105,9 с | `934fd92b128c0154274cad4b1e391ed4` |
| `FREE_10_O_Holy_Night_concert_band_USAF_PD.mp3` | Запасной O Holy Night (сцена 6, нужно ~62 с, кульминация на приветствии — подбирать `src_in`) | USAF Band of the Golden West, концертный оркестр; Adam (ум. 1856) и Dwight (ум. 1893) — PD, аранжировка/исполнение/запись — PD-USGov; [страница файла](https://commons.wikimedia.org/wiki/File:Cantique_de_No%C3%ABl_(O_Holy_Night)_-_Concert_Band_-_United_States_Air_Force_Band_of_the_Golden_West.mp3) | 248,6 с | `751850a343bd890ccf85218912ab5abf` |
| `FREE_11_O_Holy_Night_organ_HymnCommons_PD.mp3` | Запасной O Holy Night, орган (другая запись, не дубль `FREE_03`) | HymnCommons | 280,8 с | `fb148d05e2f7ff8866ffd7209a00db99` |
| `FREE_12_God_Rest_Ye_Merry_Gentlemen_orchestral_SheetSound.mp3` | Общий пул: энергичный оркестровый рождественский | SheetSound, orchestral instrumental | 101,5 с | `426d7b1d031b64d7dab3e82e55b9c75d` |
| `FREE_13_Joy_to_the_World_orchestral_SheetSound.mp3` | Общий пул: оркестровый рождественский | SheetSound, orchestral instrumental | 85,7 с | `3c0c1c416b99b1922ab3a3c9aa583543` |
| `FREE_14_Deck_the_Halls_festive_SheetSound.mp3` | Общий пул: праздничный инструментал (вместо версии USAF с хором Singing Sergeants) | SheetSound, joyful instrumental | 70,8 с | `e23c2c38d770f974c4476d0ce7c9bbd9` |
| `FREE_15_Gesu_Bambino_concert_band_USAF_PD.mp3` | Общий пул / тёплый запасной для сцены 6 | USAF Band of Mid-America, концертный оркестр; Yon — PD, запись — PD-USGov; [страница файла](https://commons.wikimedia.org/wiki/File:Gesu_Bambino_-_Concert_Band_-_United_States_Air_Force_Band_of_Mid-America.mp3) | 265,2 с | `0de2b50f74fa5880256efec2e4e686fb` |
| `FREE_16_In_the_Bleak_Midwinter_HymnCommons_PD.mp3` | Общий пул: тихая зимняя (сумерки/финал) | HymnCommons | 207,7 с | `f3c7d6be293b524877cdbf60e03c5ccf` |
| `FREE_17_Hallelujah_Chorus_piano_HymnCommons_PD.mp3` | Общий пул: эпичный новогодний финал | HymnCommons, piano | 210,9 с | `43db6214eff918b6505e303f93ae326f` |

Не взято: Mixkit-треки по тегам new-year/winter (927 «This Our Year!», 207 «Winter Breeze», 896 «A Christmas Carol») — скачать можно, но инструментальность/вокал по доступным страницам не подтвердить; USAF-версия Deck the Halls — в метаданных указан хор Singing Sergeants (риск вокала), вместо неё взят инструментал SheetSound. Остальные новогодние треки Mixkit по тегам Christmas/New Year/Winter/Holidays уже лежат в библиотеке (`music/01…07`, см. `manifest.json`).

## 9. Статус после переделки звука 2026-12-20

Четыре файла без лицензии из `sounds/songs/` **убраны из микса**. Сейчас в `core/cue_sheet.py` звучат: `FREE_04` (сцена 5, подъём), `FREE_05` (сцена 5, спуск), `FREE_02` (сцена 5, закат), `FREE_10` (сцена 6, финал) + 9 треков Mixkit. Ссылок вида `songs/…` вне `songs/Free/` в `cue_sheet.py` нет. Подробности: `AUDIO_REWORK_2026-12-20.md`.
