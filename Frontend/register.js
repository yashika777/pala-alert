import { CONFIG } from "./config.js";

const $ = id => document.getElementById(id);
const message = $("message");

let newFarmerId = null;

async function api(path, options = {}) {
  const response = await fetch(`${CONFIG.API_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {})
    }
  });

  const data = await response.json();

  if (!response.ok || data.ok === false) {
    throw new Error(data.error || `Request failed (${response.status})`);
  }

  return data;
}

$("farmerForm").addEventListener("submit", async event => {
  event.preventDefault();

  const button = $("farmerSubmit");
  button.disabled = true;
  message.textContent = "Registering farmer...";

  try {
    const result = await api("/farmers", {
      method: "POST",
      body: JSON.stringify({
        name: $("farmerName").value.trim(),
        language: $("language").value,
        labour_units: Number($("labour").value)
      })
    });

    newFarmerId = result.farmer.farmer_id;

    if (!newFarmerId) {
      throw new Error("Registration succeeded but no farmer ID was returned.");
    }

    localStorage.setItem("pala_farmer_id", newFarmerId);

    $("farmerSection").classList.add("hidden");
    $("fieldSection").classList.remove("hidden");

    message.textContent = `Farmer registered successfully. Your farmer ID is ${newFarmerId}. Now register your first field.`;
  } catch (error) {
    message.textContent = `Registration failed: ${error.message}`;
    button.disabled = false;
  }
});

$("locationBtn").addEventListener("click", () => {
  if (!navigator.geolocation) {
    message.textContent = "Location is not supported by this browser. Enter coordinates manually.";
    return;
  }

  message.textContent = "Getting your field location...";

  navigator.geolocation.getCurrentPosition(
    position => {
      $("lat").value = position.coords.latitude.toFixed(6);
      $("lon").value = position.coords.longitude.toFixed(6);
      message.textContent = "Location filled. Check that this is your field's location.";
    },
    error => {
      message.textContent = `Could not get location: ${error.message}. Enter coordinates manually.`;
    },
    { enableHighAccuracy: true, timeout: 10000 }
  );
});

$("fieldForm").addEventListener("submit", async event => {
  event.preventDefault();

  if (!newFarmerId) {
    message.textContent = "Register the farmer first.";
    return;
  }

  const button = $("fieldSubmit");
  button.disabled = true;
  message.textContent = "Saving field...";

  try {
    await api(`/farmers/${encodeURIComponent(newFarmerId)}/fields`, {
      method: "POST",
      body: JSON.stringify({
        name: $("fieldName").value.trim(),
        crop: $("crop").value,
        stage: $("stage").value,
        area_acres: Number($("area").value),
        lat: Number($("lat").value),
        lon: Number($("lon").value),
        low_lying: $("lowLying").checked
      })
    });

    message.textContent = "Field saved successfully. Opening your dashboard...";
    window.location.href = "dashboard.html";
  } catch (error) {
    message.textContent = `Field could not be saved: ${error.message}. Your farmer profile is already registered. You can correct the field details and try again.`;
    button.disabled = false;
  }
});
