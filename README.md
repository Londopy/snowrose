# socal-snow hindcast archive

**Experimental model input. Not validated against field observations. Not an avalanche forecast.**

What NOAA's HRRR model said at each of 34 Southern California peaks, hour by hour, for the
winters from 2016-17 on. [socal-snow](https://github.com/Londopy/socal-snow) replays its
snowpack model over these files to check it against documented incidents. Hours HRRR had
nothing for are filled by interpolation and marked with a lead of 0.

The file format is described in
[docs/data.md](https://github.com/Londopy/socal-snow/blob/main/docs/data.md) under "points".
