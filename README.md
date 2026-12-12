# snowrose training weather archive

**Experimental model input. Not validated against field observations. Not an avalanche forecast.**

What NOAA's HRRR model said, hour by hour, at a few summits and passes in three avalanche
forecast zones outside Southern California (Central Sierra Nevada, Eastern Sierra, Mount
Shasta), for the winters from 2016-17 on. The experimental danger model on the
[snowrose-avy](https://github.com/Londopy/snowrose/tree/snowrose-avy) branch learns from this
weather. The forecasters' published ratings it is set beside are not in this repository.

Hours HRRR had nothing for are filled by interpolation and marked with a lead of 0. The file
format is the "points" one in
[docs/data.md](https://github.com/Londopy/snowrose/blob/snowrose-avy/docs/data.md).

Weather: [NOAA HRRR](https://registry.opendata.aws/noaa-hrrr-pds/) from the AWS Open Data
program. NOAA does not endorse this project.
