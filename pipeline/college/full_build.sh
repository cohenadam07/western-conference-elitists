#!/bin/bash
# full_build.sh — every step in order, from the raw archive to public/cbb. The Mac's full build.
# Long pulls come first and separately (espn_cbb.py pull, cbbd_source.py history, torvik.py).
cd "$(dirname "$0")" || exit 1
export SSL_CERT_FILE="$(python3 -c 'import certifi;print(certifi.where())')"
BOX="2009-10 2010-11 2013-14 2014-15 2015-16 2016-17 2017-18 2018-19 2019-20 2020-21 2021-22"
LIVE="2022-23 2023-24 2024-25 2025-26"
ALL="$BOX $LIVE 2026-27"
set -e
[ "${SKIP_SEASONS:-}" = "1" ] || python3 -W ignore season.py $ALL
# the on/off credit audit, on the tables before anything is built from them (set -e: a failure stops here)
python3 -W ignore audit_onoff.py tables
python3 -W ignore audit_shotstats.py tables $LIVE 2026-27
python3 -W ignore audit_shotstats.py cases 2025-26        # the games counted by hand (on/off, rim defense, shot clock)
python3 -W ignore identity.py $ALL
python3 heads.py $ALL
python3 -W ignore bpi_pull.py 2025-26 2024-25 2023-24 || true
python3 -W ignore ap_poll.py $LIVE 2026-27 || true
python3 -W ignore ratings.py build $ALL
python3 -W ignore ratings.py check 2023-24 2024-25 2025-26
# the published cuts; `positions.py $LIVE` solves new ones, which moves players everywhere. A finished season is
# read on its own; only the season in progress keeps last season's position on a thin sample (apply_cuts)
python3 -W ignore positions.py relabel $BOX $LIVE
python3 -W ignore -c "import positions as P; P.apply_cuts('2026-27')"
python3 -W ignore settle.py $BOX $LIVE
python3 -W ignore adjust.py
python3 -W ignore xfg.py check 2024-25 2025-26
python3 -W ignore xfg.py fit 2024-25 2025-26
python3 -W ignore rapm.py check 2024-25 2025-26
python3 -W ignore rapm.py fit 2024-25 2025-26
python3 -W ignore rapm.py build $ALL
python3 -W ignore confidence.py
rm -f seed/value_model.json
python3 -W ignore build.py $ALL
python3 -W ignore college_value.py test
python3 -W ignore team_fit.py compare
python3 -W ignore team_fit.py fit
python3 -W ignore build.py $ALL
python3 -W ignore ap_check.py overlap
python3 -W ignore team_fit.py drivers
python3 -W ignore college_value.py dump
# and on what was published: every season's on/off as these tables give it. Bundles are written only
# from tables that pass (cloud_cbb.py bundle, coaching/cloud_cbcs.py bundle run the audit themselves)
python3 -W ignore audit_onoff.py gate $(python3 -c "import audit_onoff as A; print(' '.join(A.LINEUP_SEASONS))")
python3 -W ignore audit_shotstats.py gate $LIVE
python3 -W ignore sanity.py
python3 -W ignore positions.py gate $ALL
# and the season in progress built twice more under two hash seeds: every published file byte-identical
python3 -W ignore determinism.py $(python3 -c "import config as C; print(C.CURRENT)")
echo "=== full build finished ==="
