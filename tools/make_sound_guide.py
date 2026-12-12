#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Create listening playlists and a Russian sound-design guide from sounds/manifest.json."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOUNDS = ROOT / "sounds"
MANIFEST = json.load(open(SOUNDS / "manifest.json", encoding="utf-8"))

RECORDS = []
for folder, items in MANIFEST["folders"].items():
    for it in items:
        rec = dict(it)
        rec["folder"] = folder
        rec["rel"] = f"{folder}/{it['file']}"
        RECORDS.append(rec)

BY = {}
for r in RECORDS:
    # Mixkit music and SFX use separate numeric namespaces, so the kind
    # must be part of the key or e.g. music #502 collides with SFX #502.
    BY.setdefault((r["kind"], r["source"], str(r["source_id"])), r)
    BY.setdefault((r["source"], str(r["source_id"])), r)


def get(key, kind=None):
    """key: Mixkit id (int) or 'gen:substring'; kind: music/ambience/sfx."""
    if isinstance(key, int):
        if kind:
            hit = BY.get((kind, "Mixkit", str(key)))
            if hit:
                return hit
        return BY.get(("Mixkit", str(key)))
    if isinstance(key, str) and key.startswith("gen:"):
        needle = key[4:]
        for r in RECORDS:
            if r["source"] == "Generated" and needle in r["file"]:
                return r
        return None
    return BY.get(("Mixkit", str(key)))


def fmt(r, show_folder=False):
    if not r:
        return "- *(не найден)*"
    dur = r.get("duration_s")
    d = f"{dur:.1f} с" if dur else "?"
    tail = f" — `{r['folder']}/`" if show_folder else ""
    return f"- `{r['file']}` — {r['title']} ({d}){tail}"


SCENES = [
    dict(
        title="Сцена 01 — зимняя китайская улица (90 с)",
        note="Ночная улица, фонари, магазины, такси, снег. Музыка — неспешная, "
             "с восточным характером; ближе к приезду такси — праздничнее.",
        music=[863, 1065, 979, 502],
        ambience=[2678, 2930, 2465, 361, 375],
        sfx=[1554, 1538, 1561, 3129, 195, 196, 539, 1274, 2706, 719, 718,
             1536, 1566, 538,
             "gen:bamboo-hit", "gen:woodblock", "gen:ice-crack", "gen:snow-impact-soft"],
    ),
    dict(
        title="Сцена 02 — японский онсэн (150 с)",
        note="Пар, горячая вода, капибары, камера, чай. Музыка — прозрачная, "
             "медитативная, с колокольчиками и деревянными инструментами.",
        music=[114, 148, 669, 506],
        ambience=[61, 3126, 2514, 1210],
        sfx=[1133, 2836, 154, 1898, 1270, 1317, 1321, 1817,
             1311, 3000, 1269,
             "gen:chime-bar", "gen:woodblock-high",
             "gen:onsen-bubbling", "gen:steam-vent"],
    ),
    dict(
        title="Сцена 03 — канатная дорога (100 с)",
        note="Кресло поднимается над лесом, ветер, простор. Музыка — широкими "
             "мазками, от лёгкого волнения к восторгу.",
        music=[184, 31, 606, 743],
        ambience=[1267, 1153, 2658, 1237],
        sfx=[2504, 2745, 337, 199, 539, 1268, 2407,
             "gen:chairlift-hum", "gen:cable-clunk", "gen:cable-vibration"],
    ),
    dict(
        title="Сцена 04 — катание на санях (100 с)",
        note="Санки, снежные брызги, прыжки, падения и смех. Музыка — лёгкая, "
             "игривая, ближе к финалу — праздничная.",
        music=[5, 9, 2, 897],
        ambience=[1267, 2427],
        sfx=[1484, 1469, 2498, 753, 2901, 2101,
             "gen:sled-runner-soft", "gen:sled-runner-fast", "gen:snow-spray-short",
             "gen:snow-spray-long", "gen:snow-impact-hard", "gen:taiko-hit-soft"],
    ),
    dict(
        title="Сцена 05 — лыжный спуск (250 с)",
        note="Гондола, вершина, длинный спуск, карвинг, прыжки. Музыка — "
             "энергичная, спортивная, с большими барабанами на прыжках.",
        music=[51, 78, 1091, 680, 676],
        ambience=[1276, 1267, 1153],
        sfx=[2504, 2745, 1484, 2498, 2908, 1273,
             "gen:gondola-hum", "gen:ski-carve-soft", "gen:ski-carve-hard",
             "gen:snow-spray-long", "gen:snow-impact-hard", "gen:taiko-hit-low", "gen:gong-swell"],
    ),
    dict(
        title="Сцена 06 — рождественский рынок и кафе (90 с)",
        note="Рынок, толпа, какао, фейерверк, колокола и финальное пожелание. "
             "Музыка — тёплая, праздничная, с колокольчиками.",
        music=[691, 533, 916, 93],
        ambience=[444, 453, 452, 355, 1330],
        sfx=[2836, 154, 2936, 1817, 424, 1689, 603, 621, 2988, 939,
             "gen:fireplace-crackle"],
    ),
    dict(
        title="Титры",
        note="Спокойное завершение, благодарность зрителю.",
        music=[839, 1073, 599],
        ambience=[1330],
        sfx=[939, 3109],
    ),
]


def playlists():
    outdir = SOUNDS / "playlists"
    outdir.mkdir(exist_ok=True)

    def write(name, recs):
        lines = ["#EXTM3U"]
        for r in recs:
            dur = int(round(r.get("duration_s") or 0))
            lines.append(f"#EXTINF:{dur},{r['title']}")
            lines.append("../" + r["rel"].replace("\\", "/"))
        (outdir / name).write_text("\n".join(lines) + "\n", encoding="utf-8")

    music = [r for r in RECORDS if r["kind"] == "music"]
    music.sort(key=lambda r: (r["folder"], r["file"]))
    write("00_all_music.m3u", music)

    amb = [r for r in RECORDS if r["kind"] == "ambience"]
    amb.sort(key=lambda r: (r["folder"], r["file"]))
    write("01_all_ambience.m3u", amb)

    scene_folders = {
        "scene_01_china_street": "01_china_street",
        "scene_02_onsen": "02_onsen",
        "scene_03_cablecar": "03_cablecar",
        "scene_04_sledding": "04_sledding",
        "scene_05_ski_descent": "05_ski_descent",
        "scene_06_market_cafe": "06_market_cafe",
        "scene_07_credits": "07_credits",
    }
    for pl, folder in scene_folders.items():
        recs = [r for r in RECORDS if r["folder"] == f"music/{folder}"]
        write(pl + ".m3u", recs)

    for folder in sorted({r["folder"] for r in RECORDS if r["folder"].startswith("sfx/")}):
        recs = [r for r in RECORDS if r["folder"] == folder]
        write("sfx_" + folder.split("/", 1)[1] + ".m3u", recs)

    print(f"playlists: {len(list(outdir.glob('*.m3u')))} in {outdir}")


def guide():
    lines = []
    A = lines.append
    A("# Гид по звуку для зимнего фильма")
    A("")
    A("Библиотека собрана слоями. Для каждой сцены удобно работать в таком порядке:")
    A("")
    A("1. **Музыка** — один основной трек на сцену, второй для смены настроения "
      "или финала. Кроссфейд 1.5–2.5 с, громкость подбирайте по картинке.")
    A("2. **Эмбиент** — длинный фон, зациклить и убрать на −18…−12 dB под музыку. "
      "Именно он «оживляет» мир: ветер, вода, толпа, птицы, огонь.")
    A("3. **SFX** — точечные звуки по кадрам из `core/timing.py` (такси, двери, "
      "шаги, затвор, бокалы, фейерверк). Держать на −8…−3 dB, чтобы читались.")
    A("")
    A("Все имена ниже — реальные файлы из этой библиотеки. Полный каталог с "
      "длительностями, источниками и лицензиями — в `manifest.json`. "
      "Плейлисты для прослушивания — в `playlists/`.")
    A("")
    for i, sc in enumerate(SCENES, 1):
        A(f"## {sc['title']}")
        A("")
        A(sc["note"])
        A("")
        A("**Музыка:**")
        for k in sc["music"]:
            A(fmt(get(k, "music")))
        A("")
        A("**Эмбиент:**")
        for k in sc["ambience"]:
            A(fmt(get(k, "ambience")))
        A("")
        A("**Ключевые SFX:**")
        for k in sc["sfx"]:
            A(fmt(get(k, "sfx"), show_folder=True))
        A("")
    A("## Быстрые правила микса")
    A("")
    A("- Музыка: −12…−8 dBFS под эмбиентом; на пиках сцены можно поднять на 2–3 dB.")
    A("- Эмбиент: −22…−16 dBFS; ветер и вода не должны перекрывать музыку.")
    A("- SFX: −10…−4 dBFS; самые важные акценты (дверь, бокал, затвор) — ярче.")
    A("- Не ставьте два одинаковых файла подряд без паузы: в папках есть варианты "
      "с разными ID — чередуйте их.")
    A("- Для лупов включайте кроссфейд в Blender (Sound strip → Fade) или "
      "обрезайте по нулевой точке; сгенерированные лупы уже сведены по краям.")
    A("")
    path = SOUNDS / "GUIDE.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("guide:", path)


def main():
    playlists()
    guide()


if __name__ == "__main__":
    main()
