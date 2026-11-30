"""Seed initial dairy catalog, batches, delivery zones, and 4 persona demo accounts."""

from datetime import date, timedelta
from sqlalchemy.orm import Session

from db.models import (
    Address,
    BatchLot,
    Branch,
    Business,
    BusinessDocument,
    CreditProfile,
    CustomerProfile,
    DeliveryZone,
    InventoryLocation,
    PriceList,
    PriceRule,
    Product,
    ProductVariant,
    User,
)


def seed_database(db: Session) -> None:
    """Populate database with baseline data if empty."""
    if db.query(User).first():
        return

    # 1. Users for the 4 personas
    b2c_user = User(
        mobile="9000000001",
        email="ananya@example.com",
        full_name="Ananya Sharma",
        role="b2c",
        is_verified=True,
    )
    b2b_user = User(
        mobile="9000000002",
        email="procurement@hotelsunrise.com",
        full_name="Rajesh Mehta (Hotel Sunrise)",
        role="b2b",
        is_verified=True,
    )
    admin_user = User(
        mobile="9000000003",
        email="admin@puredairy.com",
        full_name="Priya Nair (Operations Admin)",
        role="admin",
        is_verified=True,
    )
    rider_user = User(
        mobile="9000000004",
        email="vikram.rider@puredairy.com",
        full_name="Vikram Singh (Rider)",
        role="delivery",
        is_verified=True,
    )
    db.add_all([b2c_user, b2b_user, admin_user, rider_user])
    db.flush()

    db.add(CustomerProfile(user_id=b2c_user.id, wallet_balance=1200.0))

    # 2. Delivery Zones
    zones = [
        DeliveryZone(
            pin_code="560001",
            zone_name="Central Bangalore",
            city="Bengaluru",
            hub_name="Central Cold Hub",
            is_serviceable=True,
            delivery_fee=20.0,
            free_delivery_threshold=300.0,
            available_slots="06:00-08:00,08:00-10:00,17:00-19:00",
        ),
        DeliveryZone(
            pin_code="560034",
            zone_name="Koramangala",
            city="Bengaluru",
            hub_name="South Cold Hub",
            is_serviceable=True,
            delivery_fee=15.0,
            free_delivery_threshold=250.0,
            available_slots="06:00-08:00,08:00-10:00,18:00-20:00",
        ),
        DeliveryZone(
            pin_code="560099",
            zone_name="Outer Ring Unserviceable",
            city="Bengaluru",
            hub_name="N/A",
            is_serviceable=False,
            delivery_fee=0.0,
            free_delivery_threshold=0.0,
            available_slots="",
        ),
    ]
    db.add_all(zones)

    # B2C Address
    db.add(
        Address(
            user_id=b2c_user.id,
            label="Home",
            address_type="shipping",
            line1="42, 2nd Cross, Indiranagar",
            landmark="Near Metro Station",
            city="Bengaluru",
            state="Karnataka",
            pin_code="560001",
            contact_name="Ananya Sharma",
            contact_phone="9000000001",
            is_default=True,
        )
    )

    # 3. B2B Business, Branch, KYC Doc, Credit Profile
    biz = Business(
        owner_user_id=b2b_user.id,
        legal_name="Hotel Sunrise Hospitality Pvt Ltd",
        business_type="hotel",
        tax_id="29AABCH1234F1Z5",
        kyc_status="verified",
        kyc_notes="Verified GST & FSSAI certificates",
        sales_owner="Arjun Verma",
        requires_po=True,
    )
    db.add(biz)
    db.flush()

    db.add(
        Branch(
            business_id=biz.id,
            branch_name="Hotel Sunrise - MG Road",
            bill_to_address="100 MG Road, Bengaluru 560001",
            ship_to_address="Kitchen Gate 2, 100 MG Road, Bengaluru 560001",
            pin_code="560001",
            contact_name="Chef Ramesh",
            contact_phone="9000000002",
        )
    )
    db.add(
        BusinessDocument(
            business_id=biz.id,
            doc_type="GST",
            doc_number="29AABCH1234F1Z5",
            status="verified",
        )
    )
    db.add(
        CreditProfile(
            business_id=biz.id,
            credit_limit=100000.0,
            used_credit=12500.0,
            credit_days=15,
            overdue_amount=0.0,
            is_blocked=False,
        )
    )

    # 4. Dairy Catalog & Variants
    products_data = [
        (
            "A2 Desi Cow Milk",
            "Milk",
            4.2,
            "2°C - 4°C",
            2,
            0.0,
            [
                ("MILK-A2-500", "500 ml", "bottle", 1, 55.0, 50.0, 44.0, True),
                ("MILK-A2-1L", "1 L", "bottle", 1, 105.0, 96.0, 84.0, True),
            ],
        ),
        (
            "Full Cream Fresh Milk",
            "Milk",
            6.0,
            "2°C - 4°C",
            2,
            0.0,
            [
                ("MILK-FC-500", "500 ml", "pouch", 1, 36.0, 34.0, 30.0, True),
                ("MILK-FC-1L", "1 L", "pouch", 12, 70.0, 66.0, 58.0, True),
            ],
        ),
        (
            "Farm Fresh Curd (Dahi)",
            "Curd",
            4.5,
            "2°C - 4°C",
            5,
            0.0,
            [
                ("CURD-400", "400 g", "tub", 1, 45.0, 42.0, 36.0, True),
                ("CURD-1KG", "1 kg", "tub", 6, 105.0, 98.0, 82.0, False),
            ],
        ),
        (
            "Malai Paneer",
            "Paneer",
            22.0,
            "2°C - 4°C",
            7,
            0.05,
            [
                ("PAN-200", "200 g", "pouch", 1, 95.0, 90.0, 76.0, False),
                ("PAN-1KG", "1 kg", "pouch", 5, 440.0, 420.0, 360.0, False),
            ],
        ),
        (
            "Pure Cow Ghee",
            "Ghee",
            99.7,
            "Ambient",
            180,
            0.12,
            [
                ("GHEE-500", "500 ml", "jar", 1, 390.0, 365.0, 325.0, False),
            ],
        ),
    ]

    variants_created: list[ProductVariant] = []
    for name, cat, fat, temp, shelf, tax, var_list in products_data:
        prod = Product(
            name=name,
            brand="PureDairy",
            category=cat,
            description=f"Farm-fresh {name} with cold-chain traceability.",
            fat_percent=fat,
            temp_requirement=temp,
            shelf_life_days=shelf,
            ingredients="100% Pure Dairy Milk",
            allergens="Milk",
            tax_rate=tax,
            status="active",
        )
        db.add(prod)
        db.flush()
        for sku, pack_size, pack_type, case_mult, mrp, b2c_p, b2b_p, sub in var_list:
            v = ProductVariant(
                product_id=prod.id,
                sku=sku,
                barcode=f"890{sku}",
                pack_size=pack_size,
                pack_type=pack_type,
                case_multiple=case_mult,
                mrp=mrp,
                b2c_price=b2c_p,
                b2b_base_price=b2b_p,
                is_subscribable=sub,
                status="active",
            )
            db.add(v)
            variants_created.append(v)
    db.flush()

    # 5. B2B Contract Price List for Hotel Sunrise
    plist = PriceList(
        name="Hotel Sunrise Annual Contract",
        channel="b2b",
        business_id=biz.id,
        effective_from=date.today() - timedelta(days=30),
        is_active=True,
    )
    db.add(plist)
    db.flush()
    for v in variants_created:
        db.add(
            PriceRule(
                price_list_id=plist.id,
                variant_id=v.id,
                min_qty=1,
                contract_price=round(v.b2b_base_price * 0.95, 2),
            )
        )

    # 6. Warehouse & FEFO Batches
    hub = InventoryLocation(
        name="Central Cold Hub",
        location_type="warehouse",
        city="Bengaluru",
        target_temp_c=3.2,
    )
    db.add(hub)
    db.flush()

    today = date.today()
    for idx, v in enumerate(variants_created):
        shelf = 180 if "GHEE" in v.sku else 5
        db.add(
            BatchLot(
                location_id=hub.id,
                variant_id=v.id,
                batch_number=f"BCH-{today.strftime('%y%m%d')}-{idx+1:02d}",
                manufacture_date=today,
                expiry_date=today + timedelta(days=shelf),
                received_qty=200,
                available_qty=200,
                reserved_qty=0,
                qc_status="passed",
                storage_temp_c=3.4,
            )
        )

    db.commit()
