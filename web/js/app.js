// Page logic. Uses the functions from api.js.
const TOKEN_KEY = "seatdesk_token";

const loginForm = document.getElementById("login-form");
const searchForm = document.getElementById("search-form");
const originInput = document.getElementById("origin");
const destinationInput = document.getElementById("destination");
const maxFareInput = document.getElementById("max-fare");
const messageEl = document.getElementById("message");
const tripList = document.getElementById("trip-list");

// Query string of the last search the user started; a reload after booking reuses it.
let lastQuery = "";

function showMessage(text) {
  messageEl.textContent = text;
}

function detailText(body, fallback) {
  return body && typeof body.detail === "string" ? body.detail : fallback;
}

function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch (err) {
    return null;
  }
}

// ---------- Rendering (createElement / appendChild / textContent only) ----------

function addLine(card, text) {
  const p = document.createElement("p");
  p.textContent = text;
  card.appendChild(p);
}

function renderTrips(items) {
  tripList.textContent = "";

  if (items.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "No trips found";
    tripList.appendChild(empty);
    return;
  }

  items.forEach(function (trip) {
    const card = document.createElement("article");
    card.className = "trip-card";

    const title = document.createElement("h3");
    title.textContent = trip.origin + " to " + trip.destination;
    card.appendChild(title);

    addLine(card, trip.operator + " - " + trip.bus_type);
    addLine(card, trip.departure_at);
    addLine(card, "INR " + trip.fare_inr);
    addLine(card, trip.seats_left + " seats left");

    const button = document.createElement("button");
    button.className = "book-btn";
    button.setAttribute("data-trip-id", String(trip.id));
    button.textContent = "Book 1 seat";
    card.appendChild(button);

    tripList.appendChild(card);
  });
}

// ---------- Search ----------

function buildQuery() {
  const parts = [];
  const origin = originInput.value.trim();
  const destination = destinationInput.value.trim();
  const maxFare = maxFareInput.value.trim();
  if (origin !== "") parts.push("origin=" + encodeURIComponent(origin));
  if (destination !== "") parts.push("destination=" + encodeURIComponent(destination));
  if (maxFare !== "") parts.push("max_fare=" + encodeURIComponent(maxFare));
  return parts.length ? "?" + parts.join("&") : "";
}

// announce is true for a search the user started (page load or submit),
// false for the reload that follows a booking, which must leave #message alone.
function loadTrips(queryString, announce) {
  return apiGetTrips(queryString)
    .then(function (result) {
      if (!result.ok) {
        showMessage(detailText(result.body, "Search failed"));
        return;
      }
      renderTrips(result.body.items);
      if (announce) {
        showMessage(result.body.total + " trips found");
      }
    })
    .catch(function () {
      showMessage("Could not reach SeatDesk");
    });
}

function runSearch() {
  const maxFare = maxFareInput.value.trim();
  if (maxFare !== "" && !/^[1-9][0-9]*$/.test(maxFare)) {
    showMessage("Max fare must be a positive whole number");
    return;
  }
  lastQuery = buildQuery();
  loadTrips(lastQuery, true);
}

searchForm.addEventListener("submit", function (event) {
  event.preventDefault();
  runSearch();
});

// ---------- Sign-in ----------

loginForm.addEventListener("submit", function (event) {
  event.preventDefault();
  const email = document.getElementById("email").value.trim();
  const password = document.getElementById("password").value;

  apiLogin(email, password)
    .then(function (result) {
      if (result.ok) {
        localStorage.setItem(TOKEN_KEY, result.body.access_token);
        showMessage("Logged in as " + email);
        loadMyBookings();
      } else {
        showMessage(detailText(result.body, "Login failed"));
      }
    })
    .catch(function () {
      showMessage("Could not reach SeatDesk");
    });
});

// ---------- Register ----------

document.getElementById("register-btn").addEventListener("click", function () {
  const email = document.getElementById("email").value.trim();
  const password = document.getElementById("password").value;
  if (email === "" || password.length < 8) {
    showMessage("Enter an email and a password of at least 8 characters");
    return;
  }
  // The name is taken from the part of the email before the @.
  apiRegister(email, password, email.split("@")[0])
    .then(function (result) {
      if (result.status === 201) {
        localStorage.setItem(TOKEN_KEY, result.body.access_token);
        showMessage("Registered and logged in as " + email);
        loadMyBookings();
      } else {
        showMessage(detailText(result.body, "Registration failed"));
      }
    })
    .catch(function () {
      showMessage("Could not reach SeatDesk");
    });
});

// ---------- Booking (one delegated listener on #trip-list) ----------

tripList.addEventListener("click", function (event) {
  const target = event.target;
  if (!target.classList || !target.classList.contains("book-btn")) {
    return;
  }

  const token = getToken();
  if (!token) {
    showMessage("Please log in first");
    return;
  }

  const tripId = Number(target.getAttribute("data-trip-id"));

  apiCreateBooking(tripId, token)
    .then(function (result) {
      if (result.status === 201) {
        showMessage(
          "Seat held: booking #" + result.body.id + ", INR " + result.body.amount_inr
        );
        loadMyBookings();
        return loadTrips(lastQuery, false);
      }
      showMessage(detailText(result.body, "Booking failed"));
    })
    .catch(function () {
      showMessage("Could not reach SeatDesk");
    });
});
// ---------- My bookings: pay and cancel ----------

const myBookings = document.getElementById("my-bookings");

// ---------- Time reference and refund preview ----------
// The desk's fixed clock (same value as the server's DESK_NOW). Only used to
// PREVIEW the refund; the server calculates the real refund when you cancel.
const DESK_NOW = "2026-12-01 09:00:00";

document.getElementById("desk-clock").textContent =
  "Desk clock: " + DESK_NOW +
  " | Refund if cancelled: 24h or more before departure 90%, 12h to 24h 50%, under 12h 0%";

function hoursUntil(departureAt) {
  const dep = new Date(departureAt.replace(" ", "T") + "Z");
  const now = new Date(DESK_NOW.replace(" ", "T") + "Z");
  return (dep - now) / 3600000;
}

function refundPreview(booking, hours) {
  if (booking.status === "held") {
    return { pct: 0, refund: 0 };
  }
  const pct = hours >= 24 ? 90 : hours >= 12 ? 50 : 0;
  return { pct: pct, refund: Math.floor((booking.amount_inr * pct) / 100) };
}

// Trip departure times do not change, so each trip is fetched once.
const tripCache = {};
function getTripCached(tripId) {
  if (!tripCache[tripId]) {
    tripCache[tripId] = apiGetTrip(tripId).then(function (result) {
      return result.ok ? result.body : null;
    });
  }
  return tripCache[tripId];
}

function addRefundNote(row, booking) {
  const note = document.createElement("small");
  note.className = "booking-note";
  note.textContent = "Checking departure time...";
  row.appendChild(note);

  getTripCached(booking.trip_id)
    .then(function (trip) {
      if (!trip) {
        note.textContent = "";
        return;
      }
      const hours = hoursUntil(trip.departure_at);
      const preview = refundPreview(booking, hours);
      const heldText = booking.status === "held" ? " (held, never charged)" : "";
      note.textContent =
        "Departs " + trip.departure_at + " - " + hours.toFixed(1) +
        " h after the desk clock. Refund if cancelled now: INR " +
        preview.refund + " (" + preview.pct + "%)" + heldText;
    })
    .catch(function () {
      note.textContent = "";
    });
}

function renderMyBookings(items) {
  myBookings.textContent = "";
  if (items.length === 0) {
    const none = document.createElement("p");
    none.className = "empty-note";
    none.textContent = "No bookings yet";
    myBookings.appendChild(none);
    return;
  }

  // Newest first.
  items.slice().reverse().forEach(function (b) {
    const row = document.createElement("div");
    row.className = "booking-row";

    const info = document.createElement("span");
    info.className = "booking-info";
    info.textContent =
      "Booking #" + b.id + " - Trip " + b.trip_id + " - " + b.seats +
      " seat(s) - INR " + b.amount_inr;
    row.appendChild(info);

    const badge = document.createElement("span");
    badge.className = "status-badge status-" + b.status;
    badge.textContent = b.status;
    row.appendChild(badge);

    if (b.status === "held") {
      const pay = document.createElement("button");
      pay.className = "pay-btn";
      pay.setAttribute("data-booking-id", String(b.id));
      pay.textContent = "Pay";
      row.appendChild(pay);
    }
    if (b.status === "held" || b.status === "confirmed") {
      const cancel = document.createElement("button");
      cancel.className = "cancel-btn";
      cancel.setAttribute("data-booking-id", String(b.id));
      cancel.textContent = "Cancel";
      row.appendChild(cancel);
    }
     if (b.status === "held" || b.status === "confirmed") {
      addRefundNote(row, b);
    }
    myBookings.appendChild(row);
  });
}

 // ---------- Logout ----------

const logoutBtn = document.getElementById("logout-btn");

// The Logout button is visible only while a token is stored.
function updateLogoutButton() {
  logoutBtn.hidden = !getToken();
}

logoutBtn.addEventListener("click", function () {
  localStorage.removeItem(TOKEN_KEY);
  document.getElementById("password").value = "";
  showMessage("Logged out");
  loadMyBookings();
});


// Never touches #message, so a success message written by a booking stays visible.
function loadMyBookings() {
  updateLogoutButton();
  const token = getToken();
  if (!token) {
    myBookings.textContent = "Sign in to see your bookings";
    return Promise.resolve();
  }
  return apiMyBookings(token)
    .then(function (result) {
      if (result.ok) {
        renderMyBookings(result.body.items);
      } else {
        myBookings.textContent = "Sign in as a passenger to see your bookings";
      }
    })
    .catch(function () {
      myBookings.textContent = "Could not reach SeatDesk";
    });
}

// One delegated listener for the Pay and Cancel buttons.
myBookings.addEventListener("click", function (event) {
  const target = event.target;
  if (!target.classList) return;
  const isPay = target.classList.contains("pay-btn");
  const isCancel = target.classList.contains("cancel-btn");
  if (!isPay && !isCancel) return;

  const token = getToken();
  if (!token) {
    showMessage("Please log in first");
    return;
  }
  const bookingId = target.getAttribute("data-booking-id");

  apiBookingAction(bookingId, isPay ? "pay" : "cancel", token)
    .then(function (result) {
      if (result.ok && isPay) {
        showMessage("Booking #" + bookingId + " paid and confirmed");
      } else if (result.ok) {
        showMessage(
          "Booking #" + bookingId + " cancelled. Refund: INR " + result.body.refund_inr
        );
      } else {
        showMessage(detailText(result.body, "Action failed"));
      }
      loadMyBookings();
      loadTrips(lastQuery, false);
    })
    .catch(function () {
      showMessage("Could not reach SeatDesk");
    });
});

// ---------- Page load ----------

runSearch();
loadMyBookings();
