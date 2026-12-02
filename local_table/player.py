"""Player-facing checks use the same rules and dice as the DM."""
import engine as e


def bonuses(card):
    sh = e.sheet
    return {
        "skills": {name: sh.skill_bonus(card, name) for name in sh.SKILL_ABILITIES},
        "saves": {name: sh.save_bonus(card, name) for name in sh.ABILITIES},
        "proficiency": sh.proficiency_bonus(card),
        "perception": sh.passive_perception(card),
        "initiative": sh.initiative_bonus(card),
        "ac": sh.armor_class(card),
        "spell_dc": sh.spell_dc(card) if (card.get("spellcasting") or {}).get("ability") else None,
        "spell_attack": sh.spell_attack_bonus(card) if (card.get("spellcasting") or {}).get("ability") else None,
    }


def roll_for_player(db, game, request):
    rev, state = e.load(db, game)
    actor = request.get("actor", "")
    if actor and actor not in state["cards"]:
        raise ValueError("此战役中找不到该角色")
    kind = request.get("kind", "free")
    if kind == "free":
        title = "自由投掷"
        expression = e.label(request.get("expression"), 80)
    else:
        if not actor or kind not in ("skills", "saves"):
            raise ValueError("请选择角色与检定")
        key = request["key"]
        bonus = bonuses(state["cards"][actor])[kind][key]
        expression = f"1d20{bonus:+d}"
        title = key if kind == "skills" else dict(e.sheet._ABILITY_LABELS)[key] + "豁免"
    mode = request.get("mode") or None
    if mode not in (None, "advantage", "disadvantage"):
        raise ValueError("未知投掷模式")
    terms = e.roll.parse_expression(expression)
    count = sum(getattr(term, "count", 0) for term in terms)
    if not 1 <= count <= 200:
        raise ValueError("每次投掷需要 1–200 枚骰子")
    result = e.roll.roll_terms(terms, e.random.SystemRandom(), advantage=mode)
    result.expression = expression
    record = dict(actor=actor, title=title, **e.roll.render_json(result))
    state["player_rolls"] = [*state.get("player_rolls", [])[-19:], record]
    e.save(db, rev, state)
    return record
