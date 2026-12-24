# Where the data comes from

Made on 23 December 2026 from:

- **Busae**, the passenger information system of Megabús, read on 23 December 2026: routes, stops in order, coordinates and rough lines of Megabús, the feeders and the Megacable. Used with permission.
- **AMCO resolutions:** itineraries and headways of the city buses. The latest one per route counts: 159 of 2021, 227 and 2209 of 2022, 179, 227, 266 and 451 of 2024 and 560 of 2025. They are scans, read with OCR. The result is in [amco_itineraries.csv](../research/amco_itineraries.csv) and [amco_headways.csv](../research/amco_headways.csv).
- **AMCO stop inventory of 2021:** coordinates of stops, without names or direction.
- **Municipal map of 2016** (POT Pereira): old lines of the city buses, used to choose between streets with the same name.
- **OpenStreetMap:** streets, driving directions, crossings and place names.

| File | Contents |
|---|---|
| `agencies.csv` | Companies |
| `routes.csv` | Routes. `kind` is `trunk`, `feeder`, `cable` or `tpc` (city bus). `source` names the resolution |
| `stops.csv` | Stops. `source` is `busae`, `amco`, `osm` or `estimated`. An ID with `b` and a number is the stop number of Busae |
| `patterns.csv` | Stop order, with the distance along the line in metres, the run time in seconds and the headsign |
| `shapes.csv` | Route lines |
| `service.csv` | Service hours and headway per day type |
| `variants.csv` | Variants of the city bus routes, with their end points and the resolution |
| `departures.csv` | Fixed departure times of the variants |
| `headway_note.md` | Text about the headways for the release notes |

## How it was made

- **Lines of Megabús and the feeders:** the shortest legal way along the streets of OpenStreetMap through the stops of Busae, close to the line of Busae. The two halves of a feeder were joined to one loop.
- **Stops of Busae left out or moved in the order:** in C18, C24, C27 and D6 a few stops were in the wrong order, or belonged to the other direction. They forced a detour of 1 to 5 kilometres.
- **Lines of the city buses:** the shortest legal way that uses the streets and passes the places of the resolution in that order. Names that are not on the map were skipped. On average about 80 per cent is in the same street as the map of 2016. The largest differences are in the routes that got a new itinerary since then, such as 17, 25 and 28.
- **Route 27:** the streets in the far north-west of La Virginia are not in OpenStreetMap. The route turns before them.
- **El Estanquillo:** routes 3 and 13 start here. The resolutions call it the Variante La Romelia - El Pollo, at the logistics centre.
- **Variants of the city buses:** drawn in the same way as the main itinerary. Where the resolution gives departures from both ends, the loop was cut at the far end into `-ida` and `-regreso`. Places that OpenStreetMap does not have were left out.
- **Stops of the city buses:** first the feeder stops in the same street and direction, then the stops of OpenStreetMap and the AMCO inventory on the right-hand side. The remaining gaps got an estimated stop just before a crossing, about every 360 metres in the city and 800 to 1,000 metres outside. Routes in the same street share their stops.
- **Same stop in two feeders:** stops within 14 metres and in the same direction were joined.
- **Names of stops:** from Busae, with abbreviations written out. Codes such as *A-PARADA 26* were replaced by the street and the nearest crossing or place.
- **Route numbers of the feeders:** C4 to C28 start in Cuba and D4 to D17 in Dosquebradas, as in OpenStreetMap. Busae shows them as RT4 and so on in both places.
- **Megacable:** four stations in a straight line, 15 km/h.
- **Headways of Megabús:** see `headway_note.md` and [megabus_counts.csv](../research/megabus_counts.csv). A round trip is a bus that starts again at the beginning of its route. For short routes a bus can turn between two readings. There the number of moving buses divided by the length of the round trip was used when it gave more trips. The number of trips between 10:30 and 19:30 gives the headway of the daytime. The other bands follow from the total number of buses, without those of C28, which are mostly parked: 2.0 times the daytime at 05:00-06:00, 2.2 times at 06:00-08:30 and 0.65 times after 19:30.
