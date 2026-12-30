#!/bin/bash
# One league's build on its own, where the other leagues' raw files are not: their seasons are read back from
# public/intl and from the intl-bundles working files. For a league that is not published yet:
#   INTL_PREVIEW=aba INTL_RAW=... INTL_OUT=... bash pipeline/intl/league_build.sh aba 2025-26 2026-27
# The seasons named are put through season.py first; every season already in INTL_OUT is then built.
# INTL_OUT must hold the intl-bundles branch (cloud_run.sh seed). It writes public/intl in THIS checkout: run it in a
# throwaway worktree for a preview. Commits nothing.
set -euo pipefail
cd "$(dirname "$0")/.."
lg="$1"
have() { python3 -c "import sys;sys.path.insert(0,'.');from intl import leagues as L, aggregate as A;print(' '.join(s for s in L.season_labels('$lg') if A.load('$lg',s,'$1')))"; }
python3 intl/season.py "$lg" "${@:2}"
[ ! -f "intl/manual/${lg}_cases.json" ] || python3 intl/cases.py "$lg"
[ "$lg" != aba ] || python3 intl/crosswalk.py "$lg"
python3 intl/identity.py --league "$lg"
python3 intl/positions.py "$lg" $(have rows)
python3 intl/settle.py "$lg"
python3 intl/rapm.py "$lg" $(have rows)
python3 intl/lineups.py "$lg" $(have stints)
args=(); for s in $(have rows); do args+=("$lg" "$s"); done
python3 intl/build.py --merge "${args[@]}"
