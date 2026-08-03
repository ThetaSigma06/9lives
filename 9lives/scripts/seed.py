"""
9lives — Data seeding script.

Populates the database with realistic test data using Faker.
Generates:
    - 20 cat breeds
    - 500+ cats across all statuses
    - 100+ foster parents
    - 1000+ medical records
    - 200+ adoption applications
    - Status history entries tracking all transitions

Usage:
    pip install faker psycopg[binary]
    python scripts/seed.py
"""

import os
import random
import sys
from datetime import timedelta

import psycopg
from faker import Faker

fake = Faker()
Faker.seed(42)
random.seed(42)

# ---------------------------------------------------------------------------
# Database connection
# ---------------------------------------------------------------------------
DB_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://ninelives:ninelives_secret@localhost:5432/ninelives_db",
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
CAT_BREEDS = [
    "Domestic Shorthair", "Domestic Longhair", "Siamese", "Persian",
    "Maine Coon", "Ragdoll", "Bengal", "Abyssinian", "Sphynx",
    "British Shorthair", "Scottish Fold", "Russian Blue", "Birman",
    "Oriental Shorthair", "Norwegian Forest Cat", "Burmese",
    "American Shorthair", "Tonkinese", "Cornish Rex", "Turkish Angora",
]

CAT_COLORS = [
    "Black", "White", "Orange Tabby", "Gray Tabby", "Brown Tabby",
    "Calico", "Tortoiseshell", "Tuxedo", "Cream", "Blue",
    "Silver Tabby", "Red", "Seal Point", "Chocolate", "Lilac",
]

CAT_NAMES = [
    "Whiskers", "Shadow", "Luna", "Milo", "Oliver", "Bella", "Leo",
    "Cleo", "Simba", "Nala", "Mittens", "Smokey", "Tiger", "Chloe",
    "Max", "Daisy", "Charlie", "Lily", "Oscar", "Molly", "Jasper",
    "Socks", "Ginger", "Felix", "Patches", "Salem", "Cinnamon",
    "Midnight", "Peanut", "Oreo", "Biscuit", "Mocha", "Pepper",
    "Maple", "Willow", "Storm", "Ziggy", "Dusty", "Boots", "Marbles",
]

MEDICAL_CONDITIONS = [
    ("Upper respiratory infection", "Antibiotics 10-day course", True),
    ("Feline calicivirus", "Supportive care + isolation", True),
    ("Ringworm", "Antifungal treatment", True),
    ("Feline panleukopenia", "IV fluids + antibiotics", True),
    ("Ear mites", "Topical treatment", False),
    ("Flea infestation", "Flea bath + topical preventative", False),
    ("Dental disease", "Dental cleaning under anesthesia", False),
    ("Minor laceration", "Wound cleaning + sutures", False),
    ("Obesity", "Dietary management plan", False),
    ("Urinary tract infection", "Antibiotics 7-day course", False),
    ("Conjunctivitis", "Eye drops 5-day course", False),
    ("Routine vaccination", "FVRCP + rabies", False),
    ("Spay/neuter surgery", "Standard procedure", False),
    ("Deworming", "Oral deworming medication", False),
    ("Microchip implant", "Standard subcutaneous implant", False),
    ("Annual wellness exam", "Healthy — no concerns", False),
    ("Feline leukemia test", "FeLV/FIV negative", False),
    ("Abscess drainage", "Surgical drain + antibiotics", False),
]

VALID_TRANSITIONS = {
    "INTAKE":       ["QUARANTINE", "AVAILABLE"],
    "QUARANTINE":   ["AVAILABLE"],
    "FOSTER_CARE":  ["AVAILABLE", "ADOPTED"],
    "AVAILABLE":    ["FOSTER_CARE", "ADOPTED"],
    "ADOPTED":      [],
}

NUM_CATS = 500
NUM_FOSTER_PARENTS = 120
NUM_MEDICAL_RECORDS = 1200
NUM_APPLICATIONS = 250


def generate_status_path(target_status: str) -> list[str]:
    """Generate a valid sequence of status transitions to reach the target."""
    paths = {
        "INTAKE":       ["INTAKE"],
        "QUARANTINE":   ["INTAKE", "QUARANTINE"],
        "AVAILABLE":    ["INTAKE", "AVAILABLE"],
        "FOSTER_CARE":  ["INTAKE", "AVAILABLE", "FOSTER_CARE"],
        "ADOPTED":      ["INTAKE", "AVAILABLE", "ADOPTED"],
    }
    return paths.get(target_status, ["INTAKE"])


def main():
    print(f"Connecting to: {DB_URL}")
    conn = psycopg.connect(DB_URL)

    try:
        with conn.cursor() as cur:
            # ----------------------------------------------------------
            # Disable the auto-quarantine trigger during seeding
            # so we can freely set statuses without interference.
            # ----------------------------------------------------------
            cur.execute(
                "ALTER TABLE medical_records DISABLE TRIGGER trg_medical_auto_quarantine"
            )

            # ----------------------------------------------------------
            # 1. Seed breeds
            # ----------------------------------------------------------
            print(f"Seeding {len(CAT_BREEDS)} breeds...")
            for breed in CAT_BREEDS:
                cur.execute(
                    "INSERT INTO breeds (name, description) VALUES (%s, %s) "
                    "ON CONFLICT (name) DO NOTHING",
                    (breed, f"The {breed} is a popular cat breed."),
                )

            # Fetch breed IDs
            cur.execute("SELECT id FROM breeds ORDER BY id")
            breed_ids = [row[0] for row in cur.fetchall()]

            # ----------------------------------------------------------
            # 2. Seed cats with target statuses
            # ----------------------------------------------------------
            # Distribution: INTAKE 10%, QUARANTINE 10%, AVAILABLE 25%,
            #               FOSTER_CARE 25%, ADOPTED 30%
            status_weights = {
                "INTAKE": 0.10,
                "QUARANTINE": 0.10,
                "AVAILABLE": 0.25,
                "FOSTER_CARE": 0.25,
                "ADOPTED": 0.30,
            }
            statuses = list(status_weights.keys())
            weights = list(status_weights.values())

            print(f"Seeding {NUM_CATS} cats...")
            cat_ids_by_status: dict[str, list[int]] = {s: [] for s in statuses}

            for i in range(NUM_CATS):
                target_status = random.choices(statuses, weights=weights, k=1)[0]
                name = random.choice(CAT_NAMES) + (f" {fake.last_name()}" if random.random() > 0.3 else "")
                intake_date = fake.date_time_between(start_date="-2y", end_date="-1d")

                cur.execute(
                    """
                    INSERT INTO cats
                        (name, breed_id, age_years, weight_kg, sex, color,
                         microchip_id, current_status, intake_date, notes)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        name,
                        random.choice(breed_ids),
                        random.randint(0, 18),
                        round(random.uniform(1.5, 12.0), 2),
                        random.choice(["MALE", "FEMALE"]),
                        random.choice(CAT_COLORS),
                        f"CHIP-{100000 + i:06d}" if random.random() > 0.2 else None,
                        target_status,
                        intake_date,
                        fake.sentence() if random.random() > 0.5 else None,
                    ),
                )
                cat_id = cur.fetchone()[0]
                cat_ids_by_status[target_status].append(cat_id)

                # Insert status history path for this cat
                path = generate_status_path(target_status)
                ts = intake_date
                for j in range(len(path)):
                    old = path[j - 1] if j > 0 else path[0]
                    new = path[j]
                    cur.execute(
                        """
                        INSERT INTO status_history
                            (cat_id, old_status, new_status, changed_by, changed_at, notes)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (
                            cat_id, old, new, "seed_script", ts,
                            f"Seeded transition {old} → {new}",
                        ),
                    )
                    ts += timedelta(days=random.randint(1, 30))

            # ----------------------------------------------------------
            # 3. Seed foster parents
            # ----------------------------------------------------------
            print(f"Seeding {NUM_FOSTER_PARENTS} foster parents...")
            foster_ids = []
            for _ in range(NUM_FOSTER_PARENTS):
                cur.execute(
                    """
                    INSERT INTO foster_parents
                        (first_name, last_name, email, phone, address, max_capacity, is_active)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        fake.first_name(),
                        fake.last_name(),
                        fake.unique.email(),
                        fake.unique.phone_number()[:20],
                        fake.address(),
                        random.choice([1, 2, 2, 3, 3, 4, 5]),
                        random.random() > 0.1,  # 90% active
                    ),
                )
                foster_ids.append(cur.fetchone()[0])

            # ----------------------------------------------------------
            # 4. Create foster placements for FOSTER_CARE cats
            # ----------------------------------------------------------
            print("Creating foster placements...")
            foster_active_counts: dict[int, int] = {fid: 0 for fid in foster_ids}

            # Fetch foster capacities
            cur.execute("SELECT id, max_capacity FROM foster_parents WHERE is_active = TRUE")
            foster_caps = {row[0]: row[1] for row in cur.fetchall()}

            for cat_id in cat_ids_by_status["FOSTER_CARE"]:
                # Find a foster parent with capacity
                available_fosters = [
                    fid for fid, cap in foster_caps.items()
                    if foster_active_counts.get(fid, 0) < cap
                ]
                if not available_fosters:
                    break  # all full
                foster_id = random.choice(available_fosters)
                cur.execute(
                    """
                    INSERT INTO foster_placements (cat_id, foster_parent_id, start_date, notes)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (
                        cat_id, foster_id,
                        fake.date_time_between(start_date="-6m", end_date="-1d"),
                        fake.sentence() if random.random() > 0.6 else None,
                    ),
                )
                foster_active_counts[foster_id] = foster_active_counts.get(foster_id, 0) + 1

            # Also create some ended placements for ADOPTED cats (history)
            for cat_id in random.sample(
                cat_ids_by_status["ADOPTED"],
                min(50, len(cat_ids_by_status["ADOPTED"])),
            ):
                foster_id = random.choice(foster_ids)
                start = fake.date_time_between(start_date="-1y", end_date="-3m")
                end = start + timedelta(days=random.randint(7, 90))
                cur.execute(
                    """
                    INSERT INTO foster_placements
                        (cat_id, foster_parent_id, start_date, end_date, notes)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (cat_id, foster_id, start, end, "Placement ended — cat adopted"),
                )

            # ----------------------------------------------------------
            # 5. Seed medical records
            # ----------------------------------------------------------
            print(f"Seeding {NUM_MEDICAL_RECORDS} medical records...")
            all_cat_ids = []
            for ids in cat_ids_by_status.values():
                all_cat_ids.extend(ids)

            for _ in range(NUM_MEDICAL_RECORDS):
                cat_id = random.choice(all_cat_ids)
                condition, treatment, quarantine_flag = random.choice(MEDICAL_CONDITIONS)
                cur.execute(
                    """
                    INSERT INTO medical_records
                        (cat_id, record_date, condition, treatment, veterinarian,
                         requires_quarantine, notes)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        cat_id,
                        fake.date_time_between(start_date="-2y", end_date="now"),
                        condition,
                        treatment,
                        f"Dr. {fake.last_name()}",
                        quarantine_flag,
                        fake.sentence() if random.random() > 0.5 else None,
                    ),
                )

            # ----------------------------------------------------------
            # 6. Seed adoption applications
            # ----------------------------------------------------------
            print(f"Seeding {NUM_APPLICATIONS} adoption applications...")
            adoptable_cat_ids = (
                cat_ids_by_status["AVAILABLE"]
                + cat_ids_by_status["ADOPTED"]
                + cat_ids_by_status["FOSTER_CARE"]
            )
            app_statuses = ["PENDING", "APPROVED", "REJECTED", "WITHDRAWN"]
            app_weights = [0.3, 0.3, 0.25, 0.15]

            for _ in range(NUM_APPLICATIONS):
                cat_id = random.choice(adoptable_cat_ids)
                app_status = random.choices(app_statuses, weights=app_weights, k=1)[0]
                app_date = fake.date_time_between(start_date="-1y", end_date="now")
                cur.execute(
                    """
                    INSERT INTO adoption_applications
                        (cat_id, applicant_name, applicant_email, applicant_phone,
                         status, application_date, decision_date, notes)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        cat_id,
                        fake.name(),
                        fake.email(),
                        fake.phone_number()[:20],
                        app_status,
                        app_date,
                        (app_date + timedelta(days=random.randint(1, 14)))
                        if app_status != "PENDING" else None,
                        fake.sentence() if random.random() > 0.5 else None,
                    ),
                )

            # ----------------------------------------------------------
            # Re-enable the trigger
            # ----------------------------------------------------------
            cur.execute(
                "ALTER TABLE medical_records ENABLE TRIGGER trg_medical_auto_quarantine"
            )

            conn.commit()

        # ----------------------------------------------------------
        # Summary
        # ----------------------------------------------------------
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM breeds")
            print(f"\n✓ Breeds:               {cur.fetchone()[0]}")
            cur.execute("SELECT COUNT(*) FROM cats")
            print(f"✓ Cats:                 {cur.fetchone()[0]}")
            cur.execute("SELECT current_status, COUNT(*) FROM cats GROUP BY current_status ORDER BY current_status")
            for row in cur.fetchall():
                print(f"    {row[0]:15s} {row[1]}")
            cur.execute("SELECT COUNT(*) FROM foster_parents")
            print(f"✓ Foster Parents:       {cur.fetchone()[0]}")
            cur.execute("SELECT COUNT(*) FROM foster_placements")
            print(f"✓ Foster Placements:    {cur.fetchone()[0]}")
            cur.execute("SELECT COUNT(*) FROM medical_records")
            print(f"✓ Medical Records:      {cur.fetchone()[0]}")
            cur.execute("SELECT COUNT(*) FROM adoption_applications")
            print(f"✓ Adoption Applications:{cur.fetchone()[0]}")
            cur.execute("SELECT COUNT(*) FROM status_history")
            print(f"✓ Status History:       {cur.fetchone()[0]}")

        print("\n🐱 Seeding complete!")

    except Exception as e:
        conn.rollback()
        print(f"\n✗ Seeding failed: {e}", file=sys.stderr)
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
