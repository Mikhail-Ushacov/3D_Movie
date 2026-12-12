"""Sound plan of the film: which real files from sounds/ play where.

Edit the tables below.  A file is given as ("folder/NN", ...) - the folder inside sounds/
and the two-digit prefix of the file name (so you do not need to type the long names).
Times of music/ambience are in SECONDS from the start of the scene (not the whole film).

MUSIC   : (scene, "music/01_china_street/01", start_s, length_s|None, volume, fade_in_s, fade_out_s)
          length None = until the end of the scene (+ its transition overlap).
AMBIENCE: (scene, "ambience/03_mountain_forest/01", start_s, end_s|None, volume) - looped
SFX     : event kind (timing.add_event) -> (file, volume).  Kinds not listed here (or whose file
          is missing) are still synthesized by core/audio.py.
Files dropped in sounds/custom/ (music.* / sfx_<kind>.*) override everything here.
"""

S1, S2, S3, S4, S5, S6 = ("01_China_Street", "02_Onsen_Courtyard", "03_CableCar",
                          "04_Sledding", "05_SkiDescent", "06_Market_Cafe")

MUSIC = [
    (S1, "music/01_china_street/01", 0, None, 0.55, 3, 5),       # A Decade in Beijing
    (S2, "music/02_onsen/02", 0, None, 0.55, 4, 5),              # Forest Mist Whispers
    (S3, "music/03_cablecar/09", 0, None, 0.55, 3, 5),           # Serene Moments (calm, no percussion); alt /10 Serene View, /90 pad loop
    (S4, "music/04_sledding/01", 0, None, 0.55, 3, 5),           # Feeling Happy
    (S5, "music/03_cablecar/01", 0, 86, 0.55, 3, 9),             # Vastness (ascent)
    (S5, "music/05_ski_descent/04", 76, 96, 0.55, 8, 8),         # Ride the Waves (descent)
    (S5, "music/05_ski_descent/08", 164, 44, 0.50, 8, 8),        # Golden Storm (last runs)
    (S5, "music/07_credits/08", 200, None, 0.50, 8, 4),          # The Farewell (lyrical, real ending); alt /06 Look at the Bright Side
    (S6, "music/06_market_cafe/01", 0, 62, 0.55, 3, 8),          # Holidays 2 (market)
    (S6, "Silent Night - Instrumental", 54, None, 0.60, 8, 6),   # fireworks + greeting
]

AMBIENCE = [
    (S1, "ambience/01_city_night/01", 0, None, 0.35),
    (S2, "ambience/02_onsen_water/01", 0, None, 0.35),
    (S3, "ambience/03_mountain_forest/01", 0, None, 0.30),
    (S4, "ambience/03_mountain_forest/03", 0, None, 0.30),
    (S5, "ambience/03_mountain_forest/05", 0, None, 0.30),
    (S6, "ambience/04_market_cafe/08", 0, 70, 0.30),
    (S6, "ambience/05_fireplace/04", 60, None, 0.20),
]

SFX = {
    "taxi_arrive": ("sfx/03_city_transport/07", 0.7),
    "taxi_leave": ("sfx/03_city_transport/06", 0.6),
    "door_open": ("sfx/05_doors/01", 0.7),
    "door_close": ("sfx/05_doors/03", 0.7),
    "car_pass": ("sfx/03_city_transport/02", 0.55),
    "steps": ("sfx/02_footsteps/01", 0.45),
    "cloth_whoosh": ("sfx/15_impacts_foley/11", 0.6),
    "lift_start": ("sfx/08_lift_gondola/01", 0.45),
    "bar_close": ("sfx/08_lift_gondola/06", 0.6),
    "gondola": ("sfx/08_lift_gondola/02", 0.45),
    "sled_run": ("sfx/09_sled_ski/02", 0.6),
    "sled_glide": ("sfx/09_sled_ski/01", 0.5),
    "sled_jump": ("sfx/09_sled_ski/05", 0.6),
    "shutter": ("sfx/18_missing_for_film/57", 0.8),   # instant camera: click + whir + print (scene 2 FLASH)
    "carve": ("sfx/09_sled_ski/04", 0.55),
    "land": ("sfx/01_snow_wind/09", 0.6),
    "firework": ("sfx/12_fireworks/06", 0.7),
    "bells": ("sfx/13_bells_chimes/01", 0.6),
    "cup_clink": ("sfx/18_missing_for_film/48", 0.7),  # ceramic mug on wooden table
    # --- kinds added for the gaps in sounds/MISSING.md (events live in the scenes) ---
    "bindings": ("sfx/18_missing_for_film/41", 0.8),        # ski bindings fasten (S5 GEAR_ON)
    "gear_toss": ("sfx/18_missing_for_film/43", 0.75),      # board/skis+poles thrown on snow (S5 end)
    "sled_stop": ("sfx/18_missing_for_film/44", 0.8),       # sled hits snowbank (S4 F_RUN_END)
    "gondola_open": ("sfx/18_missing_for_film/45", 0.7),    # cabin door opens (S4 D_OPEN0)
    "gondola_close": ("sfx/18_missing_for_film/46", 0.7),   # cabin door closes (S4 D_CLOSE0)
    "steps_wood": ("sfx/18_missing_for_film/47", 0.5),      # veranda boards (S6 up the steps)
    "capy": ("sfx/18_missing_for_film/49", 0.6),            # capybara contented snort
    "pigeon_coo": ("sfx/18_missing_for_film/50", 0.5),      # pigeon cooing close-up
    "pigeon_flap": ("sfx/18_missing_for_film/51", 0.55),    # pigeon wing flap
    "firecracker": ("sfx/18_missing_for_film/52", 0.6),     # party firecracker pops (S6 finale)
    "crowd_aah": ("sfx/18_missing_for_film/53", 0.45),      # crowd "aaah" at the greeting (S6 F_T)
    "steps_wet": ("sfx/18_missing_for_film/54", 0.5),       # barefoot wet-deck steps (S2)
    "shoji": ("sfx/18_missing_for_film/55", 0.65),          # sliding ryokan door (S2 gate)
    "splash": ("sfx/18_missing_for_film/56", 0.65),         # entering the onsen water (S2 pool)
    "laughter": ("sfx/18_missing_for_film/12", 0.55),       # quiet hero giggle (recorded)
    "final_note": ("sfx/18_missing_for_film/58", 0.55),     # music-box final chord (S6 end)
}
