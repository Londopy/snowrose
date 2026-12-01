# Ten-winter hindcast

> **Experimental model run. Not validated against field observations. Not an avalanche forecast.**

This replays the snowpack model over archived HRRR weather and sets its flags beside documented incidents.
It tests 7 avalanche incidents and 17 ice falls.
That is far too few to show the model is right, or wrong. Read the incidents one by one; treat the scores as a sketch.
No setting was fitted to these incidents, but two things were changed after the first results; both are described below. Model: socal_snowpack 204ff71372ec, socal_snow 0.1.0, params b92c093f9cfb, ingest d1b5e5bf9856.

## How to read this

- A day is a local day (UTC-8). The model flags a zone on a day when a problem index reaches 0.45, its own elevated line.
- An ice morning is a zone whose surface reads ice for at least 3 of the hours from 3:00 to 9:00, the hours around dawn.
- That rule was changed after the first results. It used to count the hours from 6:00 to 12:00, which east, south-east and south slopes could never meet: the model has them frozen all night and soft within an hour or two of sunrise. The change was made for that reason and not to move any incident, but the ice scores here are no longer from a rule fixed in advance.
- The model itself was changed once after the first results. It used to count a thaw as unbroken until the air fell below -1 C or new snow fell, and once a thaw had lasted a day it raised the wet index by half. That now needs 24 hours in a row of air above freezing. This is close to the model's daily version, which raises a day whose low stays above freezing; an hourly step cannot see the coming night. The fault was found while looking into why the first results flagged wet snow on 40% of peak-days, using replays of four of these winters. The new rule was chosen to match the daily version on simulated winters, and no incident was used. It removed 8% of the wet flags and changed no hit or miss.
- An incident is a hit when any steep terrain on its peak is flagged within 1 day of its date (more if the date is uncertain). An incident with no named peak is matched on every peak of its area, which is easier to hit. Where sources give an aspect or elevation, the report also says whether the flag was there.
- The storm baseline flags a peak and band when 30 mm of snow water (about 12 inches of snow) falls within 2 days, that day and the next 2. It flags every aspect, so it cannot miss on aspect.
- A method that flags often hits often, whatever it knows. So each incident's check is repeated, on the same peaks and with the same window, on every date of the ten winters that had snow on those peaks (at least 20 mm of water somewhere on them, the least the model raises a concern on). Expected by chance is the hits that dates picked at random from those would score. Skill is hits minus expected, per incident; flagging at random earns zero, however often it flags.
- An avalanche nobody reported makes a flag on its date look like luck, so expected by chance is somewhat overstated for both methods.

## Incidents

### 2017-01-26-baldy-bowl

2017-01-26, baldy. Hikers near the top of Baldy Bowl were carried down by an avalanche around midday and came to rest at about 9,000 ft; two or three were injured. No source says what set it off. The bowl's aspect is from the map, not the sources.

- Source: <https://local.nixle.com/alert/5836017/>
- Source: <https://www.nbclosangeles.com/news/avalanche-mount-baldy-devils-punchbowl-snow-rescue/21906/>
- Source: <https://patch.com/california/glendora/mount-baldy-bowl-avalanche-one-hiker-missing>
- Source: <https://www.cbsnews.com/losangeles/news/hiker-injured-in-reported-avalanche-on-mt-baldy/>
- Model: **hit, on the stated aspect and elevation**. On a date picked at random with snow there, the same check is a hit 77% of the time.
- Storm baseline: hit, on the stated aspect and elevation. On a date picked at random with snow there, the same check is a hit 25% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, highest index | 1.20 | 1.20 | 0.67 | 0.67 | 0.73 |
| baseline flag | yes | yes | yes | no | no |

### 2020-04-24-san-jacinto-north-face

2020-04-24, san_jacinto. Two people on the Snow Creek route on San Jacinto's north face were struck by large loose wet avalanches in the afternoon and airlifted unhurt. They were at about 7,000 ft, below the terrain the model covers; the slides came down the face above them.

- Source: <https://rmru.org/2020-020/>
- Model: **hit, on the stated aspect**. On a date picked at random with snow there, the same check is a hit 76% of the time.
- Storm baseline: miss. On a date picked at random with snow there, the same check is a hit 21% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, highest index | 0.60 | 0.60 | 0.60 | 0.60 | 0.60 |
| baseline flag | no | no | no | no | no |

### 2021-03-13-baldy-bowl

2021-03-13, baldy. A hiker off-trail in Baldy Bowl at about 8,500 ft was caught in an avalanche on Saturday morning; six hikers were rescued. One report describes a human-triggered wind slab that stepped down to a dry loose slide. The bowl's aspect is from the map, not the sources.

- Source: <https://nixle.us/CLF9S>
- Source: <https://www.cbsnews.com/losangeles/news/6-hikers-including-1-injured-avalanche-rescued-mt-baldy>
- Source: <https://snowbrains.com/hikers-caught-avalanche-mount-baldy-california/>
- Model: **hit, on the stated aspect and elevation**. On a date picked at random with snow there, the same check is a hit 77% of the time.
- Storm baseline: hit, on the stated aspect and elevation. On a date picked at random with snow there, the same check is a hit 25% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, highest index | 0.79 | 0.70 | 0.44 | 0.62 | 0.49 |
| baseline flag | yes | yes | yes | no | no |

### 2023-02-26-san-jacinto-north-face

2023-02-26, san_jacinto. A natural avalanche down San Jacinto's north face, photographed from Interstate 10 on a Sunday morning during a weekend of blizzard warnings. Nobody is believed to have been on the slope.

- Source: <https://ca.news.yahoo.com/photo-shows-rare-avalanche-southern-144150201.html>
- Source: <https://abc7.com/post/avalanche-san-jacinto-mountains-video-captured/12904319/>
- Model: **hit, on the stated aspect**. On a date picked at random with snow there, the same check is a hit 76% of the time.
- Storm baseline: hit, on the stated aspect. On a date picked at random with snow there, the same check is a hit 21% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, highest index | 1.20 | 1.20 | 1.20 | 0.83 | 0.67 |
| baseline flag | yes | yes | yes | yes | yes |

### 2023-03-01-baldy-road-movie-slope

2023-03-01, baldy. Avalanches in the Movie Slope area below the ski area parking lot blocked Mt. Baldy Road after a storm that left several feet of new snow. The road is below the lowest elevation the model covers, so this is checked against the whole area.

- Source: <https://www.nbclosangeles.com/news/local/avalanches-reported-on-mount-baldy-after-cold-storm-drops-several-feet-of-snow/3105443/>
- Source: <https://laist.com/news/climate-environment/mount-baldy-road-remains-closed-due-to-avalanches>
- Model: **hit (area level)**. On a date picked at random with snow there, the same check is a hit 86% of the time.
- Storm baseline: hit (area level). On a date picked at random with snow there, the same check is a hit 27% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, highest index | 1.20 | 1.20 | 1.20 | 1.20 | 1.03 |
| baseline flag | yes | yes | yes | yes | yes |

### 2023-03-02-baldy-road-bowling-alley

2023-03-02, baldy. At about 5:30 a.m. the next day another avalanche covered the Bowling Alley section of Mt. Baldy Road. Also below the lowest elevation the model covers, and checked against the whole area.

- Source: <https://laist.com/news/climate-environment/mount-baldy-road-remains-closed-due-to-avalanches>
- Model: **hit (area level)**. On a date picked at random with snow there, the same check is a hit 86% of the time.
- Storm baseline: hit (area level). On a date picked at random with snow there, the same check is a hit 27% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, highest index | 1.20 | 1.20 | 1.20 | 1.03 | 0.84 |
| baseline flag | yes | yes | yes | yes | yes |

### 2024-02-06-baldy-area-avalanche-reports

2024-02-06, give or take 2 days, baldy. During a record-setting storm the sheriff's office received about a dozen reports of avalanches in the Mt. Baldy area between Monday 5 and Thursday 8 February. None is dated or placed singly.

- Source: <https://laist.com/news/missing-hiker-mt-baldy-record-setting-storm>
- Model: **hit (area level)**. On a date picked at random with snow there, the same check is a hit 92% of the time.
- Storm baseline: hit (area level). On a date picked at random with snow there, the same check is a hit 37% of the time.

| day | -3 | -2 | -1 | the day | +1 | +2 | +3 |
|---|---|---|---|---|---|---|---|
| model, highest index | 1.10 | 1.20 | 1.20 | 1.20 | 1.20 | 1.20 | 1.20 |
| baseline flag | yes | yes | yes | yes | yes | yes | yes |

### 2017-02-04-islip-saddle

2017-02-04, islip. Hikers slid down a long, steep, icy slope at an ice chute near Islip Saddle, at about 7,000 ft; one man died and four people were hurt. One sheriff's statement calls it an apparent avalanche; the other reports describe falls on ice.

- Source: <https://www.cbsnews.com/amp/losangeles/news/1-hiker-dead-several-hurt-in-falls-in-angeles-national-forest>
- Source: <https://www.cbsnews.com/amp/news/angeles-national-forest-hikers-rescued-after-deadly-mountain-ice-disaster>
- Model: **hit, on the stated elevation**. On a date picked at random with snow there, the same check is a hit 77% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, ice morning | no | no | yes | yes | no |

### 2017-02-04-devils-backbone

2017-02-04, give or take 1 day, harwood. A hiker missing since Saturday was found dead four days later, having apparently fallen from the Devil's Backbone to the Lytle Creek side; the ridge was slick with ice and snow. Nobody saw the fall, so its day is not certain. The Backbone runs along Mt. Harwood, which is why it is placed there.

- Source: <https://www.nbclosangeles.com/news/body-found-on-mount-baldy-after-apparent-hiking-fall/30394/>
- Model: **hit (peak level)**. On a date picked at random with snow there, the same check is a hit 92% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, ice morning | yes | yes | yes | yes | no |

### 2018-03-25-high-creek-trail

2018-03-25, san_gorgonio. A hiker on the High Creek Trail on San Gorgonio lost his footing in the late afternoon and fell about 100 ft down a steep, ice-covered slope at about 9,500 ft; he was hoisted out injured.

- Source: <https://local.nixle.com/alert/6479973/>
- Model: **hit, on the stated elevation**. On a date picked at random with snow there, the same check is a hit 82% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, ice morning | no | no | yes | no | no |

### 2019-01-21-san-gorgonio-7800

2019-01-21, gorgonio. A hiker slid about 150 ft on a trail covered with snow and ice at the 7,800 ft level on San Gorgonio in the afternoon and was hoisted out injured. The report does not name the trail.

- Source: <https://nixle.us/APK8N>
- Model: **hit, on the stated elevation**. On a date picked at random with snow there, the same check is a hit 88% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, ice morning | yes | yes | yes | yes | yes |

### 2019-01-22-baden-powell

2019-01-22, baden_powell. A solo hiker descending Mt. Baden-Powell slid down a steep, icy slope into trees about a mile below the summit and was airlifted. Known from his own account.

- Source: <https://socialhiker.net/?p=38275>
- Model: **hit (peak level)**. On a date picked at random with snow there, the same check is a hit 82% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, ice morning | yes | yes | yes | yes | yes |

### 2019-01-26-south-fork-trail

2019-01-26, gorgonio. A man slid down an ice chute on the South Fork Trail near Jenks Lake in the afternoon and was found dead that night.

- Source: <https://nixle.us/APYDQ>
- Model: **hit (area level)**. On a date picked at random with snow there, the same check is a hit 88% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, ice morning | yes | yes | yes | yes | yes |

### 2019-02-17-baden-powell

2019-02-17, baden_powell. A woman slipped about 150 ft near the summit of Mt. Baden-Powell and was found toward the bottom of an icy slope; she was rescued by helicopter.

- Source: <https://www.nbclosangeles.com/news/watch-rescuers-save-woman-after-150-foot-plummet/6576/>
- Model: **miss**. On a date picked at random with snow there, the same check is a hit 82% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, ice morning | no | no | no | no | no |

### 2019-12-14-mt-baldy-searcher

2019-12-14, baldy. A search-and-rescue volunteer looking for a missing hiker on Mt. Baldy became separated from his partner on Saturday afternoon and was found dead on ice and snow, believed to have fallen. The report does not say where on the mountain.

- Source: <https://www.cbsnews.com/news/missing-hiker-tim-staples-beloved-community-member-dies-missing-hiker-california-2019-12-15>
- Model: **hit (area level)**. On a date picked at random with snow there, the same check is a hit 89% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, ice morning | yes | yes | yes | yes | yes |

### 2021-12-16-icehouse-canyon

2021-12-16, cucamonga. A hiker slid more than 100 ft down an ice chute in Icehouse Canyon, the first of four such rescues there in a week.

- Source: <https://cbsnews.com/losangeles/news/helicopter-crews-rescue-4-hikers-1-week-treacherous-ice-house-canyon>
- Model: **miss**. On a date picked at random with snow there, the same check is a hit 85% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, ice morning | no | no | no | no | no |

### 2021-12-18-icehouse-canyon

2021-12-18, cucamonga. A hiker fell about 100 ft in icy conditions in Icehouse Canyon, the second rescue of that week.

- Source: <https://cbsnews.com/losangeles/news/helicopter-crews-rescue-4-hikers-1-week-treacherous-ice-house-canyon>
- Model: **hit (area level)**. On a date picked at random with snow there, the same check is a hit 85% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, ice morning | no | no | no | yes | yes |

### 2021-12-19-icehouse-canyon

2021-12-19, cucamonga. A hiker slipped on ice near Icehouse Saddle and slid about 300 yards, the third rescue of that week.

- Source: <https://cbsnews.com/losangeles/news/helicopter-crews-rescue-4-hikers-1-week-treacherous-ice-house-canyon>
- Source: <https://www.cbsnews.com/losangeles/news/authorities-rescue-hiker-who-fell-over-300-yards-down-ice-house-canyon/>
- Model: **hit (area level)**. On a date picked at random with snow there, the same check is a hit 85% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, ice morning | no | no | yes | yes | yes |

### 2021-12-21-icehouse-saddle

2021-12-21, cucamonga. A hiker slid about 150 ft on a thick patch of ice on Icehouse Saddle and was hoisted from about 7,600 ft, the fourth rescue of that week.

- Source: <https://cbsnews.com/losangeles/news/helicopter-crews-rescue-4-hikers-1-week-treacherous-ice-house-canyon>
- Model: **hit, on the stated elevation**. On a date picked at random with snow there, the same check is a hit 85% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, ice morning | yes | yes | yes | yes | no |

### 2022-01-23-cucamonga-saddle

2022-01-23, cucamonga. A hiker on the way to Cucamonga Peak fell or slid about 20 ft on steep, icy terrain at Cucamonga Saddle around midday and was hoisted out.

- Source: <https://nixle.us/DDA5X>
- Model: **hit (peak level)**. On a date picked at random with snow there, the same check is a hit 81% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, ice morning | yes | yes | yes | yes | yes |

### 2022-01-27-skyline-trail

2022-01-27, san_jacinto. A state park ranger on a rescue on the Skyline Trail on San Jacinto slipped on ice in the evening and fell about 100 ft, just below 8,000 ft.

- Source: <https://www.yahoo.com/news/chopper-comes-aid-state-park-163938845.html>
- Model: **hit, on the stated elevation**. On a date picked at random with snow there, the same check is a hit 87% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, ice morning | yes | yes | yes | yes | yes |

### 2022-12-17-mt-baldy

2022-12-17, baldy. Two hikers slid about 20 ft on steep, icy terrain on Mt. Baldy on a Saturday morning; four hikers and their dogs were hoisted out. The reports do not say where on the mountain.

- Source: <https://www.ibtimes.com/hikers-dogs-stuck-mt-baldys-steep-icy-terrain-california-rescued-choppers-3648772>
- Source: <https://cbsnews.com/losangeles/news/rescue-crews-save-four-hikers-their-dogs-after-getting-trapped-in-icy-terrain-of-mt-baldy>
- Model: **hit (area level)**. On a date picked at random with snow there, the same check is a hit 89% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, ice morning | yes | yes | yes | yes | yes |

### 2022-12-24-cucamonga-peak

2022-12-24, cucamonga. A hiker descending Cucamonga Peak on Christmas Eve slipped on ice and fell about 200 ft; he was rescued.

- Source: <https://www.cbsnews.com/losangeles/news/hiker-recovering-after-200-foot-fall-while-hiking-near-cucamonga-peak>
- Model: **hit (peak level)**. On a date picked at random with snow there, the same check is a hit 81% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, ice morning | yes | yes | yes | yes | no |

### 2023-01-08-baldy-bowl

2023-01-08, baldy. A hiker slid 500 to 700 ft down the steep, icy Baldy Bowl on a Sunday and died. The sheriff said it was the second such slide on ice on Mt. Baldy in two weeks; the earlier one could not be traced. The bowl's aspect is from the map, not the sources.

- Source: <https://www.pressdemocrat.com/2023/01/13/hiker-dies-after-700-foot-slide-down-icy-southern-california-mountain/>
- Source: <https://abc7.com/post/mount-baldy-hiking-deaths-safety/12699102/>
- Model: **miss**. On a date picked at random with snow there, the same check is a hit 81% of the time.

| day | -2 | -1 | the day | +1 | +2 |
|---|---|---|---|---|---|
| model, ice morning | no | no | no | no | no |

## Misses

- 2019-02-17-baden-powell (2019-02-17): A woman slipped about 150 ft near the summit of Mt. Baden-Powell and was found toward the bottom of an icy slope; she was rescued by helicopter.
- 2021-12-16-icehouse-canyon (2021-12-16): A hiker slid more than 100 ft down an ice chute in Icehouse Canyon, the first of four such rescues there in a week.
- 2023-01-08-baldy-bowl (2023-01-08): A hiker slid 500 to 700 ft down the steep, icy Baldy Bowl on a Sunday and died. The sheriff said it was the second such slide on ice on Mt. Baldy in two weeks; the earlier one could not be traced. The bowl's aspect is from the map, not the sources.

## Quiet winters against snowy ones

Flagged peak-days per winter, driest first. Snowfall is the mean over areas at 8,500-9,500 ft, in mm of water.

| winter | snowfall | peak-days | model, any avalanche concern | storm baseline | model, ice mornings |
|---|---|---|---|---|---|
| 2017-18 | 143 | 6120 | 974 | 223 | 1653 |
| 2020-21 | 255 | 6120 | 1794 | 578 | 2949 |
| 2024-25 | 282 | 6120 | 1372 | 375 | 1705 |
| 2021-22 | 427 | 6120 | 2489 | 549 | 3073 |
| 2025-26 | 450 | 6120 | 3111 | 719 | 3321 |
| 2023-24 | 524 | 6154 | 2411 | 692 | 2926 |
| 2016-17 | 586 | 6120 | 3463 | 867 | 2980 |
| 2019-20 | 587 | 6154 | 3386 | 1057 | 3488 |
| 2018-19 | 607 | 6120 | 3222 | 1052 | 3127 |
| 2022-23 | 1018 | 6120 | 3178 | 1547 | 3628 |

## Skill against the baseline

| concern | incidents | model hits | model, expected by chance | model skill | baseline hits | baseline, expected by chance | baseline skill | verdict |
|---|---|---|---|---|---|---|---|---|
| any | 7 | 7 | 5.7 | +0.19 | 6 | 1.8 | +0.59 | behind the baseline, on only 7 incidents, too few to rely on |
| storm | 0 | 0 | no data | no data | - | - | - | no events of this type |
| wind | 1 | 0 | 0.2 | -0.22 | - | - | - | no baseline to compare, on only 1 incident, too few to rely on |
| wet | 1 | 1 | 0.7 | +0.27 | - | - | - | no baseline to compare, on only 1 incident, too few to rely on |
| persistent | 0 | 0 | no data | no data | - | - | - | no events of this type |
| ice | 17 | 14 | 14.4 | -0.02 | - | - | - | no baseline to compare |

The same with every winter date counted, snow or not, which is kinder to both methods:

| concern | incidents | model hits | model, expected by chance | model skill | baseline hits | baseline, expected by chance | baseline skill | verdict |
|---|---|---|---|---|---|---|---|---|
| any | 7 | 7 | 4.4 | +0.37 | 6 | 1.4 | +0.65 | behind the baseline, on only 7 incidents, too few to rely on |
| storm | 0 | 0 | no data | no data | - | - | - | no events of this type |
| wind | 1 | 0 | 0.2 | -0.17 | - | - | - | no baseline to compare, on only 1 incident, too few to rely on |
| wet | 1 | 1 | 0.5 | +0.47 | - | - | - | no baseline to compare, on only 1 incident, too few to rely on |
| persistent | 0 | 0 | no data | no data | - | - | - | no events of this type |
| ice | 17 | 14 | 11.3 | +0.16 | - | - | - | no baseline to compare |

## Coverage

| winter | hours archived | of | filled by interpolation | problems |
|---|---|---|---|---|
| 2016-17 | 30408 | 30408 | 0 | - |
| 2017-18 | 30408 | 30408 | 0 | - |
| 2018-19 | 30408 | 30408 | 0 | - |
| 2019-20 | 30576 | 30576 | 0 | - |
| 2020-21 | 30408 | 30408 | 0 | - |
| 2021-22 | 30408 | 30408 | 0 | - |
| 2022-23 | 30408 | 30408 | 0 | - |
| 2023-24 | 30576 | 30576 | 0 | - |
| 2024-25 | 30408 | 30408 | 0 | - |
| 2025-26 | 30408 | 30408 | 0 | - |

## Not tested

- 2005-02-baldy-bowl-slab (2005-02-26): before November 2016, when usable HRRR weather starts. A large slab avalanche in Baldy Bowl in February 2005, known from a photo dated 26 February; the day it released is not recorded.
- 2008-01-25-mountain-high (2008-01-25): before November 2016, when usable HRRR weather starts. Fatal avalanches in Sawmill Canyon and Government Canyon outside the Mountain High ski area, after a cold storm on a hard melt-freeze crust.
- 2017-03-11-devils-backbone (2017-03-11): no source says the surface was ice or hard snow; one says the snow was starting to melt. A hiker fell about 300 ft from the Devil's Backbone on a Saturday morning and died; a second hiker was injured.
- 2022-01-30-tahquitz-south-ridge (2022-01-30): Tahquitz Peak is not one of the modelled peaks. A hiker fell to his death on the South Ridge Trail near Tahquitz Peak on a Sunday afternoon; officials said snow and ice played a role.
- 2025-12-29-devils-backbone (2025-12-29): no source reports ice or hard snow where they fell that day; the reports give high wind and a storm the week before. A 19-year-old fell about 500 ft from the Devil's Backbone late in the morning, and two more hikers were found dead nearby; investigators believe they fell the same day.
- The So Cal Snow Avalanche Center's observation record was not used. It is the fullest record of avalanches in these ranges, and their content is not ours to harvest. The incidents here come from news reports and public trip reports.
- The model cannot see cornices, gully cross-loading, rockfall, or a weak layer it failed to form. A hit does not mean it understood why a slope failed.
