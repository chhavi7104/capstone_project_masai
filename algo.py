"""SeatDesk algorithms toolkit (standard library only)."""


def merge_sorted(a, b, key=lambda x: x):
    """Merge two sorted lists with two pointers, O(n + m). Ties take from a."""
    merged = []
    i = j = 0
    while i < len(a) and j < len(b):
        if key(a[i]) <= key(b[j]):
            merged.append(a[i])
            i += 1
        else:
            merged.append(b[j])
            j += 1
    merged.extend(a[i:])
    merged.extend(b[j:])
    return merged


def second_highest_fare(fares):
    """Second-largest distinct value, or None. One pass, no sorting, O(n)."""
    largest = None
    second = None
    for fare in fares:
        if largest is None or fare > largest:
            second = largest
            largest = fare
        elif fare != largest and (second is None or fare > second):
            second = fare
    return second


def duplicate_bookings(bookings):
    """Sorted list of (passenger_id, trip_id) pairs occurring more than once. O(n)."""
    counts = {}
    for booking in bookings:
        pair = (booking["passenger_id"], booking["trip_id"])
        counts[pair] = counts.get(pair, 0) + 1
    return sorted(pair for pair, n in counts.items() if n > 1)


def pairs_for_budget_nested(fares, budget):
    """Return (pairs, comparisons). Two nested loops, O(n^2)."""
    pairs = []
    comparisons = 0
    for i in range(len(fares)):
        for j in range(i + 1, len(fares)):
            comparisons += 1
            if fares[i] + fares[j] == budget:
                pairs.append((i, j))
    return pairs, comparisons


def pairs_for_budget_hashed(fares, budget):
    """Return (pairs, lookups). One dictionary lookup per fare, O(n)."""
    seen = {}
    pairs = []
    lookups = 0
    for j, fare in enumerate(fares):
        lookups += 1
        for i in seen.get(budget - fare, []):
            pairs.append((i, j))
        seen.setdefault(fare, []).append(j)
    pairs.sort()
    return pairs, lookups
