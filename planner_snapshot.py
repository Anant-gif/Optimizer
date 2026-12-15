"""Small, readable first view for file previews that restrict scripts."""
from html import escape


def _number(value, signed=False):
    if value is None:
        return "—"
    return f"{value:+,.2f}" if signed and value else f"{value:,.2f}"


def _visible(view, filters):
    for row in view["options"]:
        if not row["offers"] or any(all(str(o[k]) == value for k, value in filters.items())
                                    for o in row["offers"]):
            yield row


def _choices(view, rows):
    """Use the prepared ranks and the same limits as the initial interactive view."""
    if not view["selection"]:
        return [], "Plan comparison"
    if view["budget"] is None:
        return [], "Budget unconfirmed"
    limit = view["day_limit"]
    candidates = [r for r in rows if r["candidate"] and (limit is None or r["days"] <= limit)]
    if any(r["rank"] is None or r["minimum_budget"] is None for r in candidates):
        return [], "Incomplete estimates · no recommendation"
    feasible = [r for r in candidates if r["minimum_budget"] <= view["budget"]]
    if not feasible:
        return [], "No plan fits the limits"
    best = [r for r in feasible if r["rank"] == feasible[0]["rank"]]
    return best, "Best fit" if len(best) == 1 else f"{len(best)} tied plans · first shown"


def _card(view, title, filters):
    rows = list(_visible(view, filters))
    winners, status = _choices(view, rows)
    if not rows:
        return ""
    first = winners[0] if winners else rows[0]
    unit = "pieces" if view["unit"] == "piece" else view["unit"]
    currency = view["currency"]
    context = [view["country"], view["category"].title(), f'{view["start"]} – {view["end"]}']
    if view["selection"]:
        context.append("Maximize volume" if view["objective"] == "maximize_volume" else "Maximize contribution")
        if view["budget"] is not None:
            context.append(f'Budget {currency} {_number(view["budget"])}')
        if view["day_limit"] is not None:
            context.append(f'{view["day_limit"]} retailer–SKU days allowed')

    if view["unchecked"]:
        context.append("Reporting coverage unverified")
    if view["method"] == "catboost":
        context.append("Experimental CatBoost forecast")

    def row_html(row):
        values = [(f"Extra {unit}", _number(row["lift"], True))]
        if view["financial"]:
            values += [(f"Spend ({currency})", _number(row["spend"])),
                       (f"Contribution change ({currency})", _number(row["contribution"], True))]
        else:
            values.append((f"Total {unit}", _number(row["volume"])))
        metrics = "".join(f'<div><dt>{escape(label)}</dt><dd>{value}</dd></div>' for label, value in values)
        notes = list(row["limits"])
        if view["selection"]:
            if not row["candidate"]:
                notes.insert(0, "Comparison only.")
            elif view["day_limit"] is not None and row["days"] > view["day_limit"]:
                notes.insert(0, "Exceeds the day limit.")
            elif (row["minimum_budget"] is not None and view["budget"] is not None
                  and row["minimum_budget"] > view["budget"]):
                notes.insert(0, f'Minimum budget {currency} {_number(row["minimum_budget"])}.')
        if row["assumed_zero"]:
            notes.append("Other sales effects assumed zero where unspecified.")
        if row["adjustments"]:
            notes.append("Includes supplied changes to other sales.")
        return (f'<div class="snapRow"><b>{escape(row["name"])}</b><dl>{metrics}</dl>'
                f'<small>{escape(" ".join(notes))}</small></div>')

    other = [r for r in rows if r is not first]
    if winners:
        # Keep alternatives near the winning rank in the limited preview.
        other.sort(key=lambda r: (not r["candidate"], abs((r["rank"] or len(rows)+1) - first["rank"])))
    more = ""
    if other:
        count = min(5, len(other))
        label = "plan" if count == 1 else "plans"
        more = (f'<details><summary>Compare {count} other {label}</summary>'
                + "".join(row_html(r) for r in other[:5]) + "</details>")
    return (f'<section class="card"><div class="snapHead"><h2>{escape(title)}</h2>'
            f'<p>{escape(" · ".join(context))}</p></div><div class="snapMain">'
            f'<strong>{escape(status)}</strong>{row_html(first)}</div>{more}</section>')


def snapshot(payload):
    countries = payload.get("countries") or {"": payload.get("categories") or {"": payload}}
    cards = []
    for categories in countries.values():
        for workspace in categories.values():
            if not workspace.get("views"):
                continue
            view = workspace["views"][0]
            title = "Single offer" if workspace["synthetic"] else f'{view["country"]} · {view["category"].title()}'
            cards.append(_card(view, title, workspace.get("defaults", {})))
            if workspace.get("shared"):
                cards.append(_card(workspace["shared"][0], "Shared budget", {}))
    label = "Synthetic example" if payload.get("synthetic") or payload.get("illustrative") else "Prepared plans"
    return (f'<span class="pill">{label}</span><h1>Promotion planner</h1>'
            '<p>Read-only preview. Open the planner link in Safari or Chrome to change the budget and offers.</p>'
            '<div class="snapGrid">' + "".join(cards) + '</div>'
            '<p>Volume and contribution changes compare with no promotion. A dash marks an unavailable estimate. '
            'This preview shows up to six plans per case at the original settings.</p>')
