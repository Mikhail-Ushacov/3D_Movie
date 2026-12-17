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

