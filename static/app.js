const formatMoney = (amount) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(amount);

const formatDuration = (seconds) => {
  const total = Math.max(0, Math.floor(seconds || 0));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const remainder = total % 60;
  const paddedMinutes = String(minutes).padStart(2, "0");
  const paddedSeconds = String(remainder).padStart(2, "0");
  return hours
    ? `${hours}:${paddedMinutes}:${paddedSeconds}`
    : `${paddedMinutes}:${paddedSeconds}`;
};

const formatDistance = (meters) =>
  meters < 1000
    ? `${Math.round(meters)} m`
    : `${(meters / 1000).toFixed(1)} km`;

const formatDate = (value) =>
  new Date(value).toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });

const request = async (url, options = {}) => {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "Something went wrong. Please try again.");
  }
  return data;
};

const toast = document.querySelector("#toast");
let toastTimeout;
const showToast = (message) => {
  toast.textContent = message;
  toast.classList.add("visible");
  window.clearTimeout(toastTimeout);
  toastTimeout = window.setTimeout(() => toast.classList.remove("visible"), 3200);
};

const createEmptyState = (title, message) => {
  const empty = document.createElement("div");
  empty.className = "empty-state";
  const heading = document.createElement("strong");
  heading.textContent = title;
  const description = document.createElement("span");
  description.textContent = message;
  empty.append(heading, description);
  return empty;
};

const createRideRow = (ride) => {
  const row = document.createElement("article");
  row.className = "ride-row";

  const icon = document.createElement("span");
  icon.className = "ride-date-icon";
  icon.setAttribute("aria-hidden", "true");
  icon.textContent = "↗";

  const copy = document.createElement("div");
  copy.className = "ride-copy";
  const date = document.createElement("strong");
  date.textContent = formatDate(ride.startedAt);
  const description = document.createElement("small");
  description.textContent = `${formatDistance(ride.distanceMeters)}  ·  ${ride.eventCount} jhatkas  ·  ${formatDuration(ride.duration)}`;
  copy.append(date, description);

  const total = document.createElement("strong");
  total.className = "ride-row-total";
  total.textContent = formatMoney(ride.protestTotal);

  const open = document.createElement("button");
  open.className = "ride-open";
  open.type = "button";
  open.textContent = "View →";
  open.addEventListener("click", () => openRideDetails(ride.id));

  row.append(icon, copy, total, open);
  return row;
};

const recentRides = document.querySelector("#recent-rides");
const allRides = document.querySelector("#all-rides");
let selectedRideId = null;
let stoppingRide = false;
let lastSessionError = "";
let lastPollError = "";
let isRefreshing = false;
let locationWatchId = null;
let locationWatchAttempted = false;
let locationStatusOverride = "";
let motionTrackingAttempted = false;
let motionStatusOverride = "";
let motionListener = null;
let motionFlushTimer = null;
let motionFlushPending = false;
let motionFlushPromise = Promise.resolve();
let motionStartedAt = 0;
let gravityEstimate = null;
let motionSamples = [];

const STANDARD_GRAVITY = 9.80665;

const stopLocationTracking = () => {
  if (locationWatchId !== null) {
    navigator.geolocation.clearWatch(locationWatchId);
  }
  locationWatchId = null;
  locationWatchAttempted = false;
  locationStatusOverride = "";
};

const startLocationTracking = () => {
  if (locationWatchAttempted) return;
  locationWatchAttempted = true;
  if (!navigator.geolocation) {
    locationStatusOverride = "Device location is not supported by this browser";
    showToast(`${locationStatusOverride}. Ride will be recorded without location.`);
    return;
  }

  locationStatusOverride = "Waiting for device location permission";
  try {
    locationWatchId = navigator.geolocation.watchPosition(
      async (position) => {
        const coordinates = position.coords;
        locationStatusOverride = "Device location active";
        try {
          await request("/api/location", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              latitude: coordinates.latitude,
              longitude: coordinates.longitude,
              altitude: coordinates.altitude,
              accuracy: coordinates.accuracy,
              speed: coordinates.speed,
              course: coordinates.heading,
            }),
          });
        } catch (error) {
          locationStatusOverride = error.message;
          showToast(error.message);
        }
      },
      (error) => {
        const message =
          error.code === error.PERMISSION_DENIED
            ? "Location permission denied"
            : error.code === error.POSITION_UNAVAILABLE
              ? "Device location is unavailable"
              : "Timed out while getting device location";
        locationStatusOverride = message;
        showToast(`${message}. Ride will continue without location.`);
      },
      { enableHighAccuracy: true, maximumAge: 5000, timeout: 15000 },
    );
  } catch (error) {
    locationStatusOverride = "Could not start device location";
    showToast(`${locationStatusOverride}: ${error.message}`);
  }
};

const requestMotionPermission = async () => {
  const motionEventType = window.DeviceMotionEvent;
  if (!motionEventType) return "unsupported";
  if (typeof motionEventType.requestPermission !== "function") return "granted";
  try {
    return await motionEventType.requestPermission();
  } catch (error) {
    return `error:${error.message}`;
  }
};

const flushMotionSamples = async () => {
  if (motionFlushPending) {
    await motionFlushPromise;
    if (motionSamples.length) await flushMotionSamples();
    return;
  }
  if (motionSamples.length === 0) return;
  const samples = motionSamples.splice(0);
  motionFlushPending = true;
  motionFlushPromise = (async () => {
    try {
      await request("/api/motion", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ samples }),
      });
      motionStatusOverride = "";
    } catch (error) {
      motionStatusOverride = error.message;
      showToast(error.message);
    } finally {
      motionFlushPending = false;
    }
  })();
  await motionFlushPromise;
};

const stopMotionTracking = () => {
  if (motionListener) {
    window.removeEventListener("devicemotion", motionListener);
  }
  if (motionFlushTimer !== null) {
    window.clearInterval(motionFlushTimer);
  }
  motionTrackingAttempted = false;
  motionListener = null;
  motionFlushTimer = null;
  motionSamples = [];
  gravityEstimate = null;
  motionStatusOverride = "";
};

const startMotionTracking = (permission) => {
  motionTrackingAttempted = true;
  if (permission !== "granted") {
    motionStatusOverride =
      permission === "unsupported"
        ? "Device motion is unavailable in this browser"
        : permission === "denied"
          ? "Motion sensor permission denied"
          : "Could not request motion sensor permission";
    const permissionError = permission.startsWith("error:")
      ? `: ${permission.slice("error:".length)}`
      : "";
    showToast(`${motionStatusOverride}${permissionError}. No bumps will be guessed.`);
    return;
  }

  motionStatusOverride = "Waiting for device motion";
  motionStartedAt = performance.now();
  gravityEstimate = null;
  motionListener = (event) => {
    const includedGravity = event.accelerationIncludingGravity;
    if (
      !includedGravity ||
      ![includedGravity.x, includedGravity.y, includedGravity.z].every(Number.isFinite)
    ) {
      return;
    }

    const rawGravity = {
      x: includedGravity.x,
      y: includedGravity.y,
      z: includedGravity.z,
    };
    if (!gravityEstimate) {
      gravityEstimate = rawGravity;
    } else {
      const gravityWeight = 0.9;
      gravityEstimate = {
        x: gravityEstimate.x * gravityWeight + rawGravity.x * (1 - gravityWeight),
        y: gravityEstimate.y * gravityWeight + rawGravity.y * (1 - gravityWeight),
        z: gravityEstimate.z * gravityWeight + rawGravity.z * (1 - gravityWeight),
      };
    }

    const acceleration = event.acceleration;
    const hasLinearAcceleration =
      acceleration &&
      [acceleration.x, acceleration.y, acceleration.z].every(Number.isFinite);
    const linearAcceleration = hasLinearAcceleration
      ? { x: acceleration.x, y: acceleration.y, z: acceleration.z }
      : {
          x: includedGravity.x - gravityEstimate.x,
          y: includedGravity.y - gravityEstimate.y,
          z: includedGravity.z - gravityEstimate.z,
        };
    const gravityMagnitude = Math.hypot(
      gravityEstimate.x,
      gravityEstimate.y,
      gravityEstimate.z,
    );
    if (gravityMagnitude < 1) return;

    const verticalAcceleration =
      (linearAcceleration.x * gravityEstimate.x +
        linearAcceleration.y * gravityEstimate.y +
        linearAcceleration.z * gravityEstimate.z) /
      gravityMagnitude;
    const rotationRate = event.rotationRate || {};
    const toRadiansPerSecond = (value) =>
      Number.isFinite(value) ? (value * Math.PI) / 180 : 0;

    motionSamples.push({
      elapsedTime: Math.max(0, (event.timeStamp - motionStartedAt) / 1000),
      userAccelerationX: linearAcceleration.x / STANDARD_GRAVITY,
      userAccelerationY: linearAcceleration.y / STANDARD_GRAVITY,
      userAccelerationZ: linearAcceleration.z / STANDARD_GRAVITY,
      gravityX: gravityEstimate.x / STANDARD_GRAVITY,
      gravityY: gravityEstimate.y / STANDARD_GRAVITY,
      gravityZ: gravityEstimate.z / STANDARD_GRAVITY,
      rotationX: toRadiansPerSecond(rotationRate.beta),
      rotationY: toRadiansPerSecond(rotationRate.gamma),
      rotationZ: toRadiansPerSecond(rotationRate.alpha),
      pitch: 0,
      roll: 0,
      yaw: 0,
      verticalAcceleration,
    });
    if (motionSamples.length >= 64) void flushMotionSamples();
  };
  window.addEventListener("devicemotion", motionListener, { passive: true });
  motionFlushTimer = window.setInterval(() => void flushMotionSamples(), 250);
};

const renderRides = (rides) => {
  recentRides.replaceChildren();
  allRides.replaceChildren();

  if (!rides.length) {
    recentRides.append(
      createEmptyState(
        "No saved rides just yet",
        "Start your first ride and the paper trail will show up here.",
      ),
    );
    allRides.append(
      createEmptyState(
        "No rides in the ledger",
        "Take a ride to get your history started.",
      ),
    );
  } else {
    rides.slice(0, 3).forEach((ride) => recentRides.append(createRideRow(ride)));
    rides.forEach((ride) => allRides.append(createRideRow(ride)));
  }

  document.querySelector("#history-count").textContent =
    `${rides.length} ${rides.length === 1 ? "RECORD" : "RECORDS"}`;
};

const renderStatus = (status) => {
  const recording = status.state === "recording";
  if (!recording) stoppingRide = false;

  document.querySelector("#stat-total").textContent = formatMoney(status.totalClaimed);
  document.querySelector("#stat-rides").textContent = status.rideCount;
  document.querySelector("#stat-events").textContent = status.totalEvents;
  document.querySelector("#receipt-total").textContent = formatMoney(
    recording ? status.protestTotal : status.totalClaimed,
  );
  document.querySelector("#receipt-caption").textContent = recording
    ? "THIS RIDE'S BUMP BILL"
    : "YOUR ALL-TIME BUMP BILL";
  document.querySelector("#receipt-rides").textContent =
    `${status.rideCount} ${status.rideCount === 1 ? "ride" : "rides"}`;
  document.querySelector("#receipt-events").textContent =
    `${status.totalEvents} jhatkas`;
  document.querySelector("#history-total").textContent = formatMoney(status.totalClaimed);
  document.querySelector("#history-summary").textContent =
    `${status.rideCount} ${status.rideCount === 1 ? "ride" : "rides"} · ${status.totalEvents} jhatkas`;

  document.querySelector("#live-time").textContent = formatDuration(
    recording ? status.elapsedTime : 0,
  );
  document.querySelector("#live-distance").textContent = formatDistance(
    recording ? status.distanceMeters : 0,
  );
  document.querySelector("#live-events").textContent = recording
    ? status.eventCount
    : "0";
  document.querySelector("#sample-rate").textContent =
    `${Math.round(status.estimatedSampleRate)} Hz`;
  document.querySelector("#sensor-status").textContent = [
    motionStatusOverride || status.motionStatus,
    locationStatusOverride || status.locationStatus,
  ].join(" · ");
  const currentLocation = status.currentLocation;
  document.querySelector("#location-label").textContent = recording
    ? currentLocation
      ? `${currentLocation.latitude.toFixed(4)}, ${currentLocation.longitude.toFixed(4)}`
      : locationStatusOverride || "WAITING FOR LOCATION"
    : "DEVICE LOCATION OFF";

  document.querySelector("#ride-state").textContent = stoppingRide
    ? "WRAPPING UP YOUR RIDE"
    : recording
      ? status.isCalibrating
        ? "CALIBRATING YOUR RIDE"
        : "RIDE IN PROGRESS"
      : "READY WHEN YOU ARE";
  document.querySelector("#ride-description").textContent = stoppingRide
    ? "Saving your ride and adding it to your ledger."
    : recording
      ? "Your ride is being recorded. Please stay focused on the road."
      : "Start a ride to keep a live tally of every little jhatka.";
  document.querySelector("#ride-button-label").textContent = stoppingRide
    ? "Saving ride…"
    : recording
      ? "Stop and save ride"
      : "Start a ride";
  document.querySelector("#ride-button-symbol").textContent = recording ? "■" : "+";
  document.querySelector("#ride-toggle").disabled = stoppingRide;
  document.querySelector("#recording-dot").classList.toggle("is-active", recording);
  document.querySelector(".hero-card").classList.toggle("is-recording", recording);
  document.querySelector("#live-badge").classList.toggle("is-active", recording);
  document.querySelector("#live-badge").innerHTML = recording
    ? "<span></span> RECORDING"
    : "<span></span> STANDING BY";

  if (status.errorMessage && status.errorMessage !== lastSessionError) {
    lastSessionError = status.errorMessage;
    showToast(status.errorMessage);
  }
  if (status.persistenceError) showToast(status.persistenceError);
};

const refreshDashboard = async () => {
  if (isRefreshing) return;
  isRefreshing = true;
  try {
    const [status, history] = await Promise.all([
      request("/api/status"),
      request("/api/rides"),
    ]);
    renderStatus(status);
    if (status.state === "recording" && !locationWatchAttempted && !stoppingRide) {
      startLocationTracking();
    } else if (status.state === "idle" && locationWatchAttempted) {
      stopLocationTracking();
    }
    if (status.state === "recording" && !motionTrackingAttempted && !stoppingRide) {
      const motionEventType = window.DeviceMotionEvent;
      if (!motionEventType || typeof motionEventType.requestPermission !== "function") {
        startMotionTracking(motionEventType ? "granted" : "unsupported");
      }
    } else if (status.state === "idle" && motionTrackingAttempted) {
      stopMotionTracking();
    }
    renderRides(history.rides);
    lastPollError = "";
  } catch (error) {
    if (error.message !== lastPollError) {
      showToast(error.message);
      lastPollError = error.message;
    }
  } finally {
    isRefreshing = false;
  }
};

const closeRideDialog = () => document.querySelector("#ride-dialog").close();

const openRideDetails = async (rideId) => {
  try {
    const ride = await request(`/api/rides/${encodeURIComponent(rideId)}`);
    selectedRideId = ride.id;
    document.querySelector("#dialog-title").textContent = formatDate(ride.startedAt);
    document.querySelector("#dialog-total").textContent = formatMoney(ride.protestTotal);

    const metrics = document.querySelector("#dialog-metrics");
    metrics.replaceChildren();
    [
      ["DISTANCE", formatDistance(ride.distanceMeters)],
      ["DURATION", formatDuration(ride.duration)],
      ["JHATKAS", String(ride.eventCount)],
    ].forEach(([label, value]) => {
      const metric = document.createElement("div");
      metric.className = "dialog-metric";
      const title = document.createElement("span");
      title.textContent = label;
      const result = document.createElement("strong");
      result.textContent = value;
      metric.append(title, result);
      metrics.append(metric);
    });

    const events = document.querySelector("#dialog-events");
    events.replaceChildren();
    const eventsTitle = document.createElement("p");
    eventsTitle.className = "dialog-events-title";
    eventsTitle.textContent = "DETECTED JHATKAS";
    events.append(eventsTitle);
    if (!ride.events.length) {
      const empty = document.createElement("div");
      empty.className = "no-events";
      empty.textContent = "No jhatkas detected on this ride.";
      events.append(empty);
    } else {
      ride.events.forEach((event) => {
        const row = document.createElement("div");
        row.className = "event-row";
        const severity = document.createElement("span");
        severity.className = "event-severity";
        severity.textContent = event.severity;
        const details = document.createElement("span");
        details.textContent = `${formatDuration(event.elapsedTime)} · score ${event.impactScore}`;
        row.append(severity, details);
        events.append(row);
      });
    }

    document.querySelector("#ride-dialog").showModal();
  } catch (error) {
    showToast(error.message);
  }
};

document.querySelectorAll("[data-view]").forEach((button) => {
  button.addEventListener("click", () => {
    const view = button.dataset.view;
    document.querySelector("#overview-view").classList.toggle("hidden", view !== "overview");
    document.querySelector("#history-view").classList.toggle("hidden", view !== "history");
    document.querySelectorAll(".nav-link").forEach((link) => {
      link.classList.toggle("active", link.dataset.view === view);
    });
    document.querySelector("#breadcrumb-view").textContent =
      view === "overview" ? "Overview" : "Ride history";
    window.scrollTo({ top: 0, behavior: "smooth" });
  });
});

document.querySelector("#ride-toggle").addEventListener("click", async () => {
  const recording = document.querySelector("#ride-button-symbol").textContent === "■";
  const button = document.querySelector("#ride-toggle");
  button.disabled = true;
  try {
    if (recording) {
      stoppingRide = true;
      await flushMotionSamples();
      await request("/api/rides/stop", { method: "POST" });
      stopMotionTracking();
      stopLocationTracking();
    } else {
      const motionPermission = requestMotionPermission();
      await request("/api/rides/start", { method: "POST" });
      const permission = await motionPermission;
      startMotionTracking(permission);
      startLocationTracking();
    }
    await refreshDashboard();
  } catch (error) {
    if (recording) stoppingRide = false;
    showToast(error.message);
  } finally {
    button.disabled = stoppingRide;
  }
});

document.querySelector("#dialog-close").addEventListener("click", closeRideDialog);
document.querySelector("#dialog-close-footer").addEventListener("click", closeRideDialog);
document.querySelector("#dialog-delete").addEventListener("click", async (event) => {
  if (!selectedRideId || !window.confirm("Delete this ride and its saved CSV files?")) return;
  const button = event.currentTarget;
  button.disabled = true;
  try {
    await request(`/api/rides/${encodeURIComponent(selectedRideId)}`, {
      method: "DELETE",
    });
    closeRideDialog();
    showToast("Ride deleted from your history.");
    await refreshDashboard();
  } catch (error) {
    showToast(error.message);
  } finally {
    button.disabled = false;
  }
});

document.querySelector("#ride-dialog").addEventListener("click", (event) => {
  if (event.target === event.currentTarget) closeRideDialog();
});

refreshDashboard();
window.setInterval(refreshDashboard, 1000);
