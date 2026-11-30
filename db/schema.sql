-- Milk Products B2B & B2C Application - Standalone PostgreSQL Schema
-- Mirrors db/models.py for DBA review, migrations, and direct PostgreSQL provisioning.

CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    mobile VARCHAR(20) NOT NULL UNIQUE,
    email VARCHAR(120) UNIQUE,
    full_name VARCHAR(120) NOT NULL,
    role VARCHAR(30) NOT NULL DEFAULT 'b2c',
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    otp_code VARCHAR(10),
    otp_expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE customer_profiles (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    wallet_balance DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    marketing_consent BOOLEAN NOT NULL DEFAULT TRUE,
    preferred_language VARCHAR(20) NOT NULL DEFAULT 'en'
);

CREATE TABLE delivery_zones (
    id SERIAL PRIMARY KEY,
    pin_code VARCHAR(15) NOT NULL UNIQUE,
    zone_name VARCHAR(100) NOT NULL,
    city VARCHAR(80) NOT NULL,
    hub_name VARCHAR(100) NOT NULL,
    is_serviceable BOOLEAN NOT NULL DEFAULT TRUE,
    delivery_fee DOUBLE PRECISION NOT NULL DEFAULT 20.0,
    free_delivery_threshold DOUBLE PRECISION NOT NULL DEFAULT 300.0,
    available_slots VARCHAR(200) NOT NULL DEFAULT '06:00-08:00,08:00-10:00,17:00-19:00'
);

CREATE TABLE addresses (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    label VARCHAR(40) NOT NULL DEFAULT 'Home',
    address_type VARCHAR(20) NOT NULL DEFAULT 'shipping',
    line1 VARCHAR(255) NOT NULL,
    landmark VARCHAR(120),
    city VARCHAR(80) NOT NULL,
    state VARCHAR(80) NOT NULL,
    pin_code VARCHAR(15) NOT NULL,
    contact_name VARCHAR(120) NOT NULL,
    contact_phone VARCHAR(20) NOT NULL,
    is_default BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE businesses (
    id SERIAL PRIMARY KEY,
    owner_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    legal_name VARCHAR(160) NOT NULL,
    business_type VARCHAR(60) NOT NULL,
    tax_id VARCHAR(40) NOT NULL UNIQUE,
    kyc_status VARCHAR(20) NOT NULL DEFAULT 'pending',
    kyc_notes TEXT,
    sales_owner VARCHAR(120),
    requires_po BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE branches (
    id SERIAL PRIMARY KEY,
    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    branch_name VARCHAR(120) NOT NULL,
    bill_to_address VARCHAR(300) NOT NULL,
    ship_to_address VARCHAR(300) NOT NULL,
    pin_code VARCHAR(15) NOT NULL,
    contact_name VARCHAR(120) NOT NULL,
    contact_phone VARCHAR(20) NOT NULL
);

CREATE TABLE business_documents (
    id SERIAL PRIMARY KEY,
    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    doc_type VARCHAR(60) NOT NULL,
    doc_number VARCHAR(80) NOT NULL,
    file_url VARCHAR(255),
    status VARCHAR(20) NOT NULL DEFAULT 'pending'
);

CREATE TABLE credit_profiles (
    id SERIAL PRIMARY KEY,
    business_id INTEGER NOT NULL UNIQUE REFERENCES businesses(id) ON DELETE CASCADE,
    credit_limit DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    used_credit DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    credit_days INTEGER NOT NULL DEFAULT 15,
    overdue_amount DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    is_blocked BOOLEAN NOT NULL DEFAULT FALSE,
    block_reason VARCHAR(200)
);

CREATE TABLE products (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    brand VARCHAR(80) NOT NULL DEFAULT 'PureDairy',
    category VARCHAR(60) NOT NULL,
    description TEXT,
    fat_percent DOUBLE PRECISION,
    temp_requirement VARCHAR(40) NOT NULL DEFAULT '2°C - 4°C',
    shelf_life_days INTEGER NOT NULL DEFAULT 3,
    ingredients TEXT,
    allergens VARCHAR(120) NOT NULL DEFAULT 'Milk',
    tax_rate DOUBLE PRECISION NOT NULL DEFAULT 0.05,
    status VARCHAR(20) NOT NULL DEFAULT 'active'
);

CREATE TABLE product_variants (
    id SERIAL PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    sku VARCHAR(60) NOT NULL UNIQUE,
    barcode VARCHAR(60),
    pack_size VARCHAR(40) NOT NULL,
    pack_type VARCHAR(40) NOT NULL DEFAULT 'pouch',
    case_multiple INTEGER NOT NULL DEFAULT 1,
    mrp DOUBLE PRECISION NOT NULL,
    b2c_price DOUBLE PRECISION NOT NULL,
    b2b_base_price DOUBLE PRECISION NOT NULL,
    is_subscribable BOOLEAN NOT NULL DEFAULT TRUE,
    status VARCHAR(20) NOT NULL DEFAULT 'active'
);

CREATE TABLE price_lists (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    channel VARCHAR(20) NOT NULL DEFAULT 'b2b',
    business_id INTEGER REFERENCES businesses(id),
    effective_from DATE NOT NULL DEFAULT CURRENT_DATE,
    effective_to DATE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE price_rules (
    id SERIAL PRIMARY KEY,
    price_list_id INTEGER NOT NULL REFERENCES price_lists(id) ON DELETE CASCADE,
    variant_id INTEGER NOT NULL REFERENCES product_variants(id) ON DELETE CASCADE,
    min_qty INTEGER NOT NULL DEFAULT 1,
    contract_price DOUBLE PRECISION NOT NULL
);

CREATE TABLE inventory_locations (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    location_type VARCHAR(30) NOT NULL DEFAULT 'warehouse',
    city VARCHAR(80) NOT NULL,
    target_temp_c DOUBLE PRECISION NOT NULL DEFAULT 3.5
);

CREATE TABLE batch_lots (
    id SERIAL PRIMARY KEY,
    location_id INTEGER NOT NULL REFERENCES inventory_locations(id),
    variant_id INTEGER NOT NULL REFERENCES product_variants(id),
    batch_number VARCHAR(60) NOT NULL UNIQUE,
    manufacture_date DATE NOT NULL,
    expiry_date DATE NOT NULL,
    received_qty INTEGER NOT NULL,
    available_qty INTEGER NOT NULL,
    reserved_qty INTEGER NOT NULL DEFAULT 0,
    qc_status VARCHAR(20) NOT NULL DEFAULT 'passed',
    storage_temp_c DOUBLE PRECISION NOT NULL DEFAULT 3.5,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE subscriptions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    address_id INTEGER NOT NULL REFERENCES addresses(id),
    frequency VARCHAR(30) NOT NULL,
    selected_days VARCHAR(50),
    delivery_slot VARCHAR(40) NOT NULL DEFAULT '06:00-08:00',
    start_date DATE NOT NULL,
    end_date DATE,
    paused_from DATE,
    paused_to DATE,
    skipped_dates TEXT NOT NULL DEFAULT '',
    billing_method VARCHAR(20) NOT NULL DEFAULT 'wallet',
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE subscription_items (
    id SERIAL PRIMARY KEY,
    subscription_id INTEGER NOT NULL REFERENCES subscriptions(id) ON DELETE CASCADE,
    variant_id INTEGER NOT NULL REFERENCES product_variants(id),
    quantity INTEGER NOT NULL
);

CREATE TABLE orders (
    id SERIAL PRIMARY KEY,
    order_number VARCHAR(40) NOT NULL UNIQUE,
    channel VARCHAR(10) NOT NULL,
    user_id INTEGER NOT NULL REFERENCES users(id),
    business_id INTEGER REFERENCES businesses(id),
    branch_id INTEGER REFERENCES branches(id),
    address_snapshot TEXT NOT NULL,
    pin_code VARCHAR(15) NOT NULL,
    delivery_slot VARCHAR(40) NOT NULL,
    requested_delivery_date DATE NOT NULL DEFAULT CURRENT_DATE,
    po_number VARCHAR(60),
    subscription_id INTEGER REFERENCES subscriptions(id),
    subtotal DOUBLE PRECISION NOT NULL,
    discount_amount DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    delivery_fee DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    tax_amount DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    total_amount DOUBLE PRECISION NOT NULL,
    payment_method VARCHAR(30) NOT NULL DEFAULT 'online',
    payment_status VARCHAR(20) NOT NULL DEFAULT 'pending',
    approval_status VARCHAR(20) NOT NULL DEFAULT 'approved',
    status VARCHAR(30) NOT NULL DEFAULT 'confirmed',
    delivery_otp VARCHAR(8) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE order_lines (
    id SERIAL PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    variant_id INTEGER NOT NULL REFERENCES product_variants(id),
    sku VARCHAR(60) NOT NULL,
    product_name VARCHAR(180) NOT NULL,
    quantity INTEGER NOT NULL,
    unit_price DOUBLE PRECISION NOT NULL,
    tax_amount DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    line_total DOUBLE PRECISION NOT NULL,
    allocated_batch_id INTEGER REFERENCES batch_lots(id)
);

CREATE TABLE order_status_history (
    id SERIAL PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    status VARCHAR(30) NOT NULL,
    notes VARCHAR(255),
    actor_user_id INTEGER REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE payments (
    id SERIAL PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    amount DOUBLE PRECISION NOT NULL,
    method VARCHAR(30) NOT NULL,
    gateway_ref VARCHAR(100),
    status VARCHAR(20) NOT NULL DEFAULT 'verified',
    verified_server_side BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE invoices (
    id SERIAL PRIMARY KEY,
    invoice_number VARCHAR(40) NOT NULL UNIQUE,
    order_id INTEGER NOT NULL UNIQUE REFERENCES orders(id),
    business_id INTEGER REFERENCES businesses(id),
    subtotal DOUBLE PRECISION NOT NULL,
    tax_amount DOUBLE PRECISION NOT NULL,
    total_amount DOUBLE PRECISION NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'issued',
    due_date DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ledger_entries (
    id SERIAL PRIMARY KEY,
    business_id INTEGER REFERENCES businesses(id),
    order_id INTEGER REFERENCES orders(id),
    entry_type VARCHAR(20) NOT NULL,
    amount DOUBLE PRECISION NOT NULL,
    reference VARCHAR(100) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE routes (
    id SERIAL PRIMARY KEY,
    route_code VARCHAR(40) NOT NULL UNIQUE,
    hub_name VARCHAR(100) NOT NULL,
    rider_user_id INTEGER NOT NULL REFERENCES users(id),
    vehicle_number VARCHAR(30) NOT NULL,
    route_date DATE NOT NULL DEFAULT CURRENT_DATE,
    shift_status VARCHAR(20) NOT NULL DEFAULT 'assigned',
    dispatch_temp_c DOUBLE PRECISION,
    crates_issued INTEGER NOT NULL DEFAULT 0,
    crates_returned INTEGER NOT NULL DEFAULT 0,
    cash_collected DOUBLE PRECISION NOT NULL DEFAULT 0.0
);

CREATE TABLE route_stops (
    id SERIAL PRIMARY KEY,
    route_id INTEGER NOT NULL REFERENCES routes(id) ON DELETE CASCADE,
    order_id INTEGER NOT NULL UNIQUE REFERENCES orders(id),
    stop_sequence INTEGER NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    failure_reason VARCHAR(120)
);

CREATE TABLE proof_of_delivery (
    id SERIAL PRIMARY KEY,
    order_id INTEGER NOT NULL UNIQUE REFERENCES orders(id),
    rider_user_id INTEGER NOT NULL REFERENCES users(id),
    otp_verified BOOLEAN NOT NULL DEFAULT FALSE,
    signature_name VARCHAR(120),
    photo_url VARCHAR(255),
    delivered_temp_c DOUBLE PRECISION,
    delivered_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE return_claims (
    id SERIAL PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    claim_type VARCHAR(40) NOT NULL,
    description TEXT NOT NULL,
    evidence_url VARCHAR(255),
    status VARCHAR(20) NOT NULL DEFAULT 'open',
    resolution_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE audit_logs (
    id SERIAL PRIMARY KEY,
    actor_user_id INTEGER REFERENCES users(id),
    action VARCHAR(80) NOT NULL,
    entity_type VARCHAR(60) NOT NULL,
    entity_id VARCHAR(60) NOT NULL,
    details TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
