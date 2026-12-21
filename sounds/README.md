# Звуковая библиотека зимнего фильма

Подборка из **628** звуков для шести сцен фильма (в самом фильме титров нет; папка `music/07_credits` — просто запас спокойных финальных треков). Общий объём — около **1697.6 MB**. Музыка, эмбиент и эффекты разложены по отдельным папкам, чтобы каждый звук можно было быстро найти и поставить в нужную сцену.

## Структура

```
sounds/
  music/                 музыка по сценам
    01_china_street/ 02_onsen/ 03_cablecar/ 04_sledding/
    05_ski_descent/ 06_market_cafe/ 07_credits/
  ambience/              длинные фоновые слои
    01_city_night/ 02_onsen_water/ 03_mountain_forest/
    04_market_cafe/ 05_fireplace/
  sfx/                   одноразовые эффекты и короткие лупы
    01_snow_wind/ 02_footsteps/ 03_city_transport/ 04_vehicles/
    05_doors/ 06_water_onsen/ 07_camera/ 08_lift_gondola/
    09_sled_ski/ 10_cafe_kitchen/ 11_crowd_people/ 12_fireworks/
    13_bells_chimes/ 14_transitions/ 15_impacts_foley/
    16_birds_animals/ 17_asia_percussion/ 18_missing_for_film/ 19_audit_missing/ 20_rework_2026/
  songs/                 отдельные песни (вне каталога и вне git); Free/ — свободные замены
  custom/                ваши файлы-оверрайды (см. custom/README.txt)
  generated/             кэш синтезированного микса
  manifest.json          полный каталог: файл, источник, лицензия, длина
  index.csv              тот же каталог таблицей для Excel
  README.md              этот файл
  GUIDE.md               что куда ставить по сценам
  MISSING.md             чего не хватает и чем закрыто
  MUSIC_LICENSES.md      проверка прав на музыку, план замены для публикации
  VERIFY.md              автоотчёт целостности (tools/verify_sound_library.py)
  AUDIO_AUDIT_2026-12-19.md  полный список звуков фильма, пропуски и рекомендации
  AUDIO_REVIEW_2026-12-20.md покадровый разбор звука (тайминг, соответствие картинке, музыка), что исправлено
  AGENT_SOUND_SEARCH.md      инструкция для ИИ-агента: как искать/скачивать/подключать звуки и музыку
  wanted_sounds.json         открытые задачи по звукам и музыке (машиночитаемо)
```

В корне `sounds/` также лежат старые синтезированные файлы (`music_winter_theme.wav`, `sfx_*.wav`) и готовая сборка `generated/winter_film_mix.wav` — они не входят в новый каталог и относятся к первоначальному саундтреку фильма.

## Что где лежит

| Папка | Содержимое | Файлов |
|---|---|---:|
| `music/01_china_street` | Сцена 01 — зимняя китайская улица | 8 |
| `music/02_onsen` | Сцена 02 — японский онсэн | 8 |
| `music/03_cablecar` | Сцена 03 — канатная дорога / кресельный подъёмник | 11 |
| `music/04_sledding` | Сцена 04 — катание на санях | 8 |
| `music/05_ski_descent` | Сцена 05 — спуск на лыжах / сноуборде | 12 |
| `music/06_market_cafe` | Сцена 06 — рождественский рынок и кафе | 9 |
| `music/07_credits` | Титры | 8 |
| `ambience/01_city_night` | Ночной город, улица, прохожие | 9 |
| `ambience/02_onsen_water` | Онсэн: вода, пузыри, пар, лес | 8 |
| `ambience/03_mountain_forest` | Горы, ветер, лес, птицы | 11 |
| `ambience/04_market_cafe` | Рынок, кафе, толпа, посуда | 8 |
| `ambience/05_fireplace` | Камин, огонь, уютный интерьер | 9 |
| `sfx/01_snow_wind` | Снег, ветер, вьюга, сугробы | 16 |
| `sfx/02_footsteps` | Шаги по снегу, дереву, камню, гравию | 21 |
| `sfx/03_city_transport` | Городской транспорт, такси, автобус, трамвай | 25 |
| `sfx/04_vehicles` | Машины, сигналы, двигатели, поезд | 18 |
| `sfx/05_doors` | Двери, скрипы, замки, колокольчик магазина | 26 |
| `sfx/06_water_onsen` | Вода, пузыри, пар, чайник, посуда | 21 |
| `sfx/07_camera` | Фотоаппарат: затвор, клик, автофокус | 12 |
| `sfx/08_lift_gondola` | Подъёмник, гондола, тросы, механика | 15 |
| `sfx/09_sled_ski` | Сани, лыжи, сноуборд, скольжение, снег | 18 |
| `sfx/10_cafe_kitchen` | Кафе и кухня: посуда, напитки, готовка | 37 |
| `sfx/11_crowd_people` | Толпа, смех, дети, аплодисменты | 52 |
| `sfx/12_fireworks` | Фейерверки, петарды, искры, спички | 14 |
| `sfx/13_bells_chimes` | Колокола, бубенцы, гонги, поющие чаши | 32 |
| `sfx/14_transitions` | Переходы, whoosh, свисты, магия | 30 |
| `sfx/15_impacts_foley` | Удары, падения, ткань, молнии, фoley | 30 |
| `sfx/16_birds_animals` | Птицы, голуби, кошки, лес | 39 |
| `sfx/17_asia_percussion` | Тайко, гонги, азиатская перкуссия | 14 |
| `sfx/18_missing_for_film` | Недостающие звуки под конкретные кадры фильма (см. MISSING.md) | 30 |
| `sfx/19_audit_missing` | Записи из аудита 2026-12-19, раздел 4.3: лыжи/сноуборд по снегу, крепления и палки, настоящие сани, капибара и морские свинки, фурин и цукубаи, снегоход и снегоуборочная машина, гондола/кресло и тормоз, «ооо» толпы, снег с веток, ледяная крупа по стеклу, флаги (см. MISSING.md) | 35 |
| `sfx/20_rework_2026` | Записи из реворка 2026-12-20 (раздел 5.1): другие двери (car/train/metal) и шаги (снег/тротуар/грязь/сено), голоса капибары, снежный удар, чистый ход лыж, настоящий шишиодоси (Internet Archive, PD), крылья голубя, мокрый камень, веранда, тормозной визг, ткань, зимние птицы, снегопад, пар кофемашины | 34 |

## Музыка по сценам

**Сцена 01 — зимняя китайская улица**

- `01_a_decade_in_beijing__mixkit-863.mp3` — A Decade in Beijing (116.7 с)
- `02_happy_chinese_new_year__mixkit-1065.mp3` — Happy Chinese New Year! (153.1 с)
- `03_winter_wind__mixkit-502.mp3` — Winter Wind (91.9 с)
- `04_lounging_by_moonlight__mixkit-40.mp3` — Lounging By Moonlight (94.3 с)
- `05_cinematic_jazz__mixkit-653.mp3` — Cinematic Jazz (144.1 с)
- `06_holiday_fun__mixkit-87.mp3` — Holiday Fun (94.9 с)
- `07_wo_ai_ni__mixkit-979.mp3` — Wo Ai Ni (147.0 с)
- `08_christmas_is_for_kids__mixkit-944.mp3` — Christmas Is For Kids! (113.3 с)

**Сцена 02 — японский онсэн**

- `01_kodama_night_town__mixkit-114.mp3` — Kodama Night Town (184.8 с)
- `02_forest_mist_whispers__mixkit-148.mp3` — Forest Mist Whispers (150.9 с)
- `03_spirit_in_the_woods__mixkit-139.mp3` — Spirit in the Woods (113.2 с)
- `04_meditation__mixkit-441.mp3` — Meditation (118.1 с)
- `05_harp_relax__mixkit-669.mp3` — Harp Relax (120.7 с)
- `06_little_bells__mixkit-506.mp3` — Little Bells (102.8 с)
- `07_skyline__mixkit-601.mp3` — Skyline (205.9 с)
- `08_spirit_in_the_woods_2__mixkit-147.mp3` — Spirit in the Woods 2 (104.0 с)

**Сцена 03 — канатная дорога / кресельный подъёмник**

- `01_vastness__mixkit-184.mp3` — Vastness (229.9 с)
- `02_dreaming_big__mixkit-31.mp3` — Dreaming Big (110.4 с)
- `03_a_new_life__mixkit-543.mp3` — A New Life (99.4 с)
- `04_discover__mixkit-587.mp3` — Discover (144.0 с)
- `05_drawing_the_sky__mixkit-606.mp3` — Drawing the Sky (206.6 с)
- `06_holiday_01__mixkit-743.mp3` — Holiday 01 (105.4 с)
- `07_the_journey__mixkit-79.mp3` — The Journey (108.2 с)
- `08_forest_walk__mixkit-607.mp3` — Forest Walk (174.3 с)
- `09_serene_moments__mixkit-27.mp3` — Serene Moments (118.5 с)
- `10_serene_view__mixkit-443.mp3` — Serene View (114.0 с)
- `90_cablecar_pad_loop__generated-pad-loop.wav` — Seamless calm pad loop for the cable car scene (loop) (32.0 с)

**Сцена 04 — катание на санях**

- `01_feeling_happy__mixkit-5.mp3` — Feeling Happy (148.0 с)
- `02_comical__mixkit-2.mp3` — Comical (114.5 с)
- `03_kidding_around__mixkit-9.mp3` — Kidding Around (107.0 с)
- `04_dance_with_me__mixkit-3.mp3` — Dance with Me (142.1 с)
- `05_owies_ukulele__mixkit-1072.mp3` — Owies Ukulele (159.5 с)
- `06_a_very_happy_christmas__mixkit-897.mp3` — A Very Happy Christmas (130.1 с)
- `07_christmas_gifts__mixkit-862.mp3` — Christmas Gifts (132.3 с)
- `08_violin_uplift__mixkit-675.mp3` — Violin Uplift (123.5 с)

**Сцена 05 — спуск на лыжах / сноуборде**

- `01_sports_highlights__mixkit-51.mp3` — Sports Highlights (96.4 с)
- `02_sports_rock__mixkit-78.mp3` — Sports Rock (101.8 с)
- `03_rock_the_game__mixkit-49.mp3` — Rock the Game (102.4 с)
- `04_ride_the_waves__mixkit-48.mp3` — Ride the Waves (114.0 с)
- `05_games_music__mixkit-706.mp3` — Games Music (118.3 с)
- `06_epical_drums_05__mixkit-680.mp3` — Epical Drums 05 (102.4 с)
- `07_epical_drums_01__mixkit-676.mp3` — Epical Drums 01 (106.0 с)
- `08_golden_storm__mixkit-470.mp3` — Golden Storm (95.5 с)
- `09_deep_urban__mixkit-623.mp3` — Deep Urban (288.7 с)
- `10_a_game__mixkit-777.mp3` — A Game (113.0 с)
- `11_carry_on__mixkit-1091.mp3` — Carry On (95.1 с)
- `12_daredevil__mixkit-80.mp3` — Daredevil (103.9 с)

**Сцена 06 — рождественский рынок и кафе**

- `01_holidays_2__mixkit-691.mp3` — Holidays 2 (107.5 с)
- `02_my_christmas_prayer__mixkit-912.mp3` — My Christmas Prayer (233.4 с)
- `03_holiday_seasonal_4__mixkit-511.mp3` — Holiday / Seasonal 4 (129.6 с)
- `04_santa_claus_is_here__mixkit-533.mp3` — Santa Claus is Here! (165.5 с)
- `05_christmas_stars__mixkit-866.mp3` — Christmas Stars (95.1 с)
- `06_see_you_next_christmas__mixkit-916.mp3` — See You Next Christmas (102.5 с)
- `07_tinsel_and_mistletoe__mixkit-93.mp3` — Tinsel and Mistletoe (95.0 с)
- `08_a_rockin_holiday__mixkit-981.mp3` — A Rockin' Holiday! (153.1 с)
- `09_hope_and_kindness__mixkit-534.mp3` — Hope and Kindness (120.0 с)

**Титры**

- `01_tears_of_joy__mixkit-839.mp3` — Tears of Joy (140.2 с)
- `02_possible_dreams__mixkit-599.mp3` — Possible Dreams (159.3 с)
- `03_piano_reflections__mixkit-22.mp3` — Piano Reflections (198.9 с)
- `04_smile__mixkit-1076.mp3` — Smile (96.6 с)
- `05_placeit_world_01__mixkit-724.mp3` — PlaceIt World 01 (96.0 с)
- `06_look_at_the_bright_side__mixkit-964.mp3` — Look At The Bright Side (86.8 с)
- `07_our_journey__mixkit-1073.mp3` — Our Journey (163.5 с)
- `08_the_farewell__mixkit-546.mp3` — The Farewell (104.0 с)

## Источники и лицензии

- **Mixkit** — бесплатные музыка и SFX по [Mixkit Free License](https://mixkit.co/license/). Разрешено использовать в проектах, включая коммерческие; повторная продажа или распространение звуков как отдельной библиотеки запрещены. Атрибуция не требуется.
- **Generated** — короткие лупы и акценты, синтезированные специально для этого фильма скриптом `tools/generate_library_sfx.py`. Лицензия CC0 (public domain); помечены суффиксом `__generated`. Финальный микс (`cue_sheet.py`) их **не использует**.
- **Freesound (папки `sfx/19_audit_missing`, `sfx/20_rework_2026`)** — реальные записи с фильтром **CC0** (public domain, титры не нужны), скачаны как HQ-превью MP3 (~192 кбит/с) со страниц звуков; там же Mixkit WAV. Списки и загрузчики: `AUDIT_MISSING_2026` / `tools/download_audit_missing.py`, `REWORK_2026` / `tools/download_rework_2026.py` в `tools/build_sound_library.py`.
- **Internet Archive (один файл в `sfx/20_rework_2026`)** — полевая запись шишиодоси в саду Shisendo, Киото (2005), лицензия айтема — publicdomain (заявление загрузчика).
- **`songs/` — вне каталога, лицензий в `manifest.json` нет.** Четыре трека оттуда звучат в сценах 5 и 6, и для публикации без титров они **не подходят** (Journey To The Stars — CC BY, остальные без подтверждённых прав). Свободные замены лежат в `songs/Free/`. Подробности и план замены — `MUSIC_LICENSES.md`, раздел 6.
- Для новых звуков годятся только Mixkit и CC0. CC BY нельзя: она требует титров.

Точные ссылки на каждый исходник — в `manifest.json` (поля `page`, `url`, `source`, `license`).

## Как пользоваться

- Для монтажа в Blender: `Add > Sound` и выбрать файл; музыкальные треки можно ставить с кроссфейдом 1–2 с, эмбиент — зацикливать.
- Для быстрой замены синтезированных звуков в сборке: скопируйте нужный файл в `sounds/custom/` под именем `music.*` или `sfx_<event>.*` (список событий — в `sounds/custom/README.txt`).
- Имена файлов: `<номер>_<название>__<источник>-<id>`. Номер задаёт рекомендуемый порядок внутри папки, суффикс — точный исходник.

## Пересборка каталога

```powershell
C:\Users\Owner\AppData\Local\Programs\Python\Python313\python.exe tools\build_sound_library.py
```

Скрипт идемпотентен: уже скачанные файлы проверяются по сигнатуре и не загружаются повторно. `--list` показывает план без загрузки.


## Как собирается звук фильма

Весь звук — только реальные записи из этой библиотеки (music, songs, ambience, sfx), без синтеза и без `*generated*`.
Партитура по кадрам сцен — `core/cue_sheet.py`, движок — `tools/mix_soundtrack.py` (+ `tools/mixlib.py`).

1. `blender -b film.blend --python tools/probe_motion_cues.py` — снимает тайминги (прыжки, повороты, события) в `render/audio/motion_cues.json`. Повторять после каждой перестройки сцен (на 2026-12-19 файл старше сцен 4 и 5, см. `AUDIO_AUDIT_2026-12-19.md`, раздел 3.1).
2. `py -3 tools/mix_soundtrack.py` — микс, WAV по клипам и стемы в `render/audio/final/`, новые MKV в `render/_mkv_new/`.
3. Закрыть FilmCraft и выполнить `py -3 tools/mix_soundtrack.py --swap` — новые MKV встают на место `render/*.mkv` (оригиналы — в `render/_mkv_orig_audio/`).
4. `py -3 tools/review_audio.py` — графики уровней по сценам в `render/audio/final/review/`.
