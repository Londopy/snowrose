const POINTS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];

export const inches = (mm) => mm / 25.4;
// new snow is shown at a fixed ten to one; the files hold water
export const inchesOfSnow = (mmWater) => (mmWater / 25.4) * 10;
export const feet = (m) => m / 0.3048;
export const fahrenheit = (c) => (c * 9) / 5 + 32;
export const mph = (ms) => ms * 2.236936;
export const compass = (deg) => POINTS[Math.round(deg / 45) % 8];
