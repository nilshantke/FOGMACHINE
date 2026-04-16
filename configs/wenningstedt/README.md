# Wenningstedt Scenario

How the scene graph was generated:

```
latitude = 54.9358166
longitude = 8.3212747
distance_m = 2000
tags = {'building': ["yes","residential", "university","house", "detached", "apartments", "semidetached_house", "terrace","industrial", "commercial","school","retail"],'amenity': ["restaurant", "cafe", "bar", "pub", "fast_food"]}
walk_node_frequency_m = 20  # Frequency of walk nodes in meters
observation_radius = 20  # Observation radius from config
```

## Task generation

### Food deliveries

From Lieferando Reports 2021–2024 & secondary sources ([food-monitor.de](https://www.food-monitor.de/2021/12/der-lieferando-report-2021-die-deutschen-bestell-trends/), [zeitjung.de](https://www.zeitjung.de/essen-bestellen-trends-deutschland-2021-lieferando-studie/3/)):
- morning: 5 %
- noon (12:00-14:00): 13 %
- afternoon (15:00-17:00): 26 %
- 18:00-21:00: 51 %
- night (after 22:00): 5 %

assume that a span of 12:00-14:00 also includes the time from 14:01-14:59

--> assume that this only holds for private households. For business, assume a peak in the noon/afternoon, but not in the evening

How many food deliveries in Germany?
[statista.com](https://de.statista.com/statistik/daten/studie/1538437/umfrage/nutzung-von-lieferservices-nach-haeufigkeit-und-alter/)
- daily: 1 %
- multiple times weekly (assume average of 2.75/week): 3 %
- once per week: 9 %
- at least once per month (assume average of 2/month): 18 %
- less than monthly (assume 4/year): 33 %
- never: 34 %

summed up: 1×0,01+2,75÷7×0,03+1÷7×0,09+2×12÷365,25×0,18+4÷365,25×0,33 = **5%**

average household size: 1.95 [destatis.de](https://www.destatis.de/EN/Themes/Society-Environment/Population/Households-Families/Tables/projection-household.html)

households per building:
- 19.6m buildings [statista.com](https://de.statista.com/statistik/daten/studie/70094/umfrage/wohngebaeude-bestand-in-deutschland-seit-1994/)
- 41m households [destatis.de](https://www.destatis.de/DE/Themen/Gesellschaft-Umwelt/Bevoelkerung/Haushalte-Familien/Tabellen/1-1-privathaushalte-haushaltsmitglieder.html)
- --> 2.09 households/building

main share are private households
-> estimate 85 % private households, 15 % commercial/offices

OSM building data [openstreetmap.org](https://taginfo.openstreetmap.org/keys/building#values): 14.9 % private households, 1 % commercial buildings (most are not labeled, but this will help to determine the shares)

likelihood of food delivery per day for private household building: 0.05×1.95×2.09 = **0.203775**

for commercial/offices (align both market share and building type share):
0.203775×15/85×14.9/1 = **0.535808382**

### Parcel deliveries

(use same calculations as above)

private households: 103 parcels per year [pitneybowes.com](https://www.pitneybowes.com/de/newsroom/pressemitteilungen/2023-parcel-shipping-index.html)

likelihood of parcel delivery per day for private building: 103/365.25×2.09 = **0.589377139 per day**
-> in average 0.0246 per hour

-->> Assume 50 % synchronous and 50 % asynchronous (peaks in morning, noon, evening)

estimate share of B2C to 65 % (60 %: [hinte-messe.de](https://lastmilecitylogistics.hinte-messe.de/die-paketbranche-in-der-konjunkturflaute-kep-studie-2025/), 70 %: [dvz.de](https://www.dvz.de/unternehmen/kep/detail/news/paketmarkt-trotz-preisdruck-stabil.html))

for commercial/offices (align both market share and building type share):
0.589377139×35/65×14.9/1 = **4.728618123 per day**
-> in average 0.197 per hour

-->> Assume 50 % synchronous and 50 % asynchronous (uniformly distributed during office times, with ramp)
