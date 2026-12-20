# Аудит звука фильма — что звучит, что отсутствует, что можно публиковать

Дата: 2026-12-19. Источник данных: фактический запуск `core/cue_sheet.py` (то, что реально попадает в микс), `sounds/index.csv`, сцены `scenes/*.py`.
Файлы микса и `cue_sheet.py` **не менялись** — это только анализ.

## 0. Коротко

1. **В миксе 386 звуковых позиций из 143 файлов**: 13 кусков музыки, 38 эмбиентов, 335 одиночных SFX. Всё — реальные записи; синтезированные `*generated*` микшер отбрасывает.
2. **Для публикации без титров мешают ровно 4 файла из `sounds/songs/`** (сцены 5 и 6, ~5 мин экранного времени). Остальные 139 файлов — Mixkit Free License: бесплатно, в т. ч. для YouTube и соцсетей, титры не нужны.
3. **Замены уже скачаны** (`sounds/songs/Free/`), но подставить 1:1 можно только 3 из 4. Carol of the Bells: нужен кусок 172 с, а свободная версия — 64 с. Для неё нужен отдельный план (раздел 1).
4. **Данные для микса устарели.** `render/audio/motion_cues.json` снят 17.12, а сцены 4 и 5 перестроены 19.12 (кабина-«фуникулёр», новые шоты). Итоговое аудио тоже собрано 17.12, до правок `cue_sheet.py`. В `towers_cab` сцены 5 все 10 опор стоят на кадре 929: 10 щелчков накладываются в одну точку, а первые ~36 с подъёма в кабине идут без единого щелчка.
5. **Самое слабое место — сцена 5** (250 с, 31 % фильма): 36 с подъёма без SFX и весь спуск на одном «скейтбордном» слое. Дальше идут: пролёт над онсэном (≈42 с без единого SFX, кадры ~1130–2140), у героев нет «голоса», нет аудио-мостов между сценами.
6. Больше половины недостающего **уже лежит в библиотеке неиспользованным** (кошачье мяуканье, сердцебиение, помешивание какао, хлопки, колокола, звуки воды). Дозаписать нужно ~10 вещей (раздел 4.3).

---

## 1. Лицензии: что можно публиковать без титров

### 1.1 Что чисто
- **Mixkit (9 треков музыки + 130 SFX/эмбиентов)**: Mixkit Free License, титры не нужны. Ограничения по прошлой проверке (`sounds/MUSIC_LICENSES.md`): нельзя перепродавать как библиотеку и использовать для ТВ/радио/игр/физических носителей.
- Остаточный риск — ложные заявки Content ID на стоковую музыку. Что сделать до публикации:
  - Сохранить скриншоты/PDF страниц лицензии и треков. URL лежат в `sounds/manifest.json` и `index.csv`.
  - Сначала загрузить видео как «не в списке». Если придёт заявка — оспорить ссылкой на страницу трека.
  - Лицензии актуальны на дату проверки; перед публикацией перечитать https://mixkit.co/license/.

### 1.2 Что мешает (4 файла в `sounds/songs/`, лицензии в проекте нет)

| Где звучит | Файл | Проблема | Свободная замена (уже в `songs/Free/`) | Хватает по длине? |
|---|---|---|---|---|
| S5, кадры 1–1399 (58 с) | Journey To The Stars (Savfk) | CC BY 4.0 **требует титры** — прямо противоречит «без титров» | `FREE_04_Journey_With_No_Name_CC0` (CC0, 128 с) | Да (нужно ~45 с) |
| S5, кадры 1280–5400 (172 с) | Carol of the Bells EPIC (Samuel Kim) | Защищена аранжировка/запись, лицензии нет, высокий риск Content ID | `FREE_01_Carol_of_the_Bells_orchestral_SheetSound` («бесплатно, без указания автора», 64 с) | **Нет**: нужно 172 с и «дроп» на кадре 4646 |
| S5, кадры 5270–5989 (30 с) | Silent Night — Instrumental | Права на запись неизвестны | `FREE_02_Silent_Night_piano_HymnCommons_PD` (общественное достояние по заявлению автора сайта, 106 с) | Да |
| S6, кадры 544–2025 (62 с) | O Holy Night — Instrumental | Права на запись неизвестны | `FREE_03_O_Holy_Night_piano_HymnCommons_PD` (281 с) | Да (нужно 62 с, подбирается `src_in`) |

### 1.3 Предлагаемый план для музыки сцены 5 (всё без титров)
- **Подъём и вершина (кадры 1–1400):** Mixkit «Vastness» (`music/03_cablecar/01`, 230 с — был в первой версии `sound_map.py`) **или** CC0 «Journey With No Name». Оба безопасны.
- **Спуск (1280–5400, 172 с):** две Mixkit-композиции встык с кроссфейдом. Кандидаты из `music/05_ski_descent`: «Ride the Waves» (114 с) → «Golden Storm» (95 с), или «Epical Drums 01/05», «Daredevil». Заранее подогнать кульминацию под арку (подъём к «дропу» на кадрах 4633–4700, слоу-мо 4620–4780) через `src_in`/`at`.
- **Carol SheetSound (64 с)** можно оставить как короткий «рождественский» эпизод (например, воссоединение 5461–5590) вместо основной песни спуска.
- **Закат (5270–5990):** Silent Night (HymnCommons, PD).
- **Сцена 6:** O Holy Night (HymnCommons, PD), `src_in` подобрать так, чтобы кульминация легла на приветствие (кадр 1826).
- Это решение за вами: Carol для сюжета не обязательна, но «ёлочная» тема спуска сейчас на ней держится.

### 1.4 Источники для новых звуков (если докупать нечего)
Подходят только: Mixkit, Freesound с фильтром **CC0** (не CC BY!), OpenGameArt CC0, Pixabay, Sonniss GameAudioGDC. Никаких CC BY, иначе нужны титры. Лицензию каждого файла записывать в `manifest.json`.

---

## 2. Полный список звуков, которые сейчас звучат в фильме

Снято автоматически с `cue_sheet.apply()`. Колонка «Кадры» — кадры сцены (24 fps); «Раз» — сколько раз файл поставлен.
В скобках — номер файла и папка в `sounds/`.

Итого: S1 — 28 SFX, S2 — 50, S3 — 30, S4 — 40, S5 — 98, S6 — 89.
Сцена 6 длится 1990 кадров (82,9 с), а не 90 с, как в README.


### Сцена 1 — Китайская улица (90 с, 2160 кадров)

**Музыка**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| A Decade in Beijing (`01` music/01_china_street) | 0–2255 | 1 | Mixkit Free |

**Эмбиент / фоновые петли**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| Urban city ambience at night (`01` ambience/01_city_night) | 0–2289 | 1 | Mixkit Free |
| City traffic background ambience (`02` ambience/01_city_night) | 0–2159 | 1 | Mixkit Free |
| Street ambience with walking people (`05` ambience/01_city_night) | 0–1249 | 1 | Mixkit Free |
| Breeze through the trees (`07` ambience/03_mountain_forest) | 0–2159 | 1 | Mixkit Free |

**SFX**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| Footsteps on the snow (`01` sfx/02_footsteps) | 11, 351, 901, 1571, 1842 | 5 | Mixkit Free |
| Pigeons flutter ambience (`09` sfx/16_birds_animals) | 35 | 1 | Mixkit Free |
| Fast car drive by (`02` sfx/03_city_transport) | 131 … 2031 | 10 | Mixkit Free |
| Crunchy road fast walking loop (`04` sfx/02_footsteps) | 201, 551, 1401 | 3 | Mixkit Free |
| Car horn (`02` sfx/04_vehicles) | 399 | 1 | Mixkit Free |
| Store door bell ring (`21` sfx/05_doors) | 409 | 1 | Mixkit Free |
| Bus passing by in a city (`11` sfx/03_city_transport) | 480 | 1 | Mixkit Free |
| Car double horn (`01` sfx/04_vehicles) | 984 | 1 | Mixkit Free |
| Wooden store door bell ring (`22` sfx/05_doors) | 1104 | 1 | Mixkit Free |
| Old car arriving (`07` sfx/03_city_transport) | 1589 | 1 | Mixkit Free |
| ATV engine motor hum (`09` sfx/04_vehicles) | 1839 | 1 | Mixkit Free |
| Getting into a car (`05` sfx/04_vehicles) | 1851 | 1 | Mixkit Free |
| Car door slam (`05` sfx/03_city_transport) | 2039 | 1 | Mixkit Free |


### Сцена 2 — Онсэн (150 с, 3600 кадров)

**Музыка**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| Kodama Night Town (`01` music/02_onsen) | 0–1229 | 1 | Mixkit Free |
| Skyline (`07` music/02_onsen) | 1119–2139 | 1 | Mixkit Free |
| Little Bells (`06` music/02_onsen) | 2059–3671 | 1 | Mixkit Free |

**Эмбиент / фоновые петли**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| Water flowing ambience loop (`02` ambience/02_onsen_water) | 0–3671 | 1 | Mixkit Free |
| Birds in forest loop (`21` sfx/16_birds_animals) | 0–3671 | 1 | Mixkit Free |
| Natural ambience with flowing water and birds (`01` ambience/02_onsen_water) | 199–3671 | 1 | Mixkit Free |
| Deep water bubbles (`02` sfx/06_water_onsen) | 560–1099; 2000–3299 | 2 | Mixkit Free |
| Breeze through the trees (`07` ambience/03_mountain_forest) | 1129–2069 | 1 | Mixkit Free |
| Deep cinematic wind hum (`06` ambience/03_mountain_forest) | 3300–3671 | 1 | Mixkit Free |

**SFX**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| Car engine start (`09` sfx/03_city_transport) | 43 | 1 | Mixkit Free |
| Fast car drive by (`02` sfx/03_city_transport) | 124 | 1 | Mixkit Free |
| Wooden sliding door (`07` sfx/05_doors) | 284 | 1 | Mixkit Free |
| Walking on stones loop (`11` sfx/02_footsteps) | 290 | 1 | Mixkit Free |
| Jumping into water (`09` sfx/18_missing_for_film) | 562 | 1 | Mixkit Free |
| Water splash (`09` sfx/06_water_onsen) | 568 | 1 | Mixkit Free |
| Water bubble (`01` sfx/06_water_onsen) | 740, 763, 789, 826 | 4 | Mixkit Free |
| Footsteps on the snow (`01` sfx/02_footsteps) | 880 | 1 | Mixkit Free |
| Big wild cat long purr (`38` sfx/16_birds_animals) | 1029, 2900 | 2 | Mixkit Free |
| Magic sparkle whoosh (`09` sfx/14_transitions) | 1127 | 1 | Mixkit Free |
| Cloth slide out (`11` sfx/15_impacts_foley) | 1133 | 1 | Mixkit Free |
| Footsteps on frozen ground (`03` sfx/02_footsteps) | 2159 | 1 | Mixkit Free |
| Camera auto focus (`10` sfx/07_camera) | 2330 | 1 | Mixkit Free |
| Pigeon coo ambiance sounds (`08` sfx/16_birds_animals) | 2544 | 1 | Mixkit Free |
| Page forward single chime (`30` sfx/13_bells_chimes) | 2680 … 2864 | 22 | Mixkit Free |
| Dish placed in a wood table (`08` sfx/10_cafe_kitchen) | 2699 | 1 | Mixkit Free |
| Camera shutter hard click (`02` sfx/07_camera) | 2870 | 1 | Mixkit Free |
| Hard pop click (`01` sfx/18_missing_for_film) | 2870 | 1 | Mixkit Free |
| Camera long shutter (`08` sfx/07_camera) | 2872 | 1 | Mixkit Free |
| Camera digital shutter (`04` sfx/07_camera) | 2877 | 1 | Mixkit Free |
| Small crowd laugh and applause (`29` sfx/11_crowd_people) | 2996 | 1 | Mixkit Free |
| Kid giggle laugh (`02` sfx/11_crowd_people) | 3005 | 1 | Mixkit Free |
| Relaxing bell chime (`10` sfx/13_bells_chimes) | 3140 | 1 | Mixkit Free |
| Ending wind swoosh (`07` sfx/14_transitions) | 3499 | 1 | Mixkit Free |
| Vacuum swoosh transition (`05` sfx/14_transitions) | 3530 | 1 | Mixkit Free |


### Сцена 3 — Канатная дорога (100 с, 2400 кадров)

**Музыка**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| Serene Moments (`09` music/03_cablecar) | 0–2423 | 1 | Mixkit Free |

**Эмбиент / фоновые петли**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| Wind in the top of the mountain (`01` ambience/03_mountain_forest) | 0–699 | 1 | Mixkit Free |
| Wind blowing ambience (`05` ambience/03_mountain_forest) | 0–2471 | 1 | Mixkit Free |
| European forest ambience (`09` ambience/03_mountain_forest) | 229–2471 | 1 | Mixkit Free |
| Industrial machine hum (`01` sfx/08_lift_gondola) | 399–2199 | 1 | Mixkit Free |
| Busy park playground with kids playing (`32` sfx/11_crowd_people) | 700–2059 | 1 | Mixkit Free |
| Loud children crowd outdoors (`48` sfx/11_crowd_people) | 1099–2099 | 1 | Mixkit Free |

**SFX**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| Creaky wooden scrap (`10` sfx/15_impacts_foley) | 334 | 1 | Mixkit Free |
| Gear lock sound (`20` sfx/05_doors) | 344 | 1 | Mixkit Free |
| Metal tank gear shift (`08` sfx/08_lift_gondola) | 351 … 2159 | 9 | Mixkit Free |
| Vibrating wind passing by (`09` sfx/08_lift_gondola) | 499, 729, 959, 1189, 1419, … | 8 | Mixkit Free |
| Fast air sweep transition (`18` sfx/14_transitions) | 749, 1178, 1928 | 3 | Mixkit Free |
| Speeding swoosh (`03` sfx/09_sled_ski) | 854, 1273, 1760 | 3 | Mixkit Free |
| Sleigh Bells (`01` sfx/13_bells_chimes) | 1100 | 1 | Mixkit Free |
| Flying fast swoosh (`05` sfx/09_sled_ski) | 1543 | 1 | Mixkit Free |
| Metal tank door closing (`11` sfx/08_lift_gondola) | 2000 | 1 | Mixkit Free |
| Transition windy swoosh (`05` sfx/01_snow_wind) | 2291 | 1 | Mixkit Free |
| Woosh wind (`23` sfx/14_transitions) | 2296 | 1 | Mixkit Free |


### Сцена 4 — Санки (120 с, 2880 кадров)

**Музыка**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| Kidding Around (`03` music/04_sledding) | 0–654 | 1 | Mixkit Free |
| Feeling Happy (`01` music/04_sledding) | 599–2232 | 1 | Mixkit Free |
| Owies Ukulele (`05` music/04_sledding) | 2289–2951 | 1 | Mixkit Free |

**Эмбиент / фоновые петли**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| Wind howl exterior (`02` ambience/03_mountain_forest) | 0–759 | 1 | Mixkit Free |
| Sleigh bells suspense (`02` sfx/13_bells_chimes) | 0–619 | 1 | Mixkit Free |
| Playground with kids playing (`33` sfx/11_crowd_people) | 0–599 | 1 | Mixkit Free |
| Wind in the forest (`03` ambience/03_mountain_forest) | 0–2951 | 1 | Mixkit Free |
| Low drone engine hum (`02` sfx/08_lift_gondola) | 2399–2951 | 1 | Mixkit Free |

**SFX**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| Footsteps on the snow (`01` sfx/02_footsteps) | 150, 2334 | 2 | Mixkit Free |
| Creaky wooden scrap (`10` sfx/15_impacts_foley) | 335 | 1 | Mixkit Free |
| Body impact falling into the sand (`06` sfx/09_sled_ski) | 399, 1100, 1426, 1700 | 4 | Mixkit Free |
| Skateboard sliding in the park (`01` sfx/09_sled_ski) | 404, 689, 2329 | 3 | Mixkit Free |
| Crunchy footsteps loop (`02` sfx/02_footsteps) | 599 | 1 | Mixkit Free |
| Skateboard indoors (`02` sfx/09_sled_ski) | 689 | 1 | Mixkit Free |
| Winter wind loop (`01` sfx/01_snow_wind) | 699 | 1 | Mixkit Free |
| Fast small sweep transition (`01` sfx/14_transitions) | 874, 1736 | 2 | Mixkit Free |
| Flying fast swoosh (`05` sfx/09_sled_ski) | 1077 | 1 | Mixkit Free |
| Fall on foam splash (`07` sfx/09_sled_ski) | 1099, 1425, 1699, 2230 | 4 | Mixkit Free |
| Fast air sweep transition (`18` sfx/14_transitions) | 1166, 1891 | 2 | Mixkit Free |
| Fast sweep transition (`02` sfx/14_transitions) | 1238 | 1 | Mixkit Free |
| Short transition sweep (`22` sfx/14_transitions) | 1335 | 1 | Mixkit Free |
| Swirling whoosh (`13` sfx/14_transitions) | 1397 | 1 | Mixkit Free |
| Fast sweeping transition (`03` sfx/14_transitions) | 1495 | 1 | Mixkit Free |
| Movie trailer whoosh hit (`25` sfx/14_transitions) | 1590 | 1 | Mixkit Free |
| Epic movie impact (`03` sfx/15_impacts_foley) | 1699 | 1 | Mixkit Free |
| Heavy fall into mud (`06` sfx/15_impacts_foley) | 2228 | 1 | Mixkit Free |
| Gravel stones small avalanche (`08` sfx/09_sled_ski) | 2235 | 1 | Mixkit Free |
| Cartoon giggle (`12` sfx/18_missing_for_film) | 2299 | 1 | Mixkit Free |
| Funny Giggling (`34` sfx/11_crowd_people) | 2305 | 1 | Mixkit Free |
| Human male casual laugh (`35` sfx/11_crowd_people) | 2315 | 1 | Mixkit Free |
| Wood hard hit (`01` sfx/15_impacts_foley) | 2474 | 1 | Mixkit Free |
| Metallic door sliding (`06` sfx/08_lift_gondola) | 2491 | 1 | Mixkit Free |
| Metal tank door closing (`11` sfx/08_lift_gondola) | 2601 | 1 | Mixkit Free |
| Hydraulic bus door (`05` sfx/08_lift_gondola) | 2602 | 1 | Mixkit Free |
| Engine slow spinning whoosh (`03` sfx/08_lift_gondola) | 2639 | 1 | Mixkit Free |
| Vibrating wind passing by (`09` sfx/08_lift_gondola) | 2664 | 1 | Mixkit Free |
| Metal tank gear shift (`08` sfx/08_lift_gondola) | 2699 | 1 | Mixkit Free |


### Сцена 5 — Лыжи/сноуборд (250 с, 6000 кадров)

**Музыка**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| ⭐ Journey To The Stars (Savfk) — `songs/⭐…mp3` | 0–1399 | 1 | ⚠ **нет записи о лицензии** |
| Carol of the Bells EPIC (Samuel Kim) — `songs/Carol…mp3` | 1279–5399 | 1 | ⚠ **нет записи о лицензии** |
| Silent Night — Instrumental — `songs/Silent…mp3` | 5269–5989 | 1 | ⚠ **нет записи о лицензии** |

**Эмбиент / фоновые петли**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| Low drone engine hum (`02` sfx/08_lift_gondola) | 0–344; 344–939 | 2 | Mixkit Free |
| Wind cold interior (`11` sfx/01_snow_wind) | 0–344 | 1 | Mixkit Free |
| Blizzard cold winds (`04` ambience/03_mountain_forest) | 289–1009 | 1 | Mixkit Free |
| Wind howl exterior (`02` ambience/03_mountain_forest) | 939–1379 | 1 | Mixkit Free |
| Strong wild wind in a storm (`12` sfx/01_snow_wind) | 959–1299 | 1 | Mixkit Free |
| Winter wind loop (`01` sfx/01_snow_wind) | 1299–5409 | 1 | Mixkit Free |
| Wind blowing ambience (`05` ambience/03_mountain_forest) | 1299–4749 | 1 | Mixkit Free |
| Windy humming forest with birds (`08` ambience/03_mountain_forest) | 4599–5999 | 1 | Mixkit Free |
| Park playground with kids (`50` sfx/11_crowd_people) | 5549–5999 | 1 | Mixkit Free |

**SFX**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| Vibrating wind passing by (`09` sfx/08_lift_gondola) | 868 | 10 | Mixkit Free |
| Metal tank gear shift (`08` sfx/08_lift_gondola) | 928 | 10 | Mixkit Free |
| Metal tank door closing (`11` sfx/08_lift_gondola) | 929 | 1 | Mixkit Free |
| Footsteps on frozen ground (`03` sfx/02_footsteps) | 949, 1099 | 2 | Mixkit Free |
| Metallic door sliding (`06` sfx/08_lift_gondola) | 959 | 1 | Mixkit Free |
| Body impact falling into the sand (`06` sfx/09_sled_ski) | 1090 … 5532 | 10 | Mixkit Free |
| Metal tool drop (`18` sfx/15_impacts_foley) | 1090, 1208, 5499 | 3 | Mixkit Free |
| Gear lock sound (`20` sfx/05_doors) | 1274, 1288 | 2 | Mixkit Free |
| Hard pop click (`01` sfx/18_missing_for_film) | 1277 | 1 | Mixkit Free |
| Speeding swoosh (`03` sfx/09_sled_ski) | 1295 | 1 | Mixkit Free |
| Skateboard sliding in the park (`01` sfx/09_sled_ski) | 1329 | 1 | Mixkit Free |
| Skateboard indoors (`02` sfx/09_sled_ski) | 1329 | 1 | Mixkit Free |
| Fast transitions swoosh (`06` sfx/14_transitions) | 1427, 2625, 3603, 4518, 4534 | 5 | Mixkit Free |
| Fast small sweep transition (`01` sfx/14_transitions) | 1435, 1910, 2607, 3986, 4321 | 5 | Mixkit Free |
| Fast sweep transition (`02` sfx/14_transitions) | 1717, 1726, 3716, 4272, 4920 | 5 | Mixkit Free |
| Fast sweeping transition (`03` sfx/14_transitions) | 1893, 2195, 2913, 3109, 3547, … | 8 | Mixkit Free |
| Short transition sweep (`22` sfx/14_transitions) | 2336, 3304, 3646, 4821, 5058 | 5 | Mixkit Free |
| Fast air sweep transition (`18` sfx/14_transitions) | 2341, 2758, 4377, 4408 | 4 | Mixkit Free |
| Air woosh (`17` sfx/14_transitions) | 2544, 2584, 2930, 4536, 4628 | 5 | Mixkit Free |
| Fall on foam splash (`07` sfx/09_sled_ski) | 2587, 2643, 3011, 4767, 4849, … | 7 | Mixkit Free |
| Cinematic tunnel reverb woosh (`04` sfx/14_transitions) | 4470 | 1 | Mixkit Free |
| Movie trailer whoosh hit (`25` sfx/14_transitions) | 4527 | 1 | Mixkit Free |
| Meteor whoosh (`14` sfx/14_transitions) | 4638 | 1 | Mixkit Free |
| Swirling whoosh (`13` sfx/14_transitions) | 4648, 4693 | 2 | Mixkit Free |
| Epic movie impact (`03` sfx/15_impacts_foley) | 4766 | 1 | Mixkit Free |
| Gravel stones small avalanche (`08` sfx/09_sled_ski) | 5405 | 1 | Mixkit Free |
| Footsteps on the snow (`01` sfx/02_footsteps) | 5457 | 1 | Mixkit Free |
| Metal tool falling (`19` sfx/15_impacts_foley) | 5531 | 1 | Mixkit Free |
| Suburb church bell (`28` sfx/13_bells_chimes) | 5590 | 1 | Mixkit Free |
| Ending wind swoosh (`07` sfx/14_transitions) | 5814 | 1 | Mixkit Free |


### Сцена 6 — Ярмарка и кафе (83 с, 1990 кадров)

**Музыка**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| Tinsel and Mistletoe (`07` music/06_market_cafe) | 0–639 | 1 | Mixkit Free |
| O Holy Night — Instrumental — `songs/O Holy…mp3` | 544–2025 | 1 | ⚠ **нет записи о лицензии** |

**Эмбиент / фоновые петли**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| People in fair ambience and laughter (`08` ambience/04_market_cafe) | 0–1099 | 1 | Mixkit Free |
| Big crowd talking loop (`05` ambience/04_market_cafe) | 0–699; 999–1899 | 2 | Mixkit Free |
| Campfire crackles (`01` ambience/05_fireplace) | 480–2059 | 1 | Mixkit Free |
| People indoors ambience (`07` ambience/04_market_cafe) | 480–1649 | 1 | Mixkit Free |
| Breeze through the trees (`07` ambience/03_mountain_forest) | 599–2059 | 1 | Mixkit Free |

**SFX**

| Файл | Кадры сцены | Раз | Источник / лицензия |
|---|---|---|---|
| Footsteps on the snow (`01` sfx/02_footsteps) | 90 | 1 | Mixkit Free |
| Melodic church bell (`22` sfx/13_bells_chimes) | 199, 1019 | 2 | Mixkit Free |
| Frying eggs on hot pan (`12` sfx/10_cafe_kitchen) | 330 | 1 | Mixkit Free |
| Glasses clinking (`02` sfx/10_cafe_kitchen) | 344 | 1 | Mixkit Free |
| Sleigh Bells (`01` sfx/13_bells_chimes) | 364, 1844 | 2 | Mixkit Free |
| Kids playing and laughing (`05` sfx/11_crowd_people) | 379 | 1 | Mixkit Free |
| Footsteps on heels on the pavement (`05` sfx/02_footsteps) | 480 | 1 | Mixkit Free |
| Short creaking floorboard (`05` sfx/18_missing_for_film) | 487, 549 | 2 | Mixkit Free |
| Slow creaking floorboard (`06` sfx/18_missing_for_film) | 508 | 1 | Mixkit Free |
| Slow creaky wooden floorboard (`07` sfx/18_missing_for_film) | 530 | 1 | Mixkit Free |
| Dish placed in a wood table (`08` sfx/10_cafe_kitchen) | 604 | 1 | Mixkit Free |
| Bowl put in table (`09` sfx/10_cafe_kitchen) | 627 | 1 | Mixkit Free |
| Liquid bubble (`03` sfx/06_water_onsen) | 711, 789 | 2 | Mixkit Free |
| Fast whistle firework (`02` sfx/12_fireworks) | 980 … 1913 | 21 | Mixkit Free |
| Clear firework explosions (`04` sfx/12_fireworks) | 1020, 1366, 1532, 1754, 1789, … | 8 | Mixkit Free |
| Firework whoosh bangs (`09` sfx/12_fireworks) | 1046, 1504, 1674, 1906, 1964 | 5 | Mixkit Free |
| Firework rockets exploding in the sky (`03` sfx/12_fireworks) | 1092, 1228, 1270, 1560, 1655, … | 6 | Mixkit Free |
| Fireworks bang in sky (`05` sfx/12_fireworks) | 1131, 1186, 1304, 1478, 1710, … | 7 | Mixkit Free |
| Small firework explosion (`11` sfx/12_fireworks) | 1151, 1344, 1415, 1591, 1783, … | 7 | Mixkit Free |
| Firework whoosh explosion (`07` sfx/12_fireworks) | 1244 … 1915 | 9 | Mixkit Free |
| Light applause with laughter audience (`38` sfx/11_crowd_people) | 1289 | 1 | Mixkit Free |
| Several whistle fireworks pop (`10` sfx/12_fireworks) | 1757 | 1 | Mixkit Free |
| Hard pop click (`01` sfx/18_missing_for_film) | 1761 | 1 | Mixkit Free |
| Multiple fireworks explosions (`01` sfx/12_fireworks) | 1789 | 1 | Mixkit Free |
| Christmas reveal tones (`13` sfx/13_bells_chimes) | 1825 | 1 | Mixkit Free |
| Christmas magic bell hit (`12` sfx/13_bells_chimes) | 1829 | 1 | Mixkit Free |
| Small crowd ovation (`22` sfx/11_crowd_people) | 1831 | 1 | Mixkit Free |
| Magic glitter or particles (`32` sfx/13_bells_chimes) | 1832 | 1 | Mixkit Free |
| Crystal chime (`11` sfx/13_bells_chimes) | 1883 | 1 | Mixkit Free |

---

## 3. Что сейчас слабо или противоречит картинке

### 3.1 Ошибки и устаревшие данные (исправить в первую очередь)
| # | Проблема | Что делать |
|---|---|---|
| 1 | `motion_cues.json` старше сцен 4 и 5 (17.12 против 19.12). Прыжки, виражи и опоры в нём — по старой версии. | Снять заново: `blender -b film.blend --python tools/probe_motion_cues.py` (на копии `film.blend`, см. заметку про параллельные сессии), затем `py -3 tools/mix_soundtrack.py`. |
| 2 | S5 `towers_cab`: все 10 опор на кадре 929. В результате 10 лязгов и 10 «пролётов ветра» стоят в одной точке, а на подъёме (кадры 1–870) щелчков нет. Причину не разбирал. | После пересъёма cues проверить список; если снова кучно — исправить `tower_passes` для кабины сцены 5 (порог 6.0) или временно прописать кадры вручную, как в сцене 3. |
| 3 | Итоговое аудио в `render/audio/final/` собрано 17.12, `cue_sheet.py` менялся 19.12. | Пересобрать микс и перемуксить MKV после п. 1–2. |
| 4 | Заменители звучат не как в кадре: **лыжи/сноуборд/санки идут на «скейтборде в парке»** (`09_sled_ski/01, 02`), приземление — «падение в песок» и «падение на поролон» (`06, 07`), «гравий» вместо снежного сугроба (`08`). Скольжение по снегу должно «шипеть», а не греметь. | Нужны настоящие записи лыж/сноуборда по снегу (раздел 4.3). |
| 5 | Капибара «говорит» голосом большой кошки (`16_birds_animals/38`, замедленной до 0,8). Своих записей капибары в библиотеке нет. | См. раздел 4.1. |
| 6 | **Два параллельных плана звука.** Финальные MKV получают звук из `core/cue_sheet.py`. Но `core/sound_map.py` (им пользуются `core/audio.py` и `export_audio.py`, т. е. звук внутри `film.blend`) описывает старый план: другие треки (Vastness, Ride the Waves, Golden Storm…), `Silent Night` в сцене 6 и синтезированные `*generated*`-файлы. | Если когда-нибудь экспортировать звук из .blend, получится другой микс. Либо выровнять `sound_map.py` по `cue_sheet.py`, либо считать его устаревшим. Заметка: `generated` — CC0, юридически чисто; `cue_sheet.py` отбрасывает их по вашему правилу «только реальные записи». |

### 3.2 Что в ленте тихо, а на экране что-то происходит
| Сцена и кадры | Что на экране | Чем озвучено сейчас |
|---|---|---|
| S1, ~550–900 | идут прохожие, пары болтают у витрин | только эмбиент и шаги |
| S2, ~1130–2140 (≈42 с, **ни одного SFX**) | облёт всего онсэна: купающиеся капибары, пар, кошка на крыше, фонари, птицы | только музыка, ручей и ветер |
| S3, 1–335 | снегоходы, ратрак, спуск из облаков, база | ветер и лес, ни одной точки |
| S4, ~1890–2230 | трасса к сугробу, деревня внизу, флаги, ёлки | только ветер и лыжи |
| S4, 2360–2480 | кабина тормозит у станции, остальные кабины ползут | гул станции |
| S4, 2700–2880 | кабина уходит вверх (6 с) | один щелчок и музыка |
| S5, 1–870 (≈36 с) | подъём в закрытой кабине над ёлками, 10 опор | ветер, гул, музыка |
| S5, ~1400–5300 | 170 с спуска, десятки виражей, прыжки, могулы | один слой шипения + «вжух» на виражах |
| S5, 5461–5590 | воссоединение героев | ничего, кроме шагов |
| S6, 700–1000 | крупные планы какао, пар, зефир | только эмбиент кафе |

---

## 4. Что не хватает, чтобы фильм был живым, динамичным и увлекательным

Приоритет: **P1** — заметно сразу, **P2** — делает фильм «дороже», **P3** — детали.

### 4.1 Сквозное (весь фильм)

| П | Что | Зачем | Из чего |
|---|---|---|---|
| P1 | **Голос героев.** Постоянный «язык» звуков: воркование и хлопок крыльев голубя; писк/фырканье капибары. Расставить на эмоциональных точках: посадка в такси, фото, посадка на кресло, прыжки, финиш, воссоединение, приветствие. | Сейчас герои безмолвны: 3 звука за 13 минут. Зритель привязывается к персонажам через звуки. | Голубь: `16_birds_animals/03, 08, 10` (воркование/хлопки). Капибара: **нужна запись** (Freesound CC0 «capybara», «guinea pig»/«cavy» как запасной вариант). |
| P1 | **Аудио-мосты между сценами.** Сейчас стыки 3→4, 4→5, 5→6 держатся на музыке. | Стыки — главная точка «рывка» для зрителя. | 3→4: подъём шума метели в белое. 4→5: красный крупный план кабины — приглушённый внешний мир, нарастание гула. 5→6: провал в чёрный (20 кадров) — вдох/звон колокольчика, затем эмбиент ярмарки. |
| P2 | **Рисунок громкости (динамика).** Сцены 1–3 (≈5,5 мин) в одном спокойном регистре; дальше сразу экшн. Нужны «подъём → тишина → удар»: на большом прыжке (S4 1761), арке (S5 4633), финише (S5 ~4990–5400), приветствии (S6 1826). | Контраст — самое дешёвое средство «увлекательности». Арка уже сделана хорошо (слоу-мо + падение музыки); остальные точки такого подъёма пока не имеют. | `15_impacts_foley/02 Deep heartbeat impact` (сердцебиение, не использовано), `14_transitions/10, 20, 27, 30` (нарастания/хиты), `15_impacts_foley/04, 16` (удары). |
| P2 | **Пространство.** Микшер знает только фильтры, панораму и задержку. Нет разницы между кабиной (замкнуто, близко), открытым двором, верандой под крышей, долиной (эхо). | Звук «в одной комнате» для всех сцен. | Добавить короткую реверберацию по сценам или подмешать готовый «room tone». Для фейерверков и далёких колоколов — длинное эхо. |
| P2 | **Единство музыки.** 13 кусков музыки, стили: китайский → японский эмбиент → кино → укулеле → эпик → фортепиано → ёлочная поп. В S2 и S4 по 3 трека за 2 минуты. | «Лоскутное» ощущение. | 1–2 трека на сцену. Лейтмотив: мелодия «Little Bells» (S2) может вернуться в финале S6 вместо «подвешенного» конца. |
| P3 | **Финал.** Фильм обрывается на кадре 1990, музыка срезана на 2026. | Приятнее закончить мягким «послезвучием» колокольчика и 1 с комнатной тишины. | `13_bells_chimes/11 Crystal chime`, `32 Magic glitter` (уже стоят на приветствии) — дать им дозвучать. |

### 4.2 По сценам

**Сцена 1 — улица (90 с)**
- **P2** Голоса прохожих: тихий гул толпы и смех у пар, стоящих у витрин. Нет в библиотеке отдельного «murmur»; взять `ambience/01_city_night/04 City downtown crowd`, `07 Shopping mall crowd` (не использованы), сильно приглушив и срезав верха.
- **P2** Пара пролётов голубей с хлопками крыльев по ходу двух `fly_bird` (сейчас один хлопок на кадре 36).
- **P3** Мелочи улицы: скрип качающихся фонарей/гирлянд (`15_impacts_foley/10 Creaky wooden scrap`), шипение пара от продавцов/вытяжек (три паровых объёма в сцене), порыв ветра с падением снега.
- **P3** Зачин: фильм начинается с затемнённого вдоха музыки; короткий «колокольчик/хруст снега» на первом кадре создаст «картинку-звук» уже с первой секунды.

**Сцена 2 — онсэн (150 с)**
- **P1** Облёт 1130–2140: 42 секунды без SFX. Добавить:
  - купающиеся капибары: плески и ряби (`06_water_onsen/10 Jump into the water`, `11 Water drop splashes`, `13 Flowing waterfall`; эмбиент `02_onsen_water/04 Forest waterfall loop` не использован);
  - кошка на крыше: `16_birds_animals/11, 36, 37` (мяуканье, не использованы);
  - огоньки фонарей: тихое потрескивание `05_fireplace/02`;
  - взмахи птиц при пролёте (`16_birds_animals/03`).
- **P2** Звук бамбукового «шишиодоси» (щелчок наливающейся трубки) и ветряных колокольчиков фурин — атмосфера Японии. В библиотеке нет; взять реальную запись (CC0). Подходящих файлов в библиотеке нет.
- **P2** Живая капибара-массовка: тихие «свистки» и возня купающихся (сейчас у них нет голоса). Запись нужна.
- **P3** Пар из бассейна — тихое шипение (`01_snow_wind/04` с фильтром).

**Сцена 3 — канатная дорога (100 с)**
- **P2** Начало 1–335: снегоходы (две стоянки и один едет), ратрак ползёт по склону. В библиотеке нет снегохода; ближайшее — `04_vehicles/09 ATV engine` (сейчас используется как холостой ход такси в S1) — подойдёт, если сильно фильтровать и ставить издали. Ратрак — низкий дизель: `08_lift_gondola/01` + фильтр.
- **P2** Каждое кресло на опоре даёт «тук-тук» (ролики по тросу). Сейчас ставятся лишь 8 лязгов по опорам; добавить мягкий ритм ходовых роликов и скрип кресла (`15_impacts_foley/10`, `05_doors/09`).
- **P3** Мимо едут кресла встречного потока — тихие «вжух» и поскрипывание.
- **P3** Радостные «ууу!» малышей и лыжников внизу (слой детей уже есть; добавить выкрики).

**Сцена 4 — санки (120 с)**
- **P1** Настоящее скольжение полозьев/снега вместо скейтборда; приземления — «сырой снег», а не песок/поролон.
- **P2** Тормоз и остановка кабины (2360–2480): визг/шипение тормоза, глухой «кланг» зацепа, ленивый ход соседних кабин. Есть неиспользованное: `03_city_transport/23 Bus departure zone`, `24 Bus station ambience`, `08_lift_gondola/04 Elevator announcement bells` (станционный сигнал — подмешивать тихо).
- **P2** Долина внизу: далёкий звон колокола и собачий лай (`13_bells_chimes/23 Suburb nightfall church bell and dog barking`, 108 с, не использован; `24, 25` — лай).
- **P3** Флажки и гирлянды хлопают на ветру, снег сыплется с веток при пролёте (`01_snow_wind/04 Swoosh wind passing`).
- **P3** 2700–2880: кабина уходит вверх. Здесь должен нарастать внутрикабинный эмбиент сцены 5 (мост 4→5).

**Сцена 5 — спуск (250 с, главная сцена по длительности)**
- **P1** Подъём в кабине (1–870): после пересъёма cues — лязг на каждой из 10 опор (кабина раскачивается), порывы ветра в стёкла, скрипы кабины, тихие «тики» ледяной крупы по стеклу. Из имеющегося: `08_lift_gondola/08, 09`, `15_impacts_foley/10`, `05_doors/09`, `01_snow_wind/08 Abstract wind howl interior`.
- **P1** Спуск (170 с): ввести реальные звуки лыж/сноуборда:
  - боковое скольжение/торможение (кант) — для виражей;
  - палки (тихие «тик» при толчках), хлопки лыж по неровностям на могулах (2350–3300), «трясущийся» гул досок;
  - приземление — глухой мягкий удар в снег и россыпь снега;
  - пока нет записей — разнообразить слои (3–4 разных петли вместо одной), менять громкость по скорости.
- **P1** Финиш (кадры ~4990–5400): ворота и толпа. Сейчас пролёт через финишные ворота никак не отмечен; нужен выкрик/аплодисменты болельщиков (`11_crowd_people/16 Cheering crowd loud whistle`, `08 Crowd clapping`, `09 Medium size crowd applause`) и звон колокольчика.
- **P2** Арка (слоу-мо): сейчас хорошо сделан рисунок, но нет «вдоха» перед ней: сердцебиение (`15/02`), нарастание (`14_transitions/10, 20`), лёгкий фильтр на эмбиент и возврат на скорости — «пружина».
- **P2** Воссоединение (5461–5590): смех/писк героев, шуршание ткани при объятии (`15_impacts_foley/12`), взмах крыльев голубя.
- **P3** Сумерки: далёкие голоса из деревни и колокол уже есть; добавить тихий дальний лай (`16_birds_animals/24`) и сову (`18 Owl in a forest`), гул ламп на деревне.

**Сцена 6 — ярмарка и кафе (83 с)**
- **P1** Какао-крупные планы (700–1000): налив, помешивание ложкой, плюх зефира, шипение пара. Не использованы: `06_water_onsen/17 Pouring water to mug`, `10_cafe_kitchen/05 Stirring cutlery in ceramic plate`, `37 Mouth sipping a hot small drink`, `34 Soft slurp` (герои «не пьют», поэтому только налив и ложка).
- **P2** Реакция публики на салют (1000–1800, 33 с): тихие «оооо!», «ааах» и аплодисменты вдали при самых больших залпах (`11_crowd_people/09, 24, 07, 11`). Сейчас публика молчит до приветствия.
- **P2** Обратный отсчёт «с Новым годом» перед приветствием: `11_crowd_people/47 Children happy countdown` (10 с) — файл **сначала прослушать**: язык и темп должны подойти. Встраивать на кадры ~1580–1820.
- **P2** Кот у стола (мур/мяуканье `16_birds_animals/11, 36, 37`), небесные фонарики — тихое «ффух» (`05_fireplace/07 Short fire whoosh`), звон барной стойки (`10_cafe_kitchen/14 Cooking bell ding`).
- **P3** Голоса продавцов на рынке (кадры 91–481): сейчас только дети и «яичница». Нужны отдельные реплики или «торговый» эмбиент (`04_market_cafe/01, 04, 06` не использованы).

### 4.3 Что придётся искать за пределами библиотеки (CC0 / Mixkit / без титров)
1. Снег: лыжи/сноуборд — боковое скольжение, кант, посадка в снег, палки.
2. Капибара: тихие «свисты»/писк; групповой плеск и возня.
3. Бамбуковый шишиодоси и ветряные колокольчики фурин.
4. Снегоход/ратрак вдалеке (звук дизеля с гусеницами).
5. Тормоз и зацеп кабины гондолы; ролики кресла на тросе.
6. Хор/«оооо» зрителей на салют (в библиотеке только аплодисменты и крики).
7. Снег, падающий с веток; флажки, хлопающие на ветру; ледяная крупа по стеклу.
8. Сова/дальний лай вечером (в библиотеке есть сова и лай — можно сразу проверить).

---

## 5. Рекомендуемый порядок работ

1. **Юридически чисто (обязательно для публикации).** Заменить 4 файла (раздел 1.3), каждому новому записать источник и лицензию в `manifest.json`.
2. **Починить данные.** Пересъём `motion_cues.json` на копии `film.blend`, проверка `towers_cab`, пересборка микса.
3. **Быстрые победы из библиотеки (без новых скачиваний):** облёт онсэна, какао, реакция публики на салют, финишные ворота, кошки, сердцебиение арки, станционные мелочи S4 — около 40–60 новых позиций в `cue_sheet.py`.
4. **Голос героев и мосты между сценами** (раздел 4.1) — после добавления нескольких записей капибары и голубя.
5. **Новые записи (раздел 4.3)** и замена «скейтбордных» слоёв спуска.
6. **Прослушать финальный микс** по стемам (`render/audio/final/stems/`), проверить громкость и перемуксить MKV; перед публикацией — непубличная загрузка для проверки Content ID.

Нужно ли оформить пункты 1–3 кодом (замена музыки в `cue_sheet.py`, новые вставки по сценам, пересъём cues и пересборка микса) — скажите, и я начну с них.
