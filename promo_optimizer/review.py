"""Compare complete alternatives against the declared commercial reference."""


def _key(offer):
    return offer["retailer"], offer["sku"], offer["campaign"]


def offer_actions(reference, proposed):
    """Match windows by stable identity and compare commercial terms only."""
    before = {_key(o): o for o in reference["offers"]}
    after = {_key(o): o for o in proposed["offers"]}
    if len(before) != len(reference["offers"]) or len(after) != len(proposed["offers"]):
        raise ValueError("Offer IDs must be unique within each retailer and SKU.")
    actions = []
    # Forecast outcomes such as spend can change even on unchanged commercial terms.
    terms = ("start", "end", "listing", "price", "bonus", "funding", "fee")
    for key in sorted(before.keys() | after.keys()):
        old, new = before.get(key), after.get(key)
        if old is None:
            action = "Add"
        elif new is None:
            action = "Remove"
        elif any(old[k] != new[k] for k in terms):
            action = "Change"
        else:
            action = "Keep"
        actions.append(dict(action=action, prior=old, proposed=new))
    return actions
