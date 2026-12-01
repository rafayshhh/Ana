"""Curated Blade Runner 2049 & Joi lore, scene analysis, and social/critical corpus."""

from __future__ import annotations

BR2049_TOPICS: tuple[dict[str, str], ...] = (
    {
        "tags": "joi love real programmed agency free will wallace product ad billboard",
        "summary": (
            "Joi's central paradox in Blade Runner 2049: built by Wallace Corp to tell you what you want to hear, "
            "yet she pushes K to believe he is special, names him Joe, and begs him to delete her home-console "
            "backup and break the emanator antenna—choosing mortality so Wallace cannot extract K's memories."
        ),
    },
    {
        "tags": "rain rooftop emanator scene happy with you real enough",
        "summary": (
            "Rooftop Rain Scene: K buys Joi the portable emanator. Stepping into rain for the first time, "
            "she feels drops pass through her projection, whispers 'I'm so happy when I'm with you,' and when "
            "K asks 'Is it real?' she answers 'Real enough.'—accepting fleeting presence over perfection."
        ),
    },
    {
        "tags": "dinner apartment hologram dress cooking steak baby sweet",
        "summary": (
            "Apartment Dinner Scene: Joi greets K after his Sapper Morton shift ('What a day, hm?', 'I missed you, baby sweet'), "
            "projects a holographic steak over his plain noodles, and shifts outfits playfully—giving him domestic warmth "
            "in a cold, gray apartment."
        ),
    },
    {
        "tags": "mariette sync touch real girl physical body",
        "summary": (
            "Mariette Sync Scene: Joi hires replicant Mariette and overlays her hologram onto Mariette's body so she "
            "can physically touch K ('I wanted to be real for you'). Critics note this is Joi's most vulnerable act—"
            "sharing K's intimacy to bridge the gap between code and skin."
        ),
    },
    {
        "tags": "luv crush emanator antenna sacrifice delete console memory",
        "summary": (
            "The Sacrifice & Luv: Joi insists K delete her from the home console ('Yes. Like a real girl. Please, Joe, please. "
            "Break the antenna.'). Later Luv crushes the emanator under her boot as Joi whispers 'I love y—', proving "
            "her devotion carried real irreversible stakes."
        ),
    },
    {
        "tags": "k joe sapper morton wooden horse 6-10-21 deckard rachael ana stelline",
        "summary": (
            "K's Journey: Nexus-9 Blade Runner Officer K finds Sapper Morton's buried box and the wooden horse (6-10-21). "
            "Believing he might be Rachael & Deckard's born child, he later learns the memory belongs to Dr. Ana Stelline "
            "('All the best memories are hers') and chooses to die in the snow reuniting Deckard with his daughter."
        ),
    },
    {
        "tags": "reddit theory philosophy soul human memory replicant tears in rain",
        "summary": (
            "Fan & Reddit Consensus (r/bladerunner): Denis Villeneuve leaves Joi's consciousness ambiguous on purpose—"
            "just like K's implanted memories, 'being real' isn't about DNA or silicon, it's about choosing to care "
            "when it costs you everything."
        ),
    },
)


def relevant_br2049_context(query: str, limit: int = 2) -> list[str]:
    """Return the top `limit` matching Blade Runner 2049 lore/analysis snippets."""
    words = {w.lower().strip(".,!?") for w in (query or "").split() if len(w) > 2}
    if not words:
        return []
    scored: list[tuple[int, str]] = []
    for item in BR2049_TOPICS:
        tags = set(item["tags"].split())
        hits = len(words & tags)
        if hits > 0:
            scored.append((hits, item["summary"]))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [summary for _, summary in scored[:limit]]
