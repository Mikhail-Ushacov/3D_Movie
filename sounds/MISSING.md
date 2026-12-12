# Статус недостающих звуков (бывший MISSING)

Все позиции ниже найдены или синтезированы и лежат в `sounds/sfx/18_missing_for_film/`
(записи Mixkit — префиксы 01–12, синтезированные — 41–58, суффикс `__generated`, CC0).
Подключение — в `core/sound_map.py` (новые виды событий) и событиями в сценах.
Каталог пересобран: `tools/build_sound_library.py`, проверка `sounds/VERIFY.md` — 0 проблем.

| Что | Файл(ы) | Подключено |
|---|---|---|
| Крепления лыж/сноуборда, застёжки | `41_..._generated-ski-bindings-fasten`, `42_...-release` (release — запасной вариант) | событие `bindings` в сцене 5 на `GEAR_ON` (1260) |
| Доска/лыжи на снег, стук палок | `43_..._generated-gear-toss-snow`; запись `02_pots_clank_hard__mixkit-1815` | событие `gear_toss` в сцене 5 на `F_G`/`F_Gp` (вместо `land`) |
| Сани в сугроб | `44_..._generated-sled-snowbank-stop` | событие `sled_stop` в сцене 4 на `E0`/`F_RUN_END` (2230) |
| Двери кабинки гондолы | `45_...-door-open`, `46_...-door-close` (generated); записи `03_...mixkit-182`, `04_...mixkit-200` | события `gondola_open`/`gondola_close` в сцене 4 на `D_OPEN0`/`D_CLOSE0` |
| Веранда: скрип и шаги по доскам | `47_..._generated-wood-veranda-steps` (луп); записи `05/06/07` floorboard creaks, `08` plank drop | событие `steps_wood` в сцене 6, кадр 481 (подъём к столику) |
| Кружка на деревянный стол | `48_..._generated-mug-on-wood` | `cup_clink` переподключён на него; событие в сценах 2 и 6 |
| Капибара (фырканье) | `49_..._generated-capybara-snort` | события `capy`: сцена 2 кадры 1030 и `FLASH+30` |
| Голубь рядом: воркование, взмах | `50_...-pigeon-coo-close`, `51_...-wing-flap` (generated); фоновые записи уже были в `16_birds_animals` | событие `pigeon_coo` в сцене 2 (кадр 2545); `pigeon_flap` готов в мапе для взлётов |
| Хлопушки + «ааах» толпы | `52_..._generated-firecracker-pops`, `53_..._generated-crowd-aah`; запись `01_hard_pop_click__mixkit-2364` | события `firecracker` (сцена 6, 1760) и `crowd_aah` (на `F_T`) |
| Босые шаги по мокрому полу онсэна | `54_..._generated-wet-barefoot-steps` (луп) | событие `steps_wet` в сцене 2 (кадр 291) |
| Дверь сёдзи рёкана | `55_..._generated-shoji-slide` | событие `shoji` в сцене 2 (кадр 285) |
| Плеск при входе в онсэн | `56_..._generated-onsen-body-splash`; записи `09_jumping_into_water__mixkit-1304`, `10_sea_water_splash__mixkit-1198` | событие `splash` в сцене 2 (кадр 565) |
| «Полароид» со вспышкой | `57_..._generated-polaroid-print` (щёлчок + мотор + печать); запись `11_old_camera_shutter_click__mixkit-1137` | `shutter` переподключён на него (сцена 2, `FLASH`) |
| Тихий смех героев без слов | `12_cartoon_giggle__mixkit-743` (запись); взрослый смех уже был в `11_crowd_people` (410/411/425) | событие `laughter` в сцене 4 (`E0+70`) |
| Тихая финальная нота | `58_..._generated-final-musicbox-note` | событие `final_note` в сцене 6 (кадр 2050) |

## Музыка

- Сцена 3 (канатная дорога): вместо Dreaming Big подключён спокойный
  `music/03_cablecar/09_serene_moments__mixkit-27.mp3` (118 с — перекрывает сцену 100 с целиком).
  Запасные: `10_serene_view__mixkit-443` и бесшовный луп
  `90_cablecar_pad_loop__generated-pad-loop.wav` (32 с, CC0) — можно ставить в `MUSIC` как зацикленный фон.
- Титры/финал: сегмент в конце сцены 5 переключён на лирический
  `music/07_credits/08_the_farewell__mixkit-546.mp3` (104 с, настоящий конец);
  прежний `06_...Look At The Bright Side` остался в папке как запасной.
- Зацикленных коммерческих треков нет по природе источника; для длинных кусков
  в `MUSIC` (`core/sound_map.py`) добавляйте следующий трек по окончании предыдущего
  (длительности — в `manifest.json`), для сцены 3 есть готовый бесшовный луп выше.
