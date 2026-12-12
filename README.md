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
Звук и музыка
При сборке core/audio.py автоматически генерирует стерео-микс sounds/generated/winter_film_mix.wav с музыкой под настроение каждой сцены, эмбиентом и SFX, привязанными к кадрам из core/timing.py.
Чтобы подменить синтезированную музыку или отдельные эффекты своими файлами, положите их в sounds/custom/ (формат имён указан в sounds/custom/README.txt).
Подробный каталог подобранных треков и SFX для ручного сведения описан в sounds/README.md и sounds/GUIDE.md.
Скрипты управления звуковой библиотекой находятся в tools/build_sound_library.py, tools/generate_library_sfx.py, tools/make_sound_guide.py, tools/verify_sound_library.py.