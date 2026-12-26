# Smart Campus Issue Dataset — Labeling & Quality Rubric

This document defines the visual quality rules, category definitions, and severity criteria used to audit the existing dataset and label newly collected openly licensed photographs for `ml_service/`.

## Exact Class Labels
- **Categories (7):** `Electrical`, `Network`, `Water & Plumbing`, `Cleanliness`, `Infrastructure`, `Furniture & Equipment`, `Safety & Security`
- **Severities (3):** `Low`, `Medium`, `High`

## Image Quality & Inclusion Rules
- Must be a **real photograph** (no clip-art icons, vector graphics, promotional banners, edited X overlays, or phone/tablet screenshots).
- Must have **no stock watermarks** (e.g., Shutterstock, Alamy, Getty, iStock).
- The issue described in `text` must be **visibly supported by the photograph**. Avoid non-visual claims like "making loud noise", "flickering frequently", or "not rotating" unless physical damage or malfunction is visibly shown.
- Record `source_url`, `license`, and `author` for every newly collected photo in `ml_service/dataset_sources.csv`.
- Check exact SHA-256 and perceptual hashes (`aHash`) to prevent duplicate or near-duplicate images from entering the dataset or leaking across train/val/test splits.

## Category Definitions
| Category | Visual Examples Included |
| :--- | :--- |
| **Electrical** | Damaged/open wall sockets, broken switchboards, exposed/dangling wires, sparking outlets, burnt/overheating electrical panels, damaged circuit breakers, loose/hanging light fixtures, broken lamps/bulbs. |
| **Network** | Tangled/unplugged/damaged ethernet/RJ45 cables, messy server/patch racks, damaged LAN wall jacks, open telecom/network junction boxes, exposed fiber cables, damaged routers/access points, wireless AP hardware faults. |
| **Water & Plumbing** | Leaking/burst pipes, spraying or dripping water taps, broken wash basins/sinks, leaking under-sink traps, clogged/blocked drains, stagnant water from drainage, overflowing water tanks, water-damaged/damp leaking walls or ceilings. |
| **Cleanliness** | Littered floors/corridors, overflowing dustbins/trash cans, dumped garbage piles, scattered food waste, dirty/stained/unsanitary washrooms, graffiti/spills/debris/trash in walkways or green areas. |
| **Infrastructure** | Potholes, damaged roads, cracked/heaved pavement or sidewalks, wall or ceiling cracks, peeling/crumbling plaster, damaged staircases/steps/railings, broken glass windows/doors, damaged signboards, structural masonry damage. |
| **Furniture & Equipment** | Broken/cracked chairs, desks, benches, tables, damaged cupboards/hinges/cabinets, damaged computer monitors/screens/keyboards/hardware, damaged classroom/lab equipment, cluttered/broken lab benches. |
| **Safety & Security** | Open/displaced manholes, broken/damaged gates or fences, blocked emergency exits, missing/damaged/obstructed fire safety gear, poorly lit dark pathways, snakes/stray animals/wildlife hazards, suspicious unattended bags, sharp protruding hazards, broken locks/doors. |

## Severity Rubric
Because operational urgency and exposure often depend on context beyond a photograph alone, visual severity uses the following consistent baseline:

| Severity | Definition | Typical Visual Examples |
| :--- | :--- | :--- |
| **Low** | Minor cosmetic, wear, comfort, or light cleanliness issue with **no immediate safety risk** and **minimal operational disruption**. | Light floor litter, minor paint peeling, hairline wall crack, uneven small paving edge, loose hinge/handle, corroded tap with minor trickle, dusty/messy area, weathered signboard, minor signage fade, intact hazard warning sign / minor caution marker. |
| **Medium** | Clear **functional defect, hygiene concern, moderate damage, or indirect hazard** requiring scheduled maintenance. | Broken chair/desk/bench, cracked monitor, overflowing dustbin, dirty washroom, moderate pothole or cracked sidewalk, tangled/disconnected network cables, leaking pipe/sink or clogged drain, stray dog, dark poorly lit walkway, damaged/tilted fence panel, open switch cover without bare live wires, moderate garbage dump. |
| **High** | **Immediate safety hazard, electrical/fire/structural/health risk, or severe disruption** requiring urgent intervention. | Exposed bare wires, sparking switch/outlet, burnt/burning electrical panel, burst pressurized pipe, severe flooding, open/missing manhole cover, large structural wall/ceiling crack, shattered glass window, dangerous broken staircase, venomous/large snake, breached perimeter gate, unattended suspicious bag, blocked fire exit, severely damaged hazardous equipment. |

## Notes on Dataset Limitations
- Static photos cannot reliably capture audio, intermittent electrical faults, network latency, or exact operational impact.
- When evaluating models trained on this dataset, use stratified **train/validation/test splits** grouped so visually similar or same-source images never appear across splits.
- Do not copy models into `ml_service_v2/` until retraining and evaluation metrics (accuracy, per-class precision/recall/F1, confusion matrices) are reviewed.
