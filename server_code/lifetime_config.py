"""What lifetime access means in THIS app (Lifetime.py is the same in every app; this file is the app's own).

    APP_NAME   shown on the offer and on the Stripe receipt
    FREE       what everyone gets (shown on the offer, so people see what they keep)
    PAID       what the one-time price unlocks (shown on the offer); keep each line short
    PRICE      the one-time price in US dollars
    CAPS       fair-use limits for lifetime buyers per month (not used here)
    LEADER*    the second one-time price: the Leader pack for workshop rooms (it includes everything in PAID)
The server checks the paid limits: Drafts.limit (dated drafts per song), Together.seats (co-writers per song), Songs.pack_open
(beats of the paid mood packs) and Rooms.limits (people per room, open rooms).
Never for sale: the safety settings of a room, bananas, ranking, the Spotlight, reviews, the challenge, reading or downloading your own words.
"""
APP_NAME = "Yabanana"
FREE = [
    "Writing, sharing, reviews and the weekly challenge",
    "The 12 beats, the After Hours pack, rhymes in English and French",
    "Writing together with 1 other person per song",
    "12 dated drafts per song, and every download",
    "Takes, punch-ins, practice speed and lyric videos",
    "One workshop room for up to 8 people, with every safety setting",
]
PAID = [
    "200 dated drafts per song instead of 12",
    "3 co-writers per song instead of 1",
    "The Block Party and Thunder beat packs, 8 more beats",
    "No effect on bananas or charts: those can't be bought",
]
PRICE = 9
LEADER_PRICE = 29
LEADER = [
    "Up to 40 people in a room instead of 8",
    "Up to 10 rooms open at the same time instead of 1",
    "Everything in lifetime access",
]
LEADER_FREE = [
    "One open room for up to 8 people",
    "The word filter, hiding a verse, automatic deletion and the booklet",
]
CAPS = {}
FREE_CAPS = {}
