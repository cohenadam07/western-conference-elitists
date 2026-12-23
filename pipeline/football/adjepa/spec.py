"""What each model contains, and how far each family of effects is allowed to spread.

SPREAD is the standard deviation of a family's true effects, in the outcome's own units (EPA per play; for the two line
models, standard deviations of the outcome). A family with a small spread is pulled hard toward average until the plays
insist. They were estimated once on 2013 to 2026 (research/nfl-adjusted-epa/) and are fixed here, so that a rebuild
gives the same numbers. NOISE is the variance of one play around everything the model knows.

Tested and left out because they told nothing about plays the model had not seen: home field, rest, travel, body clock,
stadium, referee, a tired defense, a quarterback on the injury report; and for runs, the weather and the play design.
"""
FLAT = 1.0                          # so wide it is not pulled at all: season averages and pay, draft and record

SPREAD = {
    'pass': {'c:down': .1886, 'c:score': .0105, 'c:weather': .0156, 'c:tempo': .0549, 'c:design': .0517,
             'c:personnel': .0106, 'c:box': .0367, 'c:coverage': .0302, 'QB': .0619, 'QBs': .0375, 'SK': .01,
             'SKs': .01, 'CALL': .0134, 'OFF': .0228, 'DEF': .0219, 'DCALL': .0232, 'D': .0138, 'GAME': .019},
    'pressure': {'c:down': .0846, 'c:score': .0227, 'c:weather': .002, 'c:tempo': .1076, 'c:design': .1668,
                 'c:personnel': .0269, 'c:box': .0401, 'QB': .062, 'QBs': .0318, 'SK': .0184, 'SKs': .0219,
                 'OL': .0172, 'OLs': .0166, 'CALL': .0192, 'OFF': .0169, 'DEF': .0251, 'DCALL': .0251, 'D': .0194,
                 'GAME': .0353},
    'run': {'c:down': .1285, 'c:score': .0375, 'c:tempo': .0295, 'c:personnel': .0205, 'c:box': .0692,
            'ME': .0245, 'MEs': .0162, 'QB': .0073, 'QBs': .0075, 'CALL': .0073, 'OFF': .003, 'DEF': .0083, 'DCALL': .012, 'D': .0111, 'GAME': .0175},
    'lineyards': {'c:down': .1422, 'c:score': .0428, 'c:tempo': .0376, 'c:personnel': .026, 'c:box': .2068,
                  'ME': .0423, 'MEs': .0222, 'QB': .0119, 'QBs': .0104, 'SK': .0157, 'SKs': .0138, 'OL': .0123, 'OLs': .0042, 'CALL': .0163, 'OFF': .0062, 'DEF': .0185,
                  'DCALL': .0328, 'D': .0202, 'GAME': .02},
    'target': {'c:down': .1701, 'c:score': .008, 'c:weather': .0211, 'c:tempo': .066, 'c:design': .131,
               'c:personnel': .005, 'c:box': .0322, 'c:coverage': .0256, 'ME': .0593, 'MEs': .0202, 'QB': .0484,
               'QBs': .0233, 'SK': .0136, 'SKs': .0145, 'OL': .0129, 'OLs': .0137, 'CALL': .0028, 'OFF': .0147,
               'DEF': .015, 'DCALL': .0189, 'D': .0149, 'GAME': .017},
}
# 'catch' prices what a receiver's targets faced. It is 'target' with the defense also rated against each position, and
# without the other receivers and the line, neither of which held up for him.
SPREAD['catch'] = {**{k: v for k, v in SPREAD['target'].items() if k not in ('SK', 'SKs', 'OL', 'OLs')}, 'DEFp': .015}
NOISE = {'pass': 1.734, 'pressure': .963, 'run': .58, 'lineyards': .944, 'target': 1.718, 'catch': 1.718}

# Whose pay, draft slot and record each model may use. Not receivers' in the pressure model: their record is in EPA.
TALENTS = {'pass': ('SK', 'D', 'QB'), 'pressure': ('OL', 'D', 'QB'), 'run': ('D', 'QB'),
           'lineyards': ('SK', 'OL', 'D', 'QB'), 'target': (), 'catch': ('D', 'QB')}

# The line is rated on what it does (pressure allowed, yards gained near the line), on games other than the one being
# priced, and this turns a rating into EPA: points per dropback for one standard deviation of pressure, and per carry
# for one of line yards. Measured on half-seasons the ratings had not seen (validate.py).
LINE = {'pass': ('pressure', -.42), 'run': ('lineyards', .35)}

# Whose blocking is rated that way: {part of the card: the line model's families}. For carries that is everyone who
# blocks. Rating tight ends, receivers and other backs on the EPA of carries they were on the field for did not hold up:
# the same back did no better in the games where it said he had more help. Rated on line yards, it did.
BLOCKERS = {'pass': {'line': ('OL', 'OLs', 't:OL')},
            'run': {'line': ('OL', 'OLs', 't:OL'), 'blk': ('SK', 'SKs', 't:SK')}}

# What is taken out of a man's EPA, in the order the card lists it.
PARTS = {
    'pass': [('def', ('D', 't:D', 'DEF', 'DCALL', 'c:coverage', 'c:box')), ('rec', ('SK', 'SKs', 't:SK')),
             ('line', ()), ('sit', ('c:down', 'c:score', 'c:tempo', 'c:personnel')), ('play', ('c:design',)),
             ('wx', ('c:weather',))],
    'run': [('def', ('D', 't:D', 'DEF', 'DCALL', 'c:box')), ('line', ()), ('blk', ()),
            ('qb', ('QB', 'QBs', 't:QB')), ('sit', ('c:down', 'c:score', 'c:tempo', 'c:personnel'))],
}

# Everyone else (others.py).
PARTS['catch'] = [('def', ('D', 't:D', 'DEF', 'DEFp', 'DCALL', 'c:coverage', 'c:box')),
                  ('sit', ('c:down', 'c:score', 'c:tempo', 'c:personnel')), ('play', ('c:design',)), ('wx', ('c:weather',))]
# What the offense brings to a dropback, whatever the defense does: the passer, his receivers, his line, his play-caller.
OFFENSE = ('QB', 'QBs', 't:QB', 'SK', 'SKs', 't:SK', 'OL', 'OLs', 't:OL', 'CALL', 'OFF')
