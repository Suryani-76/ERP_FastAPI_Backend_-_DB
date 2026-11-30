const PERSONA = "delivery";

function updateBadge() {
  const u = MilkAPI.getUser(PERSONA);
  document.getElementById("userBadge").textContent = u ? `${u.full_name}` : "Not signed in";
}

async function riderLogin() {
  try {
    const res = await MilkAPI.request("/api/delivery/auth/login", {
      method: "POST",
      body: { mobile: document.getElementById("mobile").value, otp: document.getElementById("otp").value },
    });
    MilkAPI.setToken(PERSONA, res.access_token, res.user);
    updateBadge();
    document.getElementById("authMsg").textContent = "Signed in!";
    await loadRoutes();
  } catch (e) {
    document.getElementById("authMsg").textContent = e.message;
  }
}

async function loadRoutes() {
  if (!MilkAPI.getToken(PERSONA)) return;
  const routes = await MilkAPI.request("/api/delivery/routes", { persona: PERSONA });
  document.getElementById("routesList").innerHTML = routes.length
    ? routes
        .map(
          (r) => `
      <div class="bg-white p-5 rounded-xl border border-slate-200 space-y-3">
        <div class="flex justify-between items-center">
          <div>
            <h2 class="font-bold text-base">${r.route_code} (${r.vehicle_number})</h2>
            <p class="text-xs text-slate-500">Status: <b>${r.shift_status}</b> • Cold-Chain Temp: ${r.dispatch_temp_c ?? "-"}°C • Crates: ${r.crates_issued}</p>
          </div>
          <div class="flex gap-2">
            <button onclick="startShift(${r.route_id})" class="bg-emerald-600 text-white px-3 py-1 rounded text-xs">Start Shift (3.5°C)</button>
            <button onclick="closeShift(${r.route_id}, ${r.crates_issued})" class="bg-slate-700 text-white px-3 py-1 rounded text-xs">Close Shift</button>
          </div>
        </div>
        <div class="space-y-2">
          ${r.stops
            .map(
              (s) => `
            <div class="border rounded p-3 text-xs flex flex-wrap justify-between items-center gap-2">
              <div>
                <div class="font-semibold">Stop #${s.stop_sequence}: ${s.order_number} [${s.status}]</div>
                <div class="text-slate-500">${s.address} • Slot: ${s.delivery_slot} • ₹${s.total_amount} (${s.payment_method})</div>
              </div>
              <div class="flex gap-2">
                <button onclick="deliverStop(${s.stop_id})" class="bg-sky-600 text-white px-2.5 py-1 rounded">Verify OTP & Deliver</button>
                <button onclick="failStop(${s.stop_id})" class="bg-rose-600 text-white px-2.5 py-1 rounded">Mark Failed</button>
              </div>
            </div>`
            )
            .join("")}
        </div>
      </div>`
        )
        .join("")
    : `<div class="bg-white p-5 rounded-xl border text-sm text-slate-500">No routes assigned yet. Assign orders from Admin Console.</div>`;
}

async function startShift(routeId) {
  await MilkAPI.request(`/api/delivery/routes/${routeId}/start-shift`, {
    method: "POST",
    persona: PERSONA,
    body: { dispatch_temp_c: 3.5 },
  });
  await loadRoutes();
}

async function deliverStop(stopId) {
  const otp = prompt("Enter customer 4-digit Delivery OTP:");
  if (!otp) return;
  try {
    await MilkAPI.request(`/api/delivery/stops/${stopId}/deliver`, {
      method: "POST",
      persona: PERSONA,
      body: { otp, signature_name: "Customer Verified", delivered_temp_c: 3.8 },
    });
    await loadRoutes();
  } catch (e) {
    alert(e.message);
  }
}

async function failStop(stopId) {
  const reason = prompt("Reason (customer_absent, address_issue, vehicle_issue, leakage_damage, route_delay):", "customer_absent");
  if (!reason) return;
  try {
    await MilkAPI.request(`/api/delivery/stops/${stopId}/fail`, {
      method: "POST",
      persona: PERSONA,
      body: { reason_code: reason, notes: "Reported via rider app" },
    });
    await loadRoutes();
  } catch (e) {
    alert(e.message);
  }
}

async function closeShift(routeId, crates) {
  await MilkAPI.request(`/api/delivery/routes/${routeId}/close-shift`, {
    method: "POST",
    persona: PERSONA,
    body: { crates_returned: crates, cash_handed_over: 0 },
  });
  await loadRoutes();
}

updateBadge();
loadRoutes();
