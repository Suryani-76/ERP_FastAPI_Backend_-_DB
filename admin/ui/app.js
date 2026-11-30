const PERSONA = "admin";

function updateBadge() {
  const u = MilkAPI.getUser(PERSONA);
  document.getElementById("userBadge").textContent = u ? `${u.full_name}` : "Not signed in";
}

async function adminLogin() {
  try {
    const res = await MilkAPI.request("/api/admin/auth/login", {
      method: "POST",
      body: { mobile: document.getElementById("mobile").value, otp: document.getElementById("otp").value },
    });
    MilkAPI.setToken(PERSONA, res.access_token, res.user);
    updateBadge();
    document.getElementById("authMsg").textContent = "Signed in!";
    await loadAdminData();
  } catch (e) {
    document.getElementById("authMsg").textContent = e.message;
  }
}

async function loadAdminData() {
  if (!MilkAPI.getToken(PERSONA)) return;
  const kpi = await MilkAPI.request("/api/admin/dashboard", { persona: PERSONA });
  const cards = [
    ["Total Orders", kpi.total_orders],
    ["Revenue", `₹${kpi.total_revenue}`],
    ["Fill Rate", `${kpi.fill_rate_pct}%`],
    ["Near-Expiry Batches", kpi.near_expiry_batches],
  ];
  document.getElementById("kpiGrid").innerHTML = cards
    .map(
      ([label, val]) => `
    <div class="bg-white p-4 rounded-xl border border-slate-200">
      <div class="text-xs text-slate-500">${label}</div>
      <div class="text-2xl font-bold text-slate-800">${val}</div>
    </div>`
    )
    .join("");

  const orders = await MilkAPI.request("/api/admin/orders", { persona: PERSONA });
  document.getElementById("ordersList").innerHTML = orders
    .map(
      (o) => `<div class="border rounded p-2 flex justify-between">
        <span><b>#${o.id} ${o.order_number}</b> (${o.channel.toUpperCase()}) [${o.status}]</span>
        <span>₹${o.total_amount}</span>
      </div>`
    )
    .join("");

  const batches = await MilkAPI.request("/api/admin/inventory/batches", { persona: PERSONA });
  document.getElementById("batchesList").innerHTML = batches
    .map(
      (b) => `<div class="border rounded p-2 flex justify-between">
        <span><b>${b.batch_number}</b> (Exp: ${b.expiry_date}) • ${b.storage_temp_c}°C [${b.qc_status}]</span>
        <span>Avail: <b>${b.available_qty}</b> | Res: ${b.reserved_qty}</span>
      </div>`
    )
    .join("");

  const biz = await MilkAPI.request("/api/admin/b2b/businesses", { persona: PERSONA });
  document.getElementById("bizList").innerHTML = biz
    .map(
      (b) => `<div class="border rounded p-2 flex justify-between">
        <span><b>${b.legal_name}</b> (${b.tax_id}) • KYC: <b>${b.kyc_status}</b></span>
        <span>Credit: ₹${b.used_credit}/${b.credit_limit}</span>
      </div>`
    )
    .join("");

  const logs = await MilkAPI.request("/api/admin/audit-logs?limit=20", { persona: PERSONA });
  document.getElementById("auditList").innerHTML = logs
    .map((l) => `<div class="border-b pb-1"><b>${l.action}</b> on ${l.entity_type}#${l.entity_id} — ${l.details || ""}</div>`)
    .join("");
}

async function assignRoute() {
  try {
    const ids = document
      .getElementById("orderIds")
      .value.split(",")
      .map((s) => Number(s.trim()))
      .filter((n) => n > 0);
    const res = await MilkAPI.request("/api/admin/routes/assign", {
      method: "POST",
      persona: PERSONA,
      body: {
        route_code: document.getElementById("routeCode").value,
        rider_user_id: 4,
        vehicle_number: "KA-01-COLD-99",
        order_ids: ids,
      },
    });
    alert(`Assigned to ${res.route_code}`);
    await loadAdminData();
  } catch (e) {
    alert(e.message);
  }
}

updateBadge();
loadAdminData();
