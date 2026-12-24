"""
The recommended rule, frozen on December 24, 2026 before it was scored on draft boards nobody had looked at.

label(listed, ht, ast, threes): ESPN's listing (G, F, C or None), height in inches, career assist rate and career share of
shots that are threes, both to date and pulled toward an average (see career()). Not used by the site: positions.py is.

How it is scored, fixed beforehand: the first position a board prints is the player's (PG and SG Guard, SF Wing, PF Forward, C
Center), and his last qualified college season is the one labelled. Second, looser score: any position the board prints.
Players in the NBA, recruiting, watch-list and EuroLeague tests are left out.
"""
ASSIST_LINE, THREES_LINE = 18.0, 20.0
PULL = 300.0                                  # possessions
ASSIST_MEAN, THREES_MEAN = 12.0, 17.3


def career(rates_and_possessions, mean):
    """[(rate, possessions) for each season so far] -> the career rate, pulled toward mean by PULL possessions"""
    n = sum(p for _, p in rates_and_possessions)
    return (sum(r * p for r, p in rates_and_possessions) + mean * PULL) / (n + PULL)


def label(listed, ht, ast, threes):
    if ht is None:
        return {"G": "Guard", "F": "Forward", "C": "Center"}.get(listed)
    leads = ast >= ASSIST_LINE
    if listed == "C" and (ht <= 77 or (ht <= 79 and leads)):
        listed = None                         # too short for the listing: go by height
    if listed == "F" and ht <= 76:
        listed = "G"
    if listed == "C":
        return "Center"
    if listed == "G" and (ht <= 78 or leads):
        return "Guard"
    if listed is None and ht <= 77:
        return "Guard"
    if listed == "G" or ht <= 79:
        return "Wing"
    if ht <= 81:
        return "Forward"
    if listed == "F" and ht <= 83 and (threes >= THREES_LINE or leads):
        return "Forward"
    return "Center"
