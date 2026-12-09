# Snow cover against Sentinel-2

> **Experimental model run. Not validated against field observations. Not an avalanche forecast.**

This replays the snowpack model over archived HRRR weather and sets its snow cover beside what the Sentinel-2
satellites saw on the same slopes, over 10 winters. It asks one thing: does the model's snow leave each
slope when the scenes show it leaving? It is one check among several, and whatever it shows the notice above stands.
The thresholds in the settings file were taken from the plan before the scene archive existed and have not been changed.
The counting rules described below were written after one early look at a single area and winter, which already showed the model losing its snow early, and before the first full comparison.
No rule or threshold was changed after seeing these results. What was added afterwards is the count of late snow, the last three sensitivity columns and the wording of the caveats.
Model: socal_snowpack 204ff71372ec, socal_snow 0.1.0, params b92c093f9cfb, ingest 79a99dfeba7b.

Contains modified Copernicus Sentinel data 2016-2026, processed by ESA.

## How to read this

- A zone is the steep terrain of one peak in one elevation band and one of eight aspects. A zone-winter is one zone over one winter.
- The model has snow on a zone on a day when it holds at least 10 mm of water there at the end of that local day.
- A scene judges a zone when at least 50% of its cells are clear ground or snow, not cloud, shadow or unknown. The zone counts as snow-covered when at least 50% of those cells are snow.
- Snow in a scene is told two ways, and every number that depends on it is given as classification / index. The classification is the scene classification that ships with each scene. The index is the normalised difference snow index from the green and short-wave infrared bands: at least 0.4, with green reflectance of at least 0.1.
- The model's melt-out is the first day after its last day with snow. The scenes give a bracket, not a date: the last scene that showed snow and the first after it that showed the zone bare. Cloud and shadow widen the bracket.
- The error is 0 when the model's date is inside the bracket, and otherwise the days to the bracket's nearer end. Negative means the model lost its snow early.
- Snow that came after a bare spell and did not last is ignored on both sides, but the two sides cannot measure that alike. In the model it is a spell shorter than 5 days, about the time between satellite passes. In the scenes it is snow whose first and last snowy scenes are under 5 days apart: in practice snow seen in a single scene, however far apart the bare scenes around it. Setting that snow aside can only make the scenes' melt-out earlier, which flatters a model that runs early. The sensitivity table gives the results with every snowy scene kept.
- A zone-winter with under 14 days of snow on either side has no melt-out to compare. The model's days are counted one by one; the scenes' are the days from the first to the last snowy scene of each spell, which runs short when scenes are sparse.
- The model's replay ends with its weather archive on 29 April; the scenes go on past that. Where the model still has snow on its last day, or the scenes still show snow at the last one judged, the true error is not known. If the other side went bare more than 7 days before, the zone-winter is counted as early or late by at least that much, and the median uses that least value, so it understates. Otherwise it is censored: counted here, not scored.
- The gate for this check is melt-out by aspect within about a week of the scenes, over at least 3 winters. An aspect is called within about a week when at least half of its compared zone-winters are within 7 days.

## Melt-out by aspect

| aspect | zone-winters | compared | within 7 days | median error, days | over 7 days early | over 7 days late | censored | no melt-out |
|---|---|---|---|---|---|---|---|---|
| N | 990 | 707 / 684 | 25% / 39% | -19 / -10 | 75% / 58% | 0% / 4% | 228 / 228 | 55 / 78 |
| NE | 990 | 858 / 836 | 20% / 35% | -22 / -13 | 79% / 62% | 1% / 3% | 81 / 79 | 51 / 75 |
| E | 1050 | 936 / 881 | 22% / 40% | -20 / -9 | 76% / 54% | 2% / 5% | 0 / 0 | 114 / 169 |
| SE | 1090 | 848 / 766 | 31% / 53% | -13 / -5 | 65% / 40% | 4% / 6% | 0 / 0 | 242 / 324 |
| S | 1010 | 740 / 639 | 44% / 57% | -8 / -3 | 52% / 36% | 4% / 8% | 0 / 0 | 270 / 371 |
| SW | 1060 | 805 / 727 | 40% / 54% | -10 / -4 | 56% / 39% | 3% / 7% | 0 / 0 | 255 / 333 |
| W | 1030 | 897 / 846 | 28% / 47% | -17 / -7 | 71% / 48% | 1% / 5% | 2 / 1 | 131 / 183 |
| NW | 1010 | 803 / 775 | 18% / 32% | -24 / -12 | 82% / 65% | 1% / 3% | 94 / 93 | 113 / 142 |
| all | 8230 | 6594 / 6154 | 28% / 44% | -16 / -8 | 70% / 51% | 2% / 5% | 405 / 401 | 1231 / 1675 |

Of the compared zone-winters, 52 / 24 are least values of the kind described above.
In 63 / 40 of the compared zone-winters the scenes' last snow fell after the model's record ended, on ground at least one scene had shown bare. Where that was a real melt-out the model had no weather for the new snow, and it is counted as early all the same.

By elevation band:

| band | zone-winters | compared | within 7 days | median error, days | over 7 days early | over 7 days late | censored | no melt-out |
|---|---|---|---|---|---|---|---|---|
| 6,600-7,500 ft | 1460 | 909 / 781 | 54% / 77% | -4 / 0 | 41% / 14% | 5% / 9% | 21 / 19 | 530 / 660 |
| 7,500-8,500 ft | 2140 | 1659 / 1501 | 38% / 59% | -10 / -3 | 59% / 33% | 4% / 8% | 82 / 82 | 399 / 557 |
| 8,500-9,500 ft | 2180 | 1857 / 1736 | 27% / 43% | -18 / -9 | 71% / 53% | 1% / 4% | 114 / 113 | 209 / 331 |
| 9,500-10,500 ft | 1500 | 1332 / 1305 | 15% / 25% | -31 / -18 | 85% / 72% | 0% / 3% | 94 / 93 | 74 / 102 |
| 10,500-11,500 ft | 950 | 837 / 831 | 6% / 20% | -38 / -20 | 94% / 78% | 0% / 2% | 94 / 94 | 19 / 25 |

By winter:

| winter | zone-winters | compared | within 7 days | median error, days | over 7 days early | over 7 days late | censored | no melt-out |
|---|---|---|---|---|---|---|---|---|
| 2016-17 | 823 | 746 / 702 | 30% / 36% | -18 / -10 | 68% / 59% | 2% / 5% | 11 / 9 | 66 / 112 |
| 2017-18 | 823 | 294 / 260 | 62% / 66% | -4 / -2.5 | 37% / 31% | 1% / 3% | 0 / 0 | 529 / 563 |
| 2018-19 | 823 | 770 / 764 | 19% / 40% | -20 / -11 | 81% / 58% | 0% / 2% | 45 / 44 | 8 / 15 |
| 2019-20 | 823 | 716 / 663 | 42% / 51% | -7 / -4 | 49% / 34% | 9% / 15% | 65 / 65 | 42 / 95 |
| 2020-21 | 823 | 662 / 553 | 30% / 45% | -14 / -9 | 69% / 52% | 1% / 2% | 0 / 0 | 161 / 270 |
| 2021-22 | 823 | 779 / 755 | 12% / 30% | -33 / -14 | 87% / 66% | 2% / 5% | 0 / 0 | 44 / 68 |
| 2022-23 | 823 | 599 / 597 | 13% / 46% | -20 / -9 | 86% / 53% | 1% / 2% | 224 / 223 | 0 / 3 |
| 2023-24 | 823 | 762 / 756 | 20% / 39% | -23 / -13 | 79% / 59% | 1% / 2% | 60 / 60 | 1 / 7 |
| 2024-25 | 823 | 672 / 626 | 34% / 51% | -15 / -3 | 63% / 43% | 3% / 6% | 0 / 0 | 151 / 197 |
| 2025-26 | 823 | 594 / 478 | 44% / 61% | -9 / -1 | 55% / 31% | 1% / 7% | 0 / 0 | 229 / 345 |

## Verdict by aspect

- N: early by a median of 19 days by the classification, early by a median of 10 days by the index.
- NE: early by a median of 22 days by the classification, early by a median of 13 days by the index.
- E: early by a median of 20 days by the classification, early by a median of 9 days by the index.
- SE: the two tests disagree. Classification: early by a median of 13 days. Index: within about a week.
- S: the two tests disagree. Classification: early by a median of 8 days. Index: within about a week.
- SW: the two tests disagree. Classification: early by a median of 10 days. Index: within about a week.
- W: early by a median of 17 days by the classification, early by a median of 7 days by the index.
- NW: early by a median of 24 days by the classification, early by a median of 12 days by the index.

By both tests, 0 of 8 aspects are within about a week.

## Snow on the day

For every scene that judged a zone on a day the model has: did the model have snow there too?

| aspect | zone-scenes judged | agree | model bare, scene snow | model snow, scene bare |
|---|---|---|---|---|
| N | 22734 / 22722 | 83% / 84% | 11% / 8% | 6% / 8% |
| NE | 30160 / 30147 | 79% / 81% | 17% / 13% | 4% / 6% |
| E | 36776 / 36767 | 72% / 80% | 27% / 18% | 1% / 2% |
| SE | 38803 / 38793 | 77% / 85% | 22% / 14% | 1% / 1% |
| S | 35399 / 35394 | 82% / 88% | 17% / 11% | 1% / 1% |
| SW | 37060 / 37054 | 79% / 85% | 20% / 13% | 1% / 1% |
| W | 31280 / 31272 | 73% / 80% | 25% / 17% | 2% / 2% |
| NW | 21999 / 21985 | 76% / 79% | 19% / 14% | 5% / 7% |

| month | zone-scenes judged | agree | model bare, scene snow | model snow, scene bare |
|---|---|---|---|---|
| November | 42001 / 42001 | 94% / 95% | 3% / 2% | 4% / 4% |
| December | 31432 / 31432 | 86% / 87% | 11% / 8% | 3% / 5% |
| January | 35094 / 35094 | 78% / 81% | 18% / 14% | 4% / 6% |
| February | 42745 / 42668 | 76% / 81% | 21% / 14% | 3% / 4% |
| March | 47922 / 47922 | 72% / 80% | 28% / 18% | 1% / 2% |
| April | 55017 / 55017 | 66% / 77% | 34% / 22% | 0% / 1% |

## Coverage

A zone-scene is one zone on one day with a scene. Judged means the scene saw enough of the zone to call it.

| winter | scenes | days with a scene | zone-scenes | judged |
|---|---|---|---|---|
| 2016-17 | 78 | 32 | 19886 | 67% / 67% |
| 2017-18 | 247 | 83 | 50840 | 50% / 50% |
| 2018-19 | 349 | 95 | 56722 | 56% / 56% |
| 2019-20 | 478 | 95 | 57545 | 73% / 73% |
| 2020-21 | 535 | 96 | 58368 | 77% / 77% |
| 2021-22 | 310 | 97 | 58331 | 77% / 77% |
| 2022-23 | 241 | 96 | 57938 | 66% / 66% |
| 2023-24 | 226 | 89 | 55187 | 76% / 76% |
| 2024-25 | 267 | 94 | 59732 | 67% / 67% |
| 2025-26 | 312 | 105 | 66635 | 72% / 72% |

Share of zone-scenes judged, by aspect and month:

| aspect | November | December | January | February | March | April | May | June |
|---|---|---|---|---|---|---|---|---|
| N | 39% / 39% | 18% / 18% | 21% / 21% | 59% / 59% | 68% / 68% | 82% / 82% | 79% / 79% | 81% / 81% |
| NE | 62% / 62% | 41% / 41% | 51% / 51% | 70% / 70% | 71% / 71% | 84% / 84% | 80% / 80% | 82% / 82% |
| E | 79% / 79% | 64% / 64% | 65% / 65% | 71% / 71% | 70% / 70% | 83% / 83% | 80% / 80% | 84% / 84% |
| SE | 83% / 83% | 66% / 66% | 65% / 65% | 71% / 70% | 69% / 69% | 83% / 83% | 81% / 81% | 84% / 84% |
| S | 82% / 82% | 65% / 65% | 65% / 65% | 70% / 70% | 68% / 68% | 82% / 82% | 80% / 80% | 85% / 85% |
| SW | 82% / 82% | 65% / 65% | 64% / 64% | 70% / 70% | 68% / 68% | 82% / 82% | 80% / 80% | 84% / 84% |
| W | 70% / 70% | 49% / 49% | 49% / 49% | 65% / 65% | 66% / 66% | 81% / 81% | 79% / 79% | 83% / 83% |
| NW | 40% / 40% | 20% / 20% | 17% / 17% | 49% / 49% | 63% / 63% | 79% / 79% | 78% / 78% | 81% / 81% |

## Sensitivity

The share of compared zone-winters within 7 days, as set and with one thing moved at a time: the water the model needs to count as snow-covered (model_swe_mm), the share of a zone's judged cells that must be snow (snow_frac), the shortest spell that counts on both sides (min_episode_days), and every snowy scene kept however briefly the snow was seen. An aspect is within about a week at 50% or more, so a cell that crosses 50% from one column to the next is a verdict that hangs on that choice.

| aspect | as set | model_swe_mm 5 | model_swe_mm 20 | snow_frac 0.3 | snow_frac 0.7 | min_episode_days 3 | min_episode_days 7 | short scene spells kept |
|---|---|---|---|---|---|---|---|---|
| N | 25% / 39% | 26% / 39% | 22% / 37% | 20% / 30% | 31% / 47% | 23% / 36% | 24% / 38% | 20% / 30% |
| NE | 20% / 35% | 22% / 37% | 18% / 33% | 13% / 25% | 26% / 43% | 22% / 33% | 18% / 32% | 18% / 31% |
| E | 22% / 40% | 24% / 43% | 17% / 38% | 16% / 33% | 30% / 50% | 27% / 43% | 17% / 34% | 22% / 40% |
| SE | 31% / 53% | 34% / 55% | 27% / 50% | 27% / 44% | 38% / 56% | 38% / 54% | 25% / 43% | 31% / 48% |
| S | 44% / 57% | 47% / 58% | 39% / 54% | 36% / 54% | 49% / 58% | 50% / 60% | 35% / 43% | 38% / 51% |
| SW | 40% / 54% | 43% / 55% | 36% / 52% | 35% / 52% | 46% / 54% | 45% / 56% | 33% / 43% | 36% / 48% |
| W | 28% / 47% | 30% / 49% | 25% / 42% | 20% / 39% | 35% / 54% | 31% / 49% | 24% / 40% | 26% / 43% |
| NW | 18% / 32% | 18% / 33% | 16% / 31% | 15% / 24% | 22% / 45% | 21% / 34% | 16% / 31% | 16% / 25% |

## The two snow tests

On the 370000 zone-scenes both tests judged, they give the same answer on 92%: snow on 127346 and bare on 211449. The classification alone shows snow on 28812, the index alone on 2393.

## Limits

- Snow under forest canopy reads as vegetation, so a forested zone can look bare while snow lies under the trees.
- The classification confuses bright cloud with snow, in both directions.
- Low winter sun leaves north faces in shadow for weeks. Those scenes do not judge the zone, the bracket widens, and no date is guessed. The coverage table shows how much is lost.
- A zone is judged as a whole. A slope that is half bare and half snow sits on the line and can fall either way from scene to scene.
- The model's error mixes how much snow HRRR put on the slope with how fast the model melted it. This check cannot tell them apart.
- The scenes say whether snow is there, not how deep it is or what state it is in.
