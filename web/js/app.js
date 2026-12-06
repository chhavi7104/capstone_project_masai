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
      } else {
        showMessage(detailText(result.body, "Login failed"));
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
        return loadTrips(lastQuery, false);
      }
      showMessage(detailText(result.body, "Booking failed"));
    })
    .catch(function () {
      showMessage("Could not reach SeatDesk");
    });
});

// ---------- Page load ----------

runSearch();
