"""What lifetime access means in THIS app (Lifetime.py is the same in every app; this file is the app's own).

    APP_NAME   shown on the offer and on the Stripe receipt
    FREE       what everyone gets (shown on the offer, so people see what they keep)
    PAID       what the one-time price unlocks (shown on the offer); keep each line short
    PRICE      the one-time price in US dollars
    CAPS       fair-use limits for lifetime buyers per month (not used here)
The server checks both paid limits: Drafts.limit (dated drafts per song) and Together.seats (co-writers per song).
Never for sale: bananas, ranking, the Spotlight, reviews, the challenge, reading or downloading your own words.
"""
APP_NAME = "Yabanana"
FREE = [
    "Writing, sharing, reviews and the weekly challenge",
    "All 12 beats, rhymes and word banks",
    "Writing together with 1 other person per song",
    "12 dated drafts per song, and every download",
    "Recording takes on your own device",
]
PAID = [
    "200 dated drafts per song instead of 12",
    "3 co-writers per song instead of 1",
    "No effect on bananas or charts: those can't be bought",
]
PRICE = 9
CAPS = {}
FREE_CAPS = {}
