"""What nflverse's plays do and do not say in the older seasons, in one place.

NO_TARGETS  2003 to 2008: an incompletion does not name the man it was thrown to (0 to 0.4% do, against 93 to
            97% in every other season), so all that is left of a receiver's targets is his catches. A number made of
            targets is not tracked there: a catch rate would be 100%, and his total EPA would count every throw that
            worked and none that failed (B390, B392).
dropback()  qb_dropback is left at 0 on most scrambles of 1999 to 2005 (all of them from 2003), which took a
            running quarterback's best plays out of his dropbacks (B391). From 2006 the only scrambles without the
            flag are plays wiped out by a penalty, so this moves nothing there. The scramble flag itself is on about
            180 plain runs by running backs in 1999 to 2001, so it is only believed for a man who throws.
"""
NO_TARGETS = range(2003, 2009)


def dropback(d):
    """The qb_dropback column of a season's plays, with every scramble by a quarterback that counted flagged. A
    quarterback is a man with five throws that season."""
    threw = d.passer_player_id[d.play_type == 'pass'].value_counts()
    scramble = (d.qb_scramble == 1) & (d.play_type == 'run') & d.rusher_player_id.isin(threw.index[threw >= 5])
    return d.qb_dropback.where(~scramble, 1)
