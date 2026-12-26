"""Build the final visually verified dataset, source manifest, and stratified splits.

Combines the 52 verified existing samples (from dataset_cleaned_existing.csv) with
visually approved CC/public-domain Wikimedia Commons photographs selected from
candidate_images/ via contact-sheet inspection.

Outputs (all in ml_service/):
- dataset.csv          (image,text,category,severity — drop-in for train_models.py)
- dataset_sources.csv  (full provenance, license, author, original filename)
- dataset_splits.csv   (deterministic stratified 70/15/15 train/val/test split)
"""

from __future__ import annotations

import csv
import hashlib
import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image

BASE = Path(__file__).resolve().parent
IMG_DIR = BASE / "images"
CAND_DIR = BASE / "candidate_images"
CLEAN_EXISTING = BASE / "dataset_cleaned_existing.csv"
CAND_MANIFEST = BASE / "candidate_manifest.csv"

# Visually approved Wikimedia Commons picks:
# (slug, candidate_filename, new_filename_stem, category, severity, accurate_visual_description)
APPROVED_NEW = [
    # --- Electrical (19 new + 8 existing = 27) ---
    ("electrical", "wc_electrical_004.jpg", "wm_elec_01", "Electrical", "High", "Water-damaged building wall with rusted exposed electrical conduit and wires"),
    ("electrical", "wc_electrical_005.jpg", "wm_elec_02", "Electrical", "High", "Open outdoor concrete drain pit containing exposed electrical cables"),
    ("electrical", "wc_electrical_006.jpg", "wm_elec_03", "Electrical", "Low", "Exposed bare incandescent light bulb hanging from outdoor pipe"),
    ("electrical", "wc_electrical_008.jpg", "wm_elec_04", "Electrical", "High", "Unsafe improvised electrical wiring wrapped directly onto plug prongs"),
    ("electrical", "wc_electrical_009.jpg", "wm_elec_05", "Electrical", "Medium", "Open electrical fuse box panel with crowded disorganized wiring"),
    ("electrical", "wc_electrical_010.jpg", "wm_elec_06", "Electrical", "Medium", "Open weathered electrical meter and breaker box with exposed wires"),
    ("electrical", "wc_electrical_011.jpg", "wm_elec_07", "Electrical", "High", "Open damaged circuit breaker box with tangled bare internal wires"),
    ("electrical", "wc_electrical_012.jpg", "wm_elec_08", "Electrical", "Medium", "Exposed unshaded glass light bulb socket mounted on outdoor cable"),
    ("electrical", "wc_electrical_016.jpg", "wm_elec_09", "Electrical", "Medium", "Unenclosed electrical terminal block with exposed colored wires"),
    ("electrical", "wc_electrical_017.jpg", "wm_elec_10", "Electrical", "Low", "Exposed ceiling electrical junction box with loose wire running across concrete"),
    ("electrical", "wc_electrical_018.jpg", "wm_elec_11", "Electrical", "Low", "Weathered open CFL light fixture mounted on exterior wall"),
    ("electrical", "wc_electrical_022.jpg", "wm_elec_12", "Electrical", "Low", "Blown small glass cylindrical electrical fuse"),
    ("electrical", "wc_electrical_024.jpg", "wm_elec_13", "Electrical", "Medium", "Opened plastic power adapter revealing burnt internal fuse"),
    ("electrical", "wc_electrical_025.jpg", "wm_elec_14", "Electrical", "High", "Burnt and charred high-voltage electrical switchgear panel"),
    ("electrical", "wc_electrical_026.jpg", "wm_elec_15", "Electrical", "Medium", "Charred and burnt cylindrical cartridge electrical fuse"),
    ("electrical", "wc_electrical_028.jpg", "wm_elec_16", "Electrical", "High", "Arc-damaged burnt industrial electrical fuse assembly"),
    ("electrical", "wc_electrical_029.jpg", "wm_elec_17", "Electrical", "High", "Electrical overhead utility wire actively on fire with dark smoke"),
    ("electrical", "wc_electrical_030.jpg", "wm_elec_18", "Electrical", "High", "Burned and scorched electrical wall outlet receptacle"),
    ("electrical", "wc_electrical_031.jpg", "wm_elec_19", "Electrical", "High", "Roadway asphalt damaged and scarred by fallen energized power line"),

    # --- Network (26 new + 2 existing = 28) ---
    ("network", "wc_network_003.jpg", "wm_net_01", "Network", "Low", "Open outdoor fiber-optic telecom cabinet with exposed patch panels"),
    ("network", "wc_network_004.jpg", "wm_net_02", "Network", "Low", "Optical network patch panel with dense arching yellow fiber cables"),
    ("network", "wc_network_005.jpg", "wm_net_03", "Network", "Low", "Open network server rack cabinet with messy patch cables"),
    ("network", "wc_network_006.jpg", "wm_net_04", "Network", "High", "Severely tangled blue ethernet cables overflowing network switch closet"),
    ("network", "wc_network_008.jpg", "wm_net_05", "Network", "Low", "Exposed open network equipment rack with loose hanging cables"),
    ("network", "wc_network_009.jpg", "wm_net_06", "Network", "Low", "Network server cabinet with thick orange cable bundle spilling out side"),
    ("network", "wc_network_010.jpg", "wm_net_07", "Network", "Medium", "Open telecom rack with messy tangled blue and white patch cables"),
    ("network", "wc_network_011.jpg", "wm_net_08", "Network", "Medium", "Dense cramped patch panel cabling inside network switch rack"),
    ("network", "wc_network_012.jpg", "wm_net_09", "Network", "Medium", "Tightly packed tangled green and blue ethernet cables in network rack"),
    ("network", "wc_network_017.jpg", "wm_net_10", "Network", "Medium", "Stripped Cat-5 ethernet cable exposing inner twisted-pair wires"),
    ("network", "wc_network_020.jpg", "wm_net_11", "Network", "High", "Damaged ethernet cable protruding through wall with frayed exposed wires"),
    ("network", "wc_network_026.jpg", "wm_net_12", "Network", "Low", "Loose tangled red and white ethernet patch cables plugged into switch"),
    ("network", "wc_network_028.jpg", "wm_net_13", "Network", "Medium", "Overhead computer lab tray overloaded with tangled red and blue cables"),
    ("network", "wc_network_029.jpg", "wm_net_14", "Network", "Medium", "Open dual LAN wall socket plate with exposed Cat-5 wiring"),
    ("network", "wc_network_030.jpg", "wm_net_15", "Network", "Low", "Pile of loose tangled white ethernet patch cables on workbench"),
    ("network", "wc_network_038.jpg", "wm_net_16", "Network", "Low", "Cluttered desk area with tangled USB hubs and data cables"),
    ("network", "wc_network_039.jpg", "wm_net_17", "Network", "Low", "Room floor cluttered with tangled power and network cables"),
    ("network", "wc_network_040.jpg", "wm_net_18", "Network", "High", "Severely tangled rack covered with dangling network and telecom wires"),
    ("network", "wc_network_043.jpg", "wm_net_19", "Network", "Medium", "Damaged exposed exterior wall telecom box with hanging cables"),
    ("network", "wc_network_044.jpg", "wm_net_20", "Network", "Medium", "Open wall network box with messy hanging cables along attic wall"),
    ("network", "wc_network_046.jpg", "wm_net_21", "Network", "Medium", "Crowded vertical shaft filled with dangling unorganized data cables"),
    ("network", "wc_network_047.jpg", "wm_net_22", "Network", "Medium", "Open telecom distribution cabinet with tangled vertical wires"),
    ("network", "wc_network_048.jpg", "wm_net_23", "Network", "High", "Severely tangled telecom rack with chaotic overflowing wiring"),
    ("network", "wc_network_049.jpg", "wm_net_24", "Network", "High", "Dense tangled mass of telecom cables hanging across building facade"),
    ("network", "wc_network_060.jpg", "wm_net_25", "Network", "High", "Overloaded messy tangle of overhead telecom cables on street pole"),
    ("network", "wc_network_066.jpg", "wm_net_26", "Network", "Medium", "Exposed outdoor telecom splice box with cables fixed across wall"),

    # --- Water & Plumbing (22 new + 9 existing = 31) ---
    ("water_plumbing", "wc_water_plumbing_002.jpg", "wm_water_01", "Water & Plumbing", "High", "Excavated burst water main pipe surrounded by flooded trench"),
    ("water_plumbing", "wc_water_plumbing_005.jpg", "wm_water_02", "Water & Plumbing", "High", "Burst outdoor water pipe shooting tall jet of water into air"),
    ("water_plumbing", "wc_water_plumbing_006.jpg", "wm_water_03", "Water & Plumbing", "High", "Burst roadside water pipe spraying pressurized water across sidewalk"),
    ("water_plumbing", "wc_water_plumbing_008.jpg", "wm_water_04", "Water & Plumbing", "High", "Burst underground water main gushing heavily near brick building"),
    ("water_plumbing", "wc_water_plumbing_010.jpg", "wm_water_05", "Water & Plumbing", "High", "Burst water main gushing upward from paved street surface"),
    ("water_plumbing", "wc_water_plumbing_014.jpg", "wm_water_06", "Water & Plumbing", "Medium", "Ruptured outdoor hot-water pipe releasing steam and leaking water"),
    ("water_plumbing", "wc_water_plumbing_015.jpg", "wm_water_07", "Water & Plumbing", "Medium", "Brown water damage stains and peeling plaster on indoor wall and ceiling"),
    ("water_plumbing", "wc_water_plumbing_020.jpg", "wm_water_08", "Water & Plumbing", "High", "Flooded alleyway filled with deep standing water after storm"),
    ("water_plumbing", "wc_water_plumbing_023.jpg", "wm_water_09", "Water & Plumbing", "Medium", "Water-damaged corroded steel beams under floor structure"),
    ("water_plumbing", "wc_water_plumbing_027.jpg", "wm_water_10", "Water & Plumbing", "Medium", "Flood water leaking forcefully through masonry retaining wall"),
    ("water_plumbing", "wc_water_plumbing_028.jpg", "wm_water_11", "Water & Plumbing", "Medium", "Leaking water hydrant flooding paved lane"),
    ("water_plumbing", "wc_water_plumbing_030.jpg", "wm_water_12", "Water & Plumbing", "Medium", "Damp water leak stains and dark mold spots on indoor ceiling"),
    ("water_plumbing", "wc_water_plumbing_031.jpg", "wm_water_13", "Water & Plumbing", "Low", "Minor leaking outdoor water pipe with collection bucket underneath"),
    ("water_plumbing", "wc_water_plumbing_033.jpg", "wm_water_14", "Water & Plumbing", "Low", "Washroom plaster ceiling with minor water infiltration stain"),
    ("water_plumbing", "wc_water_plumbing_034.jpg", "wm_water_15", "Water & Plumbing", "Low", "Bubbling damp water infiltration stain on indoor ceiling"),
    ("water_plumbing", "wc_water_plumbing_037.jpg", "wm_water_16", "Water & Plumbing", "High", "Severely flooded parking lot submerging parked car wheels"),
    ("water_plumbing", "wc_water_plumbing_039.jpg", "wm_water_17", "Water & Plumbing", "Low", "Concrete storm drain grate surrounded by weeds and open channel"),
    ("water_plumbing", "wc_water_plumbing_041.jpg", "wm_water_18", "Water & Plumbing", "Low", "Standing puddle of rainwater pooling beside asphalt storm drain grate"),
    ("water_plumbing", "wc_water_plumbing_045.jpg", "wm_water_19", "Water & Plumbing", "High", "Cracked asphalt road with burst underground water pipe leaking"),
    ("water_plumbing", "wc_water_plumbing_046.jpg", "wm_water_20", "Water & Plumbing", "Medium", "Damaged leaking water supply pipe exposed along road edge"),
    ("water_plumbing", "wc_water_plumbing_047.jpg", "wm_water_21", "Water & Plumbing", "Medium", "Muddy water pooled across road from leaking supply pipe"),
    ("water_plumbing", "wc_water_plumbing_051.jpg", "wm_water_22", "Water & Plumbing", "Medium", "Bubbling underground water leak pooling across road surface"),

    # --- Cleanliness (22 new + 9 existing = 31) ---
    ("cleanliness", "wc_cleanliness_001.jpg", "wm_clean_01", "Cleanliness", "Low", "Outdoor recycling bins with cardboard box left beside them"),
    ("cleanliness", "wc_cleanliness_003.jpg", "wm_clean_02", "Cleanliness", "Medium", "Overflowing recycling container with scattered paper pile on ground"),
    ("cleanliness", "wc_cleanliness_004.jpg", "wm_clean_03", "Cleanliness", "Medium", "Overflowing outdoor trash bin stuffed with disposable cups"),
    ("cleanliness", "wc_cleanliness_006.jpg", "wm_clean_04", "Cleanliness", "Low", "Full street dustbin filled to rim with wrappers and bottles"),
    ("cleanliness", "wc_cleanliness_007.jpg", "wm_clean_05", "Cleanliness", "High", "Severely overflowing waste dumpsters with scattered garbage and stray animals"),
    ("cleanliness", "wc_cleanliness_009.jpg", "wm_clean_06", "Cleanliness", "Medium", "Overfilled commercial dumpsters with trash spilled beside them"),
    ("cleanliness", "wc_cleanliness_010.jpg", "wm_clean_07", "Cleanliness", "Medium", "Overflowing metal street bin with garbage bag dumped at base"),
    ("cleanliness", "wc_cleanliness_011.jpg", "wm_clean_08", "Cleanliness", "Medium", "Overflowing street trash bin with scattered paper litter on sidewalk"),
    ("cleanliness", "wc_cleanliness_012.jpg", "wm_clean_09", "Cleanliness", "Medium", "Overflowing wheeled waste container packed with plastic trash bags"),
    ("cleanliness", "wc_cleanliness_014.jpg", "wm_clean_10", "Cleanliness", "Medium", "Overflowing green mesh trash bin packed with cups and litter"),
    ("cleanliness", "wc_cleanliness_015.jpg", "wm_clean_11", "Cleanliness", "High", "Large illegal garbage dump piled along wooded outdoor area"),
    ("cleanliness", "wc_cleanliness_017.jpg", "wm_clean_12", "Cleanliness", "Medium", "Dumped mattress, furniture, and trash bags blocking sidewalk"),
    ("cleanliness", "wc_cleanliness_018.jpg", "wm_clean_13", "Cleanliness", "High", "Heavy illegal waste dump slope covered with plastic and debris"),
    ("cleanliness", "wc_cleanliness_022.jpg", "wm_clean_14", "Cleanliness", "High", "Illegally dumped appliances, crates, and waste along outdoor path"),
    ("cleanliness", "wc_cleanliness_023.jpg", "wm_clean_15", "Cleanliness", "Medium", "Litter and plastic garbage dumped down grassy hillside"),
    ("cleanliness", "wc_cleanliness_027.jpg", "wm_clean_16", "Cleanliness", "High", "Severely filthy bathroom floor and tub covered in grime and debris"),
    ("cleanliness", "wc_cleanliness_028.jpg", "wm_clean_17", "Cleanliness", "Medium", "Clogged heavily encrusted urinal drain inside washroom"),
    ("cleanliness", "wc_cleanliness_030.jpg", "wm_clean_18", "Cleanliness", "Medium", "Dirty public toilet cubicle with toilet paper scattered on floor"),
    ("cleanliness", "wc_cleanliness_034.jpg", "wm_clean_19", "Cleanliness", "High", "Very dirty public toilet stall with litter and wet debris on floor"),
    ("cleanliness", "wc_cleanliness_036.jpg", "wm_clean_20", "Cleanliness", "Low", "Stained aging stainless steel urinal trough on tiled floor"),
    ("cleanliness", "wc_cleanliness_039.jpg", "wm_clean_21", "Cleanliness", "Low", "Discarded plastic bag litter left on grassy ground"),
    ("cleanliness", "wc_cleanliness_042.jpg", "wm_clean_22", "Cleanliness", "Low", "Abandoned food waste bowl and bottles scattered on ground"),
    ("cleanliness", "wc_cleanliness_043.jpg", "wm_clean_23", "Cleanliness", "Medium", "Dark tunnel walkway littered with bottles and scattered trash"),
    ("cleanliness", "wc_cleanliness_048.jpg", "wm_clean_24", "Cleanliness", "Low", "Scattered candy wrappers and litter across wooden floor"),

    # --- Infrastructure (21 new + 11 existing = 32) ---
    ("infrastructure", "wc_infrastructure_001.jpg", "wm_infra_01", "Infrastructure", "Medium", "Asphalt road pothole filled with loose gravel"),
    ("infrastructure", "wc_infrastructure_002.jpg", "wm_infra_02", "Infrastructure", "Medium", "Deep cracked pothole beside concrete road curb"),
    ("infrastructure", "wc_infrastructure_004.jpg", "wm_infra_03", "Infrastructure", "Low", "Shallow worn crack and small pothole along paved road"),
    ("infrastructure", "wc_infrastructure_005.jpg", "wm_infra_04", "Infrastructure", "Medium", "Asphalt street pothole containing trash debris"),
    ("infrastructure", "wc_infrastructure_006.jpg", "wm_infra_05", "Infrastructure", "Medium", "Deep jagged asphalt pothole filled with dry leaves"),
    ("infrastructure", "wc_infrastructure_007.jpg", "wm_infra_06", "Infrastructure", "Low", "Alligator cracking and shallow pothole on asphalt road"),
    ("infrastructure", "wc_infrastructure_010.jpg", "wm_infra_07", "Infrastructure", "Low", "Small worn pothole patch on asphalt ground"),
    ("infrastructure", "wc_infrastructure_011.jpg", "wm_infra_08", "Infrastructure", "High", "Severely crumbled concrete sidewalk corner with exposed utility hole"),
    ("infrastructure", "wc_infrastructure_013.jpg", "wm_infra_09", "Infrastructure", "Low", "Cracked concrete sidewalk slabs with minor gaps"),
    ("infrastructure", "wc_infrastructure_015.jpg", "wm_infra_10", "Infrastructure", "Medium", "Broken crumbled concrete sidewalk around tree root"),
    ("infrastructure", "wc_infrastructure_017.jpg", "wm_infra_11", "Infrastructure", "Medium", "Dislodged uneven brick sidewalk section"),
    ("infrastructure", "wc_infrastructure_018.jpg", "wm_infra_12", "Infrastructure", "High", "Damaged wooden boardwalk cordoned off with caution tape"),
    ("infrastructure", "wc_infrastructure_020.jpg", "wm_infra_13", "Infrastructure", "High", "Collapsed sinkhole opening in snow-covered sidewalk"),
    ("infrastructure", "wc_infrastructure_021.jpg", "wm_infra_14", "Infrastructure", "High", "Large shattered glass storefront window pane"),
    ("infrastructure", "wc_infrastructure_022.jpg", "wm_infra_15", "Infrastructure", "High", "Deteriorated building facade with broken windows and peeling plaster"),
    ("infrastructure", "wc_infrastructure_027.jpg", "wm_infra_16", "Infrastructure", "High", "Shattered glass door pane with visible impact hole"),
    ("infrastructure", "wc_infrastructure_031.jpg", "wm_infra_17", "Infrastructure", "High", "Collapsed damaged outdoor wooden staircase steps"),
    ("infrastructure", "wc_infrastructure_033.jpg", "wm_infra_18", "Infrastructure", "Medium", "Rusted deteriorating outdoor metal spiral staircase"),
    ("infrastructure", "wc_infrastructure_037.jpg", "wm_infra_19", "Infrastructure", "Medium", "Crumbling damaged outdoor brick staircase steps"),
    ("infrastructure", "wc_infrastructure_041.jpg", "wm_infra_20", "Infrastructure", "Low", "Heavily rusted weathered metal signboard"),
    ("infrastructure", "wc_infrastructure_046.jpg", "wm_infra_21", "Infrastructure", "Medium", "Bent and damaged street signboard mounted on wall"),

    # --- Furniture & Equipment (19 new + 7 existing = 26) ---
    ("furniture_equipment", "wc_furniture_equipment_001.jpg", "wm_furn_01", "Furniture & Equipment", "Low", "Weathered rusted outdoor metal bench overgrown with weeds"),
    ("furniture_equipment", "wc_furniture_equipment_003.jpg", "wm_furn_02", "Furniture & Equipment", "High", "Smashed and collapsed wooden bench lying broken on grass"),
    ("furniture_equipment", "wc_furniture_equipment_004.jpg", "wm_furn_03", "Furniture & Equipment", "Medium", "Damaged outdoor bench wrapped with yellow caution tape"),
    ("furniture_equipment", "wc_furniture_equipment_008.jpg", "wm_furn_04", "Furniture & Equipment", "High", "Completely collapsed broken green wooden bench"),
    ("furniture_equipment", "wc_furniture_equipment_009.jpg", "wm_furn_05", "Furniture & Equipment", "Medium", "Broken green park bench missing backrest slats"),
    ("furniture_equipment", "wc_furniture_equipment_010.jpg", "wm_furn_06", "Furniture & Equipment", "High", "Smashed broken wooden bench frame with collapsed seat"),
    ("furniture_equipment", "wc_furniture_equipment_011.jpg", "wm_furn_07", "Furniture & Equipment", "Low", "Green wooden bench missing one seat plank"),
    ("furniture_equipment", "wc_furniture_equipment_012.jpg", "wm_furn_08", "Furniture & Equipment", "Low", "Old worn wooden bench with mossy rotting slats"),
    ("furniture_equipment", "wc_furniture_equipment_013.jpg", "wm_furn_09", "Furniture & Equipment", "High", "Broken brown wooden bench with snapped seat planks"),
    ("furniture_equipment", "wc_furniture_equipment_014.jpg", "wm_furn_10", "Furniture & Equipment", "Medium", "Broken cast-iron and wooden bench missing slats"),
    ("furniture_equipment", "wc_furniture_equipment_016.jpg", "wm_furn_11", "Furniture & Equipment", "High", "Overturned rusted cabinets and broken desks inside abandoned classroom"),
    ("furniture_equipment", "wc_furniture_equipment_017.jpg", "wm_furn_12", "Furniture & Equipment", "Medium", "Broken wooden table and overturned chairs abandoned outdoors"),
    ("furniture_equipment", "wc_furniture_equipment_019.jpg", "wm_furn_13", "Furniture & Equipment", "Low", "Room floor with overturned wooden benches and scattered litter"),
    ("furniture_equipment", "wc_furniture_equipment_020.jpg", "wm_furn_14", "Furniture & Equipment", "Medium", "Damaged torn armchairs dumped on grassy field"),
    ("furniture_equipment", "wc_furniture_equipment_022.jpg", "wm_furn_15", "Furniture & Equipment", "Medium", "Pile of dumped broken office chairs, desks, and furniture outdoors"),
    ("furniture_equipment", "wc_furniture_equipment_025.jpg", "wm_furn_16", "Furniture & Equipment", "High", "Large pile of broken wooden desks, cabinets, and damaged furniture"),
    ("furniture_equipment", "wc_furniture_equipment_026.jpg", "wm_furn_17", "Furniture & Equipment", "Medium", "Tilted damaged outdoor wooden bench table leaning sideways"),
    ("furniture_equipment", "wc_furniture_equipment_032.jpg", "wm_furn_18", "Furniture & Equipment", "Low", "Overloaded cluttered student desk stacked high with books"),
    ("cleanliness", "wc_cleanliness_046.jpg", "wm_furn_19", "Furniture & Equipment", "Medium", "Abandoned rusted broken metal-frame school desk chair"),

    # --- Safety & Security (25 new + 6 existing = 31) ---
    ("safety_security", "wc_safety_security_006.jpg", "wm_safe_01", "Safety & Security", "High", "Shattered glass shards scattered across indoor tiled hallway"),
    ("safety_security", "wc_safety_security_009.jpg", "wm_safe_02", "Safety & Security", "High", "Shattered safety glass covering paved ground at stop"),
    ("safety_security", "wc_safety_security_010.jpg", "wm_safe_03", "Safety & Security", "High", "Large jagged broken glass shards scattered on paved walkway"),
    ("safety_security", "wc_safety_security_013.jpg", "wm_safe_04", "Safety & Security", "Medium", "Broken glass bottles shattered across stone walkway"),
    ("safety_security", "wc_safety_security_014.jpg", "wm_safe_05", "Safety & Security", "Medium", "Shattered clear glass bottle pieces on concrete surface"),
    ("safety_security", "wc_safety_security_015.jpg", "wm_safe_06", "Safety & Security", "Medium", "Multiple broken brown glass bottles scattered on paved path"),
    ("safety_security", "wc_safety_security_022.jpg", "wm_safe_07", "Safety & Security", "High", "Emergency exit doorway blocked by stacked boxes and metal cart"),
    ("safety_security", "wc_safety_security_033.jpg", "wm_safe_08", "Safety & Security", "Medium", "Fire extinguisher pressure gauge nearing low-pressure zone"),
    ("safety_security", "wc_safety_security_035.jpg", "wm_safe_09", "Safety & Security", "Medium", "Bent damaged metal fence beside fallen tree stump"),
    ("safety_security", "wc_safety_security_038.jpg", "wm_safe_10", "Safety & Security", "Medium", "Tilted rusted damaged metal perimeter fence along footpath"),
    ("safety_security", "wc_safety_security_040.jpg", "wm_safe_11", "Safety & Security", "High", "Fallen tree blocking walkway and crushing perimeter chain-link fence"),
    ("safety_security", "wc_safety_security_041.jpg", "wm_safe_12", "Safety & Security", "Medium", "Torn sagging chain-link fence beside cracked paved area"),
    ("safety_security", "wc_safety_security_042.jpg", "wm_safe_13", "Safety & Security", "High", "Missing gap opening in green metal security perimeter fence"),
    ("safety_security", "wc_safety_security_043.jpg", "wm_safe_14", "Safety & Security", "High", "Collapsed tangled temporary security fence on construction site"),
    ("safety_security", "wc_safety_security_044.jpg", "wm_safe_15", "Safety & Security", "High", "Broken concrete security fence panel with large gaping hole"),
    ("safety_security", "wc_safety_security_045.jpg", "wm_safe_16", "Safety & Security", "High", "Fallen metal perimeter fence obstructing public walkway"),
    ("safety_security", "wc_safety_security_047.jpg", "wm_safe_17", "Safety & Security", "Medium", "Indoor corridor obstructed by maintenance work and wet floor signs"),
    ("safety_security", "wc_safety_security_049.jpg", "wm_safe_18", "Safety & Security", "Low", "Row of orange wet-floor caution cones placed on indoor walkway"),
    ("safety_security", "wc_safety_security_050.jpg", "wm_safe_19", "Safety & Security", "Low", "Yellow wet floor caution sign placed near escalator entrance"),
    ("safety_security", "wc_safety_security_051.jpg", "wm_safe_20", "Safety & Security", "Low", "Yellow wet floor caution cones placed along outdoor plaza walkway"),
    ("safety_security", "wc_safety_security_052.jpg", "wm_safe_21", "Safety & Security", "Low", "Yellow caution wet floor sign on glossy tiled entrance floor"),
    ("safety_security", "wc_safety_security_054.jpg", "wm_safe_22", "Safety & Security", "Low", "Orange and yellow safety cones marking walkway hazard"),
    ("safety_security", "wc_safety_security_055.jpg", "wm_safe_23", "Safety & Security", "Low", "Fallen yellow wet floor warning sign covered in wet leaves"),
    ("safety_security", "wc_safety_security_057.jpg", "wm_safe_24", "Safety & Security", "Medium", "Stray dog roaming across open outdoor walkway"),
    ("safety_security", "wc_safety_security_058.jpg", "wm_safe_25", "Safety & Security", "Medium", "Multiple stray dogs resting along roadside bus stop"),
    ("safety_security", "wc_safety_security_059.jpg", "wm_safe_26", "Safety & Security", "Medium", "Two stray dogs resting on dirt outdoor walkway"),
]


def main() -> None:
    # Load existing cleaned rows
    existing_rows = list(csv.DictReader(open(CLEAN_EXISTING, encoding="utf-8")))
    audit_map = {
        r["image"]: r for r in csv.DictReader(open(BASE / "dataset_audit.csv", encoding="utf-8"))
    }
    cand_map = {
        r["filename"]: r for r in csv.DictReader(open(CAND_MANIFEST, encoding="utf-8"))
    }

    final_rows: list[dict] = []
    source_rows: list[dict] = []
    seen_sha: set[str] = set()

    # 1) Add 52 verified existing images
    for r in existing_rows:
        img_name = r["image"]
        p = IMG_DIR / img_name
        assert p.exists(), f"Missing existing image: {p}"
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        assert sha not in seen_sha, f"Duplicate existing image hash: {img_name}"
        seen_sha.add(sha)

        final_rows.append({
            "image": img_name,
            "text": r["text"],
            "category": r["category"],
            "severity": r["severity"],
        })
        aud = audit_map[img_name]
        source_rows.append({
            "image": img_name,
            "origin": "existing_dataset",
            "source_url": "",
            "license": "project_initial_dataset",
            "author": "",
            "original_filename": img_name,
            "notes": f"audit_status={aud['status']}; {aud['reason']}",
        })

    # 2) Copy & add approved Wikimedia Commons images
    for slug, cand_file, new_stem, cat, sev, desc in APPROVED_NEW:
        src = CAND_DIR / slug / cand_file
        assert src.exists(), f"Missing candidate image: {src}"
        data = src.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        if sha in seen_sha:
            print(f"[SKIP DUP] {cand_file} -> {new_stem}")
            continue
        seen_sha.add(sha)

        dst_name = f"{new_stem}.jpg"
        dst = IMG_DIR / dst_name
        shutil.copy2(src, dst)

        # Verify image opens cleanly
        with Image.open(dst) as im:
            im.convert("RGB").verify()

        final_rows.append({
            "image": dst_name,
            "text": desc,
            "category": cat,
            "severity": sev,
        })
        meta = cand_map[cand_file]
        source_rows.append({
            "image": dst_name,
            "origin": "wikimedia_commons",
            "source_url": meta["source_url"],
            "license": meta["license"],
            "author": meta["author"],
            "original_filename": meta["title"],
            "notes": f"commons_category={meta['commons_category']}",
        })

    # Write dataset.csv (drop-in format for train_models.py)
    with open(BASE / "dataset.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["image", "text", "category", "severity"])
        w.writeheader()
        w.writerows(final_rows)

    # Write dataset_sources.csv
    with open(BASE / "dataset_sources.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=[
            "image", "origin", "source_url", "license", "author", "original_filename", "notes"
        ])
        w.writeheader()
        w.writerows(source_rows)

    # Build deterministic stratified 70 / 15 / 15 train/val/test split by (category, severity)
    rng = random.Random(42)
    buckets: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in final_rows:
        buckets[(r["category"], r["severity"])].append(r)

    split_rows: list[dict] = []
    for key in sorted(buckets.keys()):
        items = buckets[key][:]
        rng.shuffle(items)
        n = len(items)
        n_test = max(1, round(n * 0.15)) if n >= 4 else (1 if n == 3 else 0)
        n_val = max(1, round(n * 0.15)) if n >= 5 else (1 if n >= 2 and n_test == 0 else 0)
        if n - n_test - n_val < 1:
            n_val = max(0, n - n_test - 1)
        for i, item in enumerate(items):
            if i < n_test:
                sp = "test"
            elif i < n_test + n_val:
                sp = "val"
            else:
                sp = "train"
            split_rows.append({
                "image": item["image"],
                "text": item["text"],
                "category": item["category"],
                "severity": item["severity"],
                "split": sp,
            })

    with open(BASE / "dataset_splits.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["image", "text", "category", "severity", "split"])
        w.writeheader()
        w.writerows(split_rows)

    # Print summary
    print(f"FINAL DATASET TOTAL: {len(final_rows)} verified real photos")
    print("  Existing kept/updated:", len(existing_rows))
    print("  New Wikimedia Commons:", len(final_rows) - len(existing_rows))
    print("\nBy category:")
    for cat, cnt in sorted(Counter(r["category"] for r in final_rows).items()):
        sev_mix = Counter(r["severity"] for r in final_rows if r["category"] == cat)
        print(f"  {cat:<24} {cnt:3d}  (Low={sev_mix['Low']:2d}, Medium={sev_mix['Medium']:2d}, High={sev_mix['High']:2d})")
    print("\nOverall severity:", dict(Counter(r["severity"] for r in final_rows)))
    print("Split counts:", dict(Counter(r["split"] for r in split_rows)))
    print("Unique source origins:", dict(Counter(r["origin"] for r in source_rows)))
    print("Unique licenses:", dict(Counter(r["license"] for r in source_rows)))


if __name__ == "__main__":
    main()
