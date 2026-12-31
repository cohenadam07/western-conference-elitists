"""
vacancy.py — which teams may be without a GM in office today (B643).

When a club lets its GM go and has not named the next one, credit.py calls it an open vacancy: a dated exit and nobody since. The
league has thirty teams all the same, so a check that counts cards in office must know which team is between GMs, and must still
fail when a card is missing for any other reason. problems() is that rule, read from the built cards against the vacancies
credit.py named. Milwaukee was the first, from Dec 22, 2026.
"""
import datetime as dt


def just_left(team, end, active, named):
    """Is this the last job at a team whose GM is gone and not yet replaced? named: credit.py's open vacancies. Two who shared the job and
    left together both are. Until the next GM is named his card carries the team's future picks (Adam, Dec 30, 2026); it is graded on
    nothing after the day he left, and the first refresh with a successor moves them to the new card."""
    return bool(not active and end and any(v['team'] == team and v['since'] == (dt.date.fromisoformat(end) + dt.timedelta(1)).isoformat() for v in named))


def problems(teams, spells, named):
    """What is wrong, in words; [] when every team has a GM in office or is a named vacancy. teams: the thirty today. spells: every
    job on the cards, {'team', 'who', 'end', 'active'}. named: credit.py's, [{'team', 'since', 'left'}]."""
    out, vacant = [], {v['team']: v for v in named}
    filled = {s['team'] for s in spells if s['active']}
    out += [f'{t}: nobody in office, and no open vacancy is named' for t in sorted(set(teams) - filled - set(vacant))]
    out += [f'{t}: someone in office, and it is not one of the teams today' for t in sorted(filled - set(teams))]
    for t, v in sorted(vacant.items()):
        if t not in teams:
            out.append(f'{t}: named as vacant, and it is not one of the teams today')
        if t in filled:
            out.append(f'{t}: named as vacant, and a card is in office')
            continue
        gone = [(s['end'], s['who']) for s in spells if s['team'] == t and s['end']]
        last = sorted(x for x in gone if x[0] == max(gone)[0])                        # two who shared the job can leave the same day
        day = (dt.date.fromisoformat(v['since']) - dt.timedelta(1)).isoformat()
        if (day, v['left']) not in last:
            out.append(f"{t}: {v['left']} should be the last card, to {day}; the last is {last or 'nobody'}")
    return out
