// API base address and the functions that call fetch.
// Every function returns a Promise of { ok, status, body } so app.js can chain on it.
const API_BASE = "http://127.0.0.1:8000";

function parseResponse(res) {
  return res.json().then(function (body) {
    return { ok: res.ok, status: res.status, body: body };
  });
}

function apiGetTrips(queryString) {
  return fetch(API_BASE + "/trips" + queryString).then(parseResponse);
}

function apiLogin(email, password) {
  return fetch(API_BASE + "/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: email, password: password }),
  }).then(parseResponse);
}

function apiCreateBooking(tripId, token) {
  return fetch(API_BASE + "/bookings", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: "Bearer " + token,
    },
    body: JSON.stringify({ trip_id: tripId, seats: 1 }),
  }).then(parseResponse);
}

function apiRegister(email, password, fullName) {
  return fetch(API_BASE + "/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: email, password: password, full_name: fullName }),
  }).then(parseResponse);
}

function apiMyBookings(token) {
  return fetch(API_BASE + "/bookings?limit=50", {
    headers: { Authorization: "Bearer " + token },
  }).then(parseResponse);
}

// action is "pay" or "cancel"
function apiBookingAction(bookingId, action, token) {
  return fetch(API_BASE + "/bookings/" + bookingId + "/" + action, {
    method: "POST",
    headers: { Authorization: "Bearer " + token },
  }).then(parseResponse);
}

function apiGetTrip(tripId) {
  return fetch(API_BASE + "/trips/" + tripId).then(parseResponse);
}