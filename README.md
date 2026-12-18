# Pala Alert
(Pala means frost in Hindi.)
Frost early-warning for small farmers in India.

## The problem
One clear, cold night can damage a standing crop. Generic forecasts don't say
which field is at risk, how sensitive the crop is at its growth stage, or what
to do first. (As my father is also a farmer so i have some idea about how different temperature can affect the growth of a crop.)

## What it does
- Reads the night forecast for each field (Open-Meteo)
- Estimates frost risk for the crop and growth stage, adjusted for clear, calm
  nights and low-lying fields
- Picks which fields to protect first, given the labour available tonight
  (0/1 knapsack)
- Sends a Hindi voice and text alert on Telegram

## Assumptions and limitations
- Crop temperature thresholds are starter values, to be validated with
  farmers and the local Krishi Vigyan Kendra (KVK).
- Forecasts can be wrong. This is guidance, not agronomic advice.

## AI tools used
Claude 

## Credits
Weather data by Open-Meteo.