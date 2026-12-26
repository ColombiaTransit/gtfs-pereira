# GTFS Pereira

GTFS feed for public transport in Pereira, Dosquebradas and La Virginia in Risaralda, Colombia: Megabús with its feeders, the Megacable and the city buses (*transporte público colectivo*).

**Download:** https://github.com/ColombiaTransit/gtfs-pereira/releases/latest/download/gtfs-pereira.zip

This feed is unofficial. Megabús is shown as it runs now, after the earthquake of 10 August 2026. The city buses follow the itineraries and headways authorised by the AMCO. All passing times are estimates. The [release notes](https://github.com/ColombiaTransit/gtfs-pereira/releases/latest) list all routes and assumptions.

## Sources

- **Busae**, the passenger information system of Megabús: stops of Megabús, the feeders and the Megacable. Used with permission.
- **Área Metropolitana Centro Occidente (AMCO):** itineraries and headways of the city buses, from resolutions of 2021 to 2025.
- **OpenStreetMap:** streets, crossings and place names. © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright).

## Building and releasing

```sh
pip install 'holidays>=0.60,<1'
python scripts/build_gtfs.py
```

This writes `build/gtfs-pereira.zip` from the tables in `data/`. The calendar covers three months from the build date; use `--start` for another date. [PROVENANCE.md](data/PROVENANCE.md) describes every table and how it was made.

*Build and validate GTFS* does the same with tests and the MobilityData validator. *Release GTFS* publishes the feed when the data or scripts change on `main`, and every month to extend the calendar. The download address stays the same.

## Research

- [Itineraries of the city buses](research/amco_itineraries.csv), read from the resolutions
- [Headways of the city buses](research/amco_headways.csv), with the resolution
- [Count of the Megabús buses](research/megabus_counts.csv) on 23 December 2026, with the headways made from it

- [GTFS-Realtime source assessment](research/busae-realtime-2026-12-26.md), bounded Busae live probe and static identifier audit

- [GTFS-RT research conclusion and VehiclePositions prototype](research/busae-realtime-conclusion-2026-12-26.md), complete Busae source catalogue, GPS and RSS validation

The full research of December 2026 is in the [history](https://github.com/ColombiaTransit/gtfs-pereira/tree/b6b6954).

## Next steps

- Put Ruta 2 and the normal Ruta 3 back when Megabús reopens them.
- Count the buses of Megabús again on a normal working day, a Saturday and a Sunday, and find the headways of Ruta 1 and Ruta 3.
- Find the detours of the city buses in the centre.
- Find El Gurrio, Río Barbas and La Suecia on the map, and the outward times to San Marino and La Bodega.
