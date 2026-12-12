# Гид по звуку для зимнего фильма

Библиотека собрана слоями. Для каждой сцены удобно работать в таком порядке:

1. **Музыка** — один основной трек на сцену, второй для смены настроения или финала. Кроссфейд 1.5–2.5 с, громкость подбирайте по картинке.
2. **Эмбиент** — длинный фон, зациклить и убрать на −18…−12 dB под музыку. Именно он «оживляет» мир: ветер, вода, толпа, птицы, огонь.
3. **SFX** — точечные звуки по кадрам из `core/timing.py` (такси, двери, шаги, затвор, бокалы, фейерверк). Держать на −8…−3 dB, чтобы читались.

Все имена ниже — реальные файлы из этой библиотеки. Полный каталог с длительностями, источниками и лицензиями — в `manifest.json`. Плейлисты для прослушивания — в `playlists/`.

## Сцена 01 — зимняя китайская улица (90 с)

Ночная улица, фонари, магазины, такси, снег. Музыка — неспешная, с восточным характером; ближе к приезду такси — праздничнее.

**Музыка:**
- `01_a_decade_in_beijing__mixkit-863.mp3` — A Decade in Beijing (116.7 с)
- `02_happy_chinese_new_year__mixkit-1065.mp3` — Happy Chinese New Year! (153.1 с)
- `07_wo_ai_ni__mixkit-979.mp3` — Wo Ai Ni (147.0 с)
- `03_winter_wind__mixkit-502.mp3` — Winter Wind (91.9 с)

**Эмбиент:**
- `01_urban_city_ambience_at_night__mixkit-2678.wav` — Urban city ambience at night (126.3 с)
- `02_city_traffic_background_ambience__mixkit-2930.wav` — City traffic background ambience (67.2 с)
- `03_urban_ambient_sound__mixkit-2465.wav` — Urban ambient sound (65.7 с)
- `04_city_downtown_crowd_ambience__mixkit-361.wav` — City downtown crowd ambience (120.1 с)
- `05_street_ambience_with_walking_people__mixkit-375.wav` — Street ambience with walking people (47.1 с)

**Ключевые SFX:**
- `01_passing_car_and_urban_ambience__mixkit-1554.wav` — Passing car and urban ambience (14.0 с) — `sfx/03_city_transport/`
- `02_fast_car_drive_by__mixkit-1538.wav` — Fast car drive by (3.8 с) — `sfx/03_city_transport/`
- `03_cars_starting__mixkit-1561.wav` — Cars starting (14.3 с) — `sfx/03_city_transport/`
- `10_car_door_close__mixkit-3129.wav` — Car door close (7.2 с) — `sfx/03_city_transport/`
- `01_creaky_door_open__mixkit-195.wav` — Creaky door open (2.7 с) — `sfx/05_doors/`
- `03_door_hard_shut__mixkit-196.wav` — Door hard shut (0.5 с) — `sfx/05_doors/`
- `01_footsteps_on_the_snow__mixkit-539.wav` — Footsteps on the snow (10.1 с) — `sfx/02_footsteps/`
- `04_crunchy_road_fast_walking_loop__mixkit-1274.wav` — Crunchy road fast walking loop (23.2 с) — `sfx/02_footsteps/`
- `11_bus_passing_by_in_a_city__mixkit-2706.wav` — Bus passing by in a city (14.1 с) — `sfx/03_city_transport/`
- `01_car_double_horn__mixkit-719.wav` — Car double horn (0.9 с) — `sfx/04_vehicles/`
- `02_car_horn__mixkit-718.wav` — Car horn (0.7 с) — `sfx/04_vehicles/`
- `07_old_car_arriving__mixkit-1536.wav` — Old car arriving (10.7 с) — `sfx/03_city_transport/`
- `09_car_engine_start__mixkit-1566.wav` — Car engine start (2.6 с) — `sfx/03_city_transport/`
- `03_footsteps_on_frozen_ground__mixkit-538.wav` — Footsteps on frozen ground (12.9 с) — `sfx/02_footsteps/`
- `26_bamboo_hit__generated-bamboo-hit.wav` — Bamboo hit (0.9 с) — `sfx/17_asia_percussion/`
- `24_woodblock__generated-woodblock.wav` — Woodblock (0.6 с) — `sfx/17_asia_percussion/`
- `11_ice_crack__generated-ice-crack.wav` — Ice crust crack (1.2 с) — `sfx/01_snow_wind/`
- `09_snow_impact_soft__generated-snow-impact-soft.wav` — Snow impact, soft landing (1.8 с) — `sfx/01_snow_wind/`

## Сцена 02 — японский онсэн (150 с)

Пар, горячая вода, капибары, камера, чай. Музыка — прозрачная, медитативная, с колокольчиками и деревянными инструментами.

**Музыка:**
- `01_kodama_night_town__mixkit-114.mp3` — Kodama Night Town (184.8 с)
- `02_forest_mist_whispers__mixkit-148.mp3` — Forest Mist Whispers (150.9 с)
- `05_harp_relax__mixkit-669.mp3` — Harp Relax (120.7 с)
- `06_little_bells__mixkit-506.mp3` — Little Bells (102.8 с)

**Эмбиент:**
- `01_natural_ambience_with_flowing_water_and_birds__mixkit-61.wav` — Natural ambience with flowing water and birds (48.0 с)
- `02_water_flowing_ambience_loop__mixkit-3126.wav` — Water flowing ambience loop (51.0 с)
- `04_forest_waterfall_loop__mixkit-2514.wav` — Forest waterfall loop (25.0 с)
- `06_forest_birds_ambience__mixkit-1210.wav` — Forest birds ambience (151.6 с)

**Ключевые SFX:**
- `01_camera_shutter_click__mixkit-1133.wav` — Camera shutter click (0.4 с) — `sfx/07_camera/`
- `02_glasses_clinking__mixkit-2836.wav` — Glasses clinking (1.2 с) — `sfx/10_cafe_kitchen/`
- `03_a_couple_of_glasses_clink__mixkit-154.wav` — A couple of glasses clink (2.6 с) — `sfx/10_cafe_kitchen/`
- `11_cloth_slide_out__mixkit-1898.wav` — Cloth slide out (1.8 с) — `sfx/15_impacts_foley/`
- `14_footsteps_on_stones_loop__mixkit-1270.wav` — Footsteps on stones loop (29.4 с) — `sfx/02_footsteps/`
- `01_water_bubble__mixkit-1317.wav` — Water bubble (0.4 с) — `sfx/06_water_onsen/`
- `02_deep_water_bubbles__mixkit-1321.wav` — Deep water bubbles (5.9 с) — `sfx/06_water_onsen/`
- `08_kettle_boiling__mixkit-1817.wav` — Kettle boiling (63.3 с) — `sfx/06_water_onsen/`
- `09_water_splash__mixkit-1311.wav` — Water splash (1.5 с) — `sfx/06_water_onsen/`
- `03_liquid_bubble__mixkit-3000.wav` — Liquid bubble (1.0 с) — `sfx/06_water_onsen/`
- `11_walking_on_stones_loop__mixkit-1269.wav` — Walking on stones loop (15.3 с) — `sfx/02_footsteps/`
- `28_chime_bar__generated-chime-bar.wav` — Chime bar (3.5 с) — `sfx/17_asia_percussion/`
- `25_woodblock_high__generated-woodblock-high.wav` — Woodblock, high (0.5 с) — `sfx/17_asia_percussion/`
- `09_onsen_bubbling__generated-onsen-bubbling.wav` — Onsen bubbling, gentle (loop) (8.0 с) — `ambience/02_onsen_water/`
- `10_steam_vent__generated-steam-vent.wav` — Steam vent (loop) (6.0 с) — `ambience/02_onsen_water/`

## Сцена 03 — канатная дорога (100 с)

Кресло поднимается над лесом, ветер, простор. Музыка — широкими мазками, от лёгкого волнения к восторгу.

**Музыка:**
- `01_vastness__mixkit-184.mp3` — Vastness (229.9 с)
- `02_dreaming_big__mixkit-31.mp3` — Dreaming Big (110.4 с)
- `05_drawing_the_sky__mixkit-606.mp3` — Drawing the Sky (206.6 с)
- `06_holiday_01__mixkit-743.mp3` — Holiday 01 (105.4 с)

**Эмбиент:**
- `01_wind_in_the_top_of_the_mountain__mixkit-1267.wav` — Wind in the top of the mountain (31.8 с)
- `04_blizzard_cold_winds__mixkit-1153.wav` — Blizzard cold winds (130.5 с)
- `05_wind_blowing_ambience__mixkit-2658.wav` — Wind blowing ambience (61.8 с)
- `03_wind_in_the_forest__mixkit-1237.wav` — Wind in the forest (25.3 с)

**Ключевые SFX:**
- `01_industrial_machine_hum__mixkit-2504.wav` — Industrial machine hum (50.0 с) — `sfx/08_lift_gondola/`
- `02_low_drone_engine_hum__mixkit-2745.wav` — Low drone engine hum (88.4 с) — `sfx/08_lift_gondola/`
- `10_wooden_floorboard_creak__mixkit-337.wav` — Wooden floorboard creak (1.0 с) — `sfx/05_doors/`
- `09_creaking_door_open_and_close__mixkit-199.wav` — Creaking door open and close (5.9 с) — `sfx/05_doors/`
- `01_footsteps_on_the_snow__mixkit-539.wav` — Footsteps on the snow (10.1 с) — `sfx/02_footsteps/`
- `06_hawk_bird_squawk__mixkit-1268.wav` — Hawk bird squawk (2.7 с) — `sfx/16_birds_animals/`
- `12_strong_wild_wind_in_a_storm__mixkit-2407.wav` — Strong wild wind in a storm (13.7 с) — `sfx/01_snow_wind/`
- `01_chairlift_hum__generated-chairlift-hum.wav` — Chairlift motor and sheaves (loop) (8.0 с) — `sfx/08_lift_gondola/`
- `03_lift_cable_clunk__generated-lift-cable-clunk.wav` — Lift cable clunk (1.2 с) — `sfx/08_lift_gondola/`
- `04_cable_vibration__generated-cable-vibration.wav` — Cable vibration (loop) (4.0 с) — `sfx/08_lift_gondola/`

## Сцена 04 — катание на санях (100 с)

Санки, снежные брызги, прыжки, падения и смех. Музыка — лёгкая, игривая, ближе к финалу — праздничная.

**Музыка:**
- `01_feeling_happy__mixkit-5.mp3` — Feeling Happy (148.0 с)
- `03_kidding_around__mixkit-9.mp3` — Kidding Around (107.0 с)
- `02_comical__mixkit-2.mp3` — Comical (114.5 с)
- `06_a_very_happy_christmas__mixkit-897.mp3` — A Very Happy Christmas (130.1 с)

**Эмбиент:**
- `01_wind_in_the_top_of_the_mountain__mixkit-1267.wav` — Wind in the top of the mountain (31.8 с)
- `07_breeze_through_the_trees__mixkit-2427.wav` — Breeze through the trees (14.3 с)

**Ключевые SFX:**
- `03_speeding_swoosh__mixkit-1484.wav` — Speeding swoosh (4.0 с) — `sfx/09_sled_ski/`
- `05_flying_fast_swoosh__mixkit-1469.wav` — Flying fast swoosh (1.6 с) — `sfx/09_sled_ski/`
- `06_body_impact_falling_into_the_sand__mixkit-2498.wav` — Body impact falling into the sand (1.1 с) — `sfx/09_sled_ski/`
- `06_heavy_fall_into_mud__mixkit-753.wav` — Heavy fall into mud (0.6 с) — `sfx/15_impacts_foley/`
- `03_epic_movie_impact__mixkit-2901.wav` — Epic movie impact (5.1 с) — `sfx/15_impacts_foley/`
- `01_skateboard_sliding_in_the_park__mixkit-2101.wav` — Skateboard sliding in the park (7.5 с) — `sfx/09_sled_ski/`
- `01_sled_runners_soft__generated-sled-runner-soft.wav` — Sled runners on soft snow (loop) (6.0 с) — `sfx/09_sled_ski/`
- `02_sled_runners_fast__generated-sled-runner-fast.wav` — Sled runners at speed (loop) (6.0 с) — `sfx/09_sled_ski/`
- `07_snow_spray_short__generated-snow-spray-short.wav` — Short snow spray (1.2 с) — `sfx/09_sled_ski/`
- `08_snow_spray_long__generated-snow-spray-long.wav` — Long snow spray / powder cloud (3.0 с) — `sfx/09_sled_ski/`
- `10_snow_impact_hard__generated-snow-impact-hard.wav` — Snow impact, hard landing (1.4 с) — `sfx/01_snow_wind/`
- `20_taiko_hit_soft__generated-taiko-hit-soft.wav` — Taiko hit, soft (1.6 с) — `sfx/17_asia_percussion/`

## Сцена 05 — лыжный спуск (250 с)

Гондола, вершина, длинный спуск, карвинг, прыжки. Музыка — энергичная, спортивная, с большими барабанами на прыжках.

**Музыка:**
- `01_sports_highlights__mixkit-51.mp3` — Sports Highlights (96.4 с)
- `02_sports_rock__mixkit-78.mp3` — Sports Rock (101.8 с)
- `11_carry_on__mixkit-1091.mp3` — Carry On (95.1 с)
- `06_epical_drums_05__mixkit-680.mp3` — Epical Drums 05 (102.4 с)
- `07_epical_drums_01__mixkit-676.mp3` — Epical Drums 01 (106.0 с)

**Эмбиент:**
- `02_wind_howl_exterior__mixkit-1276.wav` — Wind howl exterior (31.2 с)
- `01_wind_in_the_top_of_the_mountain__mixkit-1267.wav` — Wind in the top of the mountain (31.8 с)
- `04_blizzard_cold_winds__mixkit-1153.wav` — Blizzard cold winds (130.5 с)

**Ключевые SFX:**
- `01_industrial_machine_hum__mixkit-2504.wav` — Industrial machine hum (50.0 с) — `sfx/08_lift_gondola/`
- `02_low_drone_engine_hum__mixkit-2745.wav` — Low drone engine hum (88.4 с) — `sfx/08_lift_gondola/`
- `03_speeding_swoosh__mixkit-1484.wav` — Speeding swoosh (4.0 с) — `sfx/09_sled_ski/`
- `06_body_impact_falling_into_the_sand__mixkit-2498.wav` — Body impact falling into the sand (1.1 с) — `sfx/09_sled_ski/`
- `04_movie_trailer_epic_impact__mixkit-2908.wav` — Movie trailer epic impact (4.9 с) — `sfx/15_impacts_foley/`
- `08_gravel_stones_small_avalanche__mixkit-1273.wav` — Gravel stones small avalanche (1.4 с) — `sfx/09_sled_ski/`
- `02_gondola_hum__generated-gondola-hum.wav` — Gondola cable hum, deep (loop) (8.0 с) — `sfx/08_lift_gondola/`
- `04_ski_carve_soft__generated-ski-carve-soft.wav` — Ski carving, soft snow (loop) (6.0 с) — `sfx/09_sled_ski/`
- `05_ski_carve_hard__generated-ski-carve-hard.wav` — Ski carving, hard packed snow (loop) (6.0 с) — `sfx/09_sled_ski/`
- `08_snow_spray_long__generated-snow-spray-long.wav` — Long snow spray / powder cloud (3.0 с) — `sfx/09_sled_ski/`
- `10_snow_impact_hard__generated-snow-impact-hard.wav` — Snow impact, hard landing (1.4 с) — `sfx/01_snow_wind/`
- `18_taiko_hit_low__generated-taiko-hit-low.wav` — Taiko hit, low (1.8 с) — `sfx/17_asia_percussion/`
- `17_gong_swell__generated-gong-swell.wav` — Gong swell (6.0 с) — `sfx/17_asia_percussion/`

## Сцена 06 — рождественский рынок и кафе (90 с)

Рынок, толпа, какао, фейерверк, колокола и финальное пожелание. Музыка — тёплая, праздничная, с колокольчиками.

**Музыка:**
- `01_holidays_2__mixkit-691.mp3` — Holidays 2 (107.5 с)
- `04_santa_claus_is_here__mixkit-533.mp3` — Santa Claus is Here! (165.5 с)
- `06_see_you_next_christmas__mixkit-916.mp3` — See You Next Christmas (102.5 с)
- `07_tinsel_and_mistletoe__mixkit-93.mp3` — Tinsel and Mistletoe (95.0 с)

**Эмбиент:**
- `01_restaurant_crowd_talking_ambience__mixkit-444.wav` — Restaurant crowd talking ambience (120.0 с)
- `02_hotel_lobby_with_dining_area_ambience__mixkit-453.wav` — Hotel lobby with dining area ambience (46.9 с)
- `03_hotel_restaurant_ambience_and_footsteps__mixkit-452.wav` — Hotel restaurant ambience and footsteps (28.0 с)
- `04_restaurant_party_crowd_loop__mixkit-355.wav` — Restaurant party crowd loop (61.6 с)
- `01_campfire_crackles__mixkit-1330.wav` — Campfire crackles (24.0 с)

**Ключевые SFX:**
- `02_glasses_clinking__mixkit-2836.wav` — Glasses clinking (1.2 с) — `sfx/10_cafe_kitchen/`
- `03_a_couple_of_glasses_clink__mixkit-154.wav` — A couple of glasses clink (2.6 с) — `sfx/10_cafe_kitchen/`
- `01_wine_glass_clink__mixkit-2936.wav` — Wine glass clink (1.2 с) — `sfx/10_cafe_kitchen/`
- `08_kettle_boiling__mixkit-1817.wav` — Kettle boiling (63.3 с) — `sfx/06_water_onsen/`
- `01_crowd_laugh__mixkit-424.wav` — Crowd laugh (4.1 с) — `sfx/11_crowd_people/`
- `01_multiple_fireworks_explosions__mixkit-1689.wav` — Multiple fireworks explosions (3.3 с) — `sfx/12_fireworks/`
- `03_church_bell_calling__mixkit-603.wav` — Church bell calling (28.0 с) — `sfx/13_bells_chimes/`
- `04_church_bell_loop__mixkit-621.wav` — Church bell loop (12.0 с) — `sfx/13_bells_chimes/`
- `13_christmas_reveal_tones__mixkit-2988.wav` — Christmas reveal tones (3.0 с) — `sfx/13_bells_chimes/`
- `12_christmas_magic_bell_hit__mixkit-939.wav` — Christmas magic bell hit (4.7 с) — `sfx/13_bells_chimes/`
- `09_fireplace_crackle__generated-fireplace-crackle.wav` — Fireplace crackle and roar (loop) (10.0 с) — `ambience/05_fireplace/`

## Титры

Спокойное завершение, благодарность зрителю.

**Музыка:**
- `01_tears_of_joy__mixkit-839.mp3` — Tears of Joy (140.2 с)
- `07_our_journey__mixkit-1073.mp3` — Our Journey (163.5 с)
- `02_possible_dreams__mixkit-599.mp3` — Possible Dreams (159.3 с)

**Эмбиент:**
- `01_campfire_crackles__mixkit-1330.wav` — Campfire crackles (24.0 с)

**Ключевые SFX:**
- `12_christmas_magic_bell_hit__mixkit-939.wav` — Christmas magic bell hit (4.7 с) — `sfx/13_bells_chimes/`
- `10_relaxing_bell_chime__mixkit-3109.wav` — Relaxing bell chime (1.7 с) — `sfx/13_bells_chimes/`

## Быстрые правила микса

- Музыка: −12…−8 dBFS под эмбиентом; на пиках сцены можно поднять на 2–3 dB.
- Эмбиент: −22…−16 dBFS; ветер и вода не должны перекрывать музыку.
- SFX: −10…−4 dBFS; самые важные акценты (дверь, бокал, затвор) — ярче.
- Не ставьте два одинаковых файла подряд без паузы: в папках есть варианты с разными ID — чередуйте их.
- Для лупов включайте кроссфейд в Blender (Sound strip → Fade) или обрезайте по нулевой точке; сгенерированные лупы уже сведены по краям.

