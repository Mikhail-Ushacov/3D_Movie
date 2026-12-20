# Winter Film — Procedural 3D Animated Short (Blender)

Процедурно генерируемый 3D-мультфильм в **Blender (EEVEE / AgX, 1920×1080, 24 fps)** о зимнем путешествии игрушечной капибары и плюшевого голубя: от утренней китайской улицы и онсэна до канатной дороги, спуска на санках, лыжного спуска и рождественской ярмарки.

Полная длительность — **19 032 кадра (~13 мин 13 с)** при 24 fps. Вся геометрия, риги, материалы, анимации, камеры, снег/пар/фейерверки и синтезированный стерео-саундтрек создаются из кода без ручного моделирования.

## Структура проекта

```text
├── build_all.py            # Главная точка входа: сборка всех 6 сцен, мастера и аудио
├── core/                   # Движок и утилиты
│   ├── compat.py           # Совместимость Blender 4.x/5.x, EEVEE, AgX, арматуры, ключи
│   ├── timing.py           # Таймлайн, смещения сцен, переходы и реестр звуковых событий
│   ├── materials.py        # Процедурные PBR-материалы (снег, асфальт, дерево, вода, пар)
│   ├── terrain.py          # BVH-сэмплер поверхности (GroundSampler), сугробы, горы
│   ├── camera.py           # Эрмитовы сплайны камер, тряска, DoF, add_shot
│   ├── animation.py        # Походка, позы и циклы героев
│   ├── choreo.py           # Класс Actor (цепочки idle -> walk -> turn)
│   ├── continuity.py       # Константы для склеек (match-cuts между сценами)
│   ├── fx.py               # Geometry Nodes снег, объёмный пар, шлейф санок, фейерверки
│   └── audio.py            # Стерео-синтезатор саундтрека (44.1 кГц) и расстановка в VSE
├── assets/                 # Процедурные персонажи, транспорт и окружение
│   ├── heroes.py           # HeroAssetLibrary: капибара, голубь, шапка, пончо (SDF + UV + мех)
│   ├── capybaras_npc.py    # Реалистичные капибары (sit / stand / loaf) для онсэна
│   ├── people.py           # Массовка: прохожие, водители, лыжники, бариста
│   ├── props_shared.py     # Такси, билборд, китайская арка, фонари, санки, ёлки, кружки
│   ├── props_extra.py      # Трафик, снеговики, бамбук, коты, птицы, фоновые кварталы
│   ├── props_onsen.py      # Рёканы, горячий источник, новогодний бонсай, штатив с камерой
│   ├── props_winter.py     # Пряничный домик, шале, подъёмник, гондолы, ярмарка, лыжи
│   ├── lift.py             # Бесконечная петля канатной дороги (CableLoop)
│   └── riders.py           # Сплайновая физика спусков по рельефу (лыжи, сноуборд, санки)
├── scenes/                 # Постановка и хореография 6 сцен + мастер-монтаж
│   ├── scene_01_city.py        # 01_China_Street (90 с)
│   ├── scene_02_onsen.py       # 02_Onsen_Courtyard (150 с)
│   ├── scene_03_cablecar.py    # 03_CableCar (100 с)
│   ├── scene_04_sledding.py    # 04_Sledding (120 с)
│   ├── scene_05_ski.py         # 05_SkiDescent (250 с)
│   ├── scene_06_market_cafe.py # 06_Market_Cafe (90 с)
│   └── master_movie.py         # Склейка в 00_Master_Film (GAMMA_CROSS + аудио + auto-switch)
├── sounds/                 # Звуковая библиотека, манифест, плейлисты и custom-оверрайды
│   ├── GUIDE.md / README.md / VERIFY.md
│   ├── manifest.json / index.csv
│   ├── playlists/*.m3u
│   └── custom/README.txt
└── tools/                  # Утилиты сборки, отладки камер, проверки клиппинга и звука

Сцены фильма
№	Сцена	Длительность	Кадры	Переход
1	01_China_Street	90 с	2 160	30 кадров
2	02_Onsen_Courtyard	150 с	3 600	36 кадров
3	03_CableCar	100 с	2 400	36 кадров
4	04_Sledding	120 с	2 880	30 кадров
5	05_SkiDescent	250 с	6 000	36 кадров
6	06_Market_Cafe	90 с	2 160	—
Быстрый старт
Требования
Blender 4.2+ / 5.x (используются встроенные bpy, bmesh, mathutils, numpy).
Для вспомогательных скриптов в tools/ (опционально): Pillow (sheet.py), mutagen / soundfile (verify_sound_library.py).
Сборка фильма
Запуск в Blender с интерфейсом (или открытие build_all.py в Text Editor → Run Script):
Bash
blender --python build_all.py
Сборка в фоне с сохранением в film.blend:
Bash
blender -b --python tools/build_and_save.py
Выборочная пересборка отдельных сцен (ускоряет итерации):
Bash
# Bash
WF_SCENES=1,3 blender --python build_all.py

# PowerShell
$env:WF_SCENES="1,3"; blender --python build_all.py
Проверка и отладка (tools/)
Тестовый рендер выбранных кадров:
Bash
blender -b --python tools/render_check.py -- out_check 01:330,780 02:2871
Рендер кадров из уже сохранённого film.blend (без пересборки):
Bash
blender -b film.blend --python tools/rc.py -- out_check 640x360 05:100,3400
Проверка пересечений камер и персонажей со стенами/рельефом:
Bash
blender -b --python tools/clip_check.py -- 1,2
Сборка контакт-листа из рендеров:
Bash
python tools/sheet.py out_check 3
## Рендер: финал и быстрый режим

```bash
py -3 render_film.py                                        # финал 1080p, 64 сэмпла -> render/winter_film.mp4
py -3 render_film.py --quality fast --workers 2             # быстрый просмотр: 960x540, 8 сэмплов, без motion blur / bloom
py -3 render_film.py --quality fast --workers 2 --step 2    # то же, каждый 2-й кадр (12 к/с) - ещё вдвое быстрее
```

Кадры быстрого режима лежат в `render/frames_fast/` (не смешиваются с финалом), видео - `render/winter_film_fast.mp4`.
`--workers 2` запускает 2 процесса Blender на сцену (на одной видеокарте больше 2 ничего не даёт).
Замеры (сцена 1, RX 5700 XT): было 42-67 с/кадр в 1080p (на 90 % - объёмный пар/дым при `volumetric_tile_size=2`),
стало ~5 с/кадр (tile 4, 32 сэмпла объёма - тот же вид); `--quality fast` - ~0.4 с/кадр.
Рейтрейсинг в EEVEE выключен (пятнистое стекло, утечки света); стекло - шейдер с alpha-blend без Transmission;
точечные «подсветки» магазинов/фонарей без теней (иначе переполнение shadow pool и пропадающие тени).

## Люди и камера сцены 1

* Люди: фиксированный ростер (`assets/crowd_plan.py`): 13 «патрульных» (ходят по полосе тротуара, останавливаются у витрин,
  разворачиваются и идут обратно - на весь фильм) + 15 стоящих (болтающие пары, смотрящие в витрины). Никто не появляется и
  не исчезает (ни scale-pop, ни hide). Проверка: `py -3 tools/crowd_check.py` (мебель, зона героев, камера, пустые участки)
  и `blender -b film.blend --python tools/crowd_check_blend.py` (после сборки: число людей, нет ключей scale/hide, нет скачков).
* Камера сцены 1 - данные в `scenes/scene_01_shots.py` (11 длинных планов вместо 20 коротких).
* `tools/ab_artifacts.py` - A/B-рендер кадра с разными настройками (рейтрейсинг, bloom, стекло) для поиска артефактов.
* `tools/rc.py` теперь рендерит кадр как анимацию из одного кадра (иначе в фоновом режиме камера/анимация оставались на 1-м кадре).

Быстрая проверка без пересборки

Один раз собрать и сохранить film.blend, дальше все проверки работают с сохранённым файлом:

```bash
blender -b --python tools/build_and_save.py
blender -b film.blend --python tools/rc.py -- out_check 1280x720 01:870,2030 # кадры сцены:номер (RC_SAMPLES=64 для финального качества)
blender -b film.blend --python tools/qa_scan.py -- --scenes 1,2 --out out/qa_scan # z-fighting, пол/воздух, камера в стене -> out/qa_scan.txt/.json
blender -b film.blend --python tools/noise_probe.py -- 640x360 01:870 03:700 --variants no_rt,all_hi # шум по вариантам настроек EEVEE
```

Примечания:

* core/clip_tune.py при сборке ставит каждой камере свой near clip (до 0.06 вместо 0.004): глубина точнее, плоскости стёкол/постеров/снега на расстоянии не мерцают. Отключить: WF_NO_CLIPTUNE=1.
* tools/qa_scan.py считает z-fight с учётом реальных камер (расстояние, видимость), поэтому в отчёт попадают только пары, видимые в кадре.
* Относительные пути вывода у rc.py считаются от папки проекта.

Звук и музыка
При сборке core/audio.py автоматически генерирует стерео-микс sounds/generated/winter_film_mix.wav с музыкой под настроение каждой сцены, эмбиентом и SFX, привязанными к кадрам из core/timing.py.
Чтобы подменить синтезированную музыку или отдельные эффекты своими файлами, положите их в sounds/custom/ (формат имён указан в sounds/custom/README.txt).
Подробный каталог подобранных треков и SFX для ручного сведения описан в sounds/README.md и sounds/GUIDE.md.
Проверка лицензий музыки: `sounds/MUSIC_LICENSES.md`.
Финальный звук собирает `py -3 tools/mix_soundtrack.py` по `core/cue_sheet.py` (данные анимации — `render/audio/motion_cues.json` из `tools/probe_motion_cues.py`); что звучит, что проверить на слух и чего не хватает — `sounds/AUDIO_REWORK_2026-12-20.md`.
Скрипты управления звуковой библиотекой находятся в tools/build_sound_library.py, tools/generate_library_sfx.py, tools/make_sound_guide.py, tools/verify_sound_library.py.
