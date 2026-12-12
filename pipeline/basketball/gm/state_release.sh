# state_release.sh — GM Savant's encrypted state in and out of the gm-state pre-release, without ever leaving the
# release with no copy of it (B95). Sourced by gm_cloud_run.sh and mac_pull.sh; needs gh.
#
#   state_upload <file> <asset> [<from>]  put <file> up as <asset> and its spare, checked; non-zero (with ::error::) if
#                                   not. With <from> (the note state_download left), nothing goes up if the state on
#                                   the release changed since that download: a newer state is never written over
#   state_download <asset> <dir>    the newest whole copy of <asset> or its spare, as <dir>/<asset>, and a note of which
#                                   copy it was as <dir>/<asset>.from. Returns 0; or 1 if the release lists no whole
#                                   copy, 2 if the release could not be read, 3 if the newest whole copy would not
#                                   download whole, 4 if <dir> could not take it
#
# B95 (Dec 10 2026): `gh release upload --clobber` deletes the asset and then uploads the new one. At 00:52Z the
# upload of gm-state.enc got HTTP 502 after the delete, so the release was left with no state at all. The run still
# reported success, because the upload's exit code was never read. Every cloud run and Mac pull after it failed with
# "no gm-state.enc", and GM Savant stays stopped until the state is put back by hand from a saved copy.
#
# Now the state is kept as two copies, <asset> and its spare (<asset> with "-next" before ".enc": gm-state-next.enc).
#   - Every copy goes up labelled "<name> sha256:<hex>" (the sha256 of what was sent; GitHub's page shows the label as
#     the file's name), and GitHub lists the digest of what it stored. A copy is WHOLE when its label is its name and
#     that digest. A copy with no label is from before this change and counts as whole. A labelled copy GitHub lists
#     with no digest is not whole: nothing could check it. A copy that isn't whole is never read and never the newest.
#   - An upload writes both copies, one at a time, each checked before the next: first over the copy a download
#     would NOT pick (the older or missing one, or one that isn't whole), then over the other. If the first fails, the
#     newest whole copy was never written over; if the second fails, the first already holds the new state and is the
#     newest. So no sequence of failed uploads takes away the newest whole copy before a newer one is up.
#   - After each upload the list decides. If the list can't be read, the copy is not sent again until a read shows
#     it missing, not whole, or still the copy from before: it may already be up whole, and a second --clobber would
#     delete it. A copy that turns up whole holding another upload's file is never written over (a second writer).
#   - A download reads only the newest whole copy. If that fails, it reads the list again (a run may be replacing the
#     copies) and never falls back to an older copy while a newer one is listed: it fails instead (code 3).
#   - A cloud run uploads with <from>. If the newest whole copy is no longer the one it started from (mac_pull.sh
#     --seed put the Mac's state up meanwhile, or a second run finished first), it uploads nothing and fails: the
#     newer state stays. The cloud run makes the same check before it pushes the page (state_unchanged), so a run
#     that would be refused never puts a page on main that the release doesn't hold. Before the second copy is sent,
#     the list is read again: if that copy is whole and holds another upload's file (a person or a --seed put it up
#     while the first copy went up), nothing is sent over it. Left open: a writer in the seconds between a read of
#     the list and the send that follows it.
# Each step is tried 3 times, 20 s and 60 s apart, and so is every read of the asset list. An upload that can't read
# the list touches nothing. Three reviews of earlier versions (Dec 10) found the cases these rules close; the tests
# (tests_state_release.py) replay them.

STATE_RELEASE="${STATE_RELEASE:-gm-state}"
STATE_RETRY_WAITS="${STATE_RETRY_WAITS:-20 60}"
# one line per uploaded copy: "createdAt name size digest whole" (digest "-" if GitHub lists none)
STATE_JQ='select(.state == "uploaded") | "\(.createdAt) \(.name) \(.size) \(.digest // "-") \((.label // "") == "" or (.digest != null and .label == "\(.name) \(.digest)"))"'

state_spare() {                 # gm-state.enc -> gm-state-next.enc
  echo "${1%.enc}-next.enc"
}

_state_wait() {                 # <try>: the wait after that try
  sleep "$(echo $STATE_RETRY_WAITS | cut -d' ' -f"$1")"
}

_state_sha() {                  # <file>: its sha256, hex
  if command -v sha256sum > /dev/null 2>&1; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1
}

_state_list() {                 # <asset>: its and its spare's uploaded copies, newest first (a tie goes to <asset>,
  local asset="$1" spare out try # in every locale); non-zero if the release can't be read
  spare=$(state_spare "$asset")
  for try in 1 2 3; do
    if out=$(gh release view "$STATE_RELEASE" --json assets \
        --jq ".assets[] | select(.name == \"$asset\" or .name == \"$spare\") | $STATE_JQ" < /dev/null); then
      printf '%s\n' "$out" | awk 'NF == 5' | LC_ALL=C sort -r
      return 0
    fi
    echo "state_release: could not read the $STATE_RELEASE release's assets (try $try)" >&2
    [ "$try" -lt 3 ] && _state_wait "$try"
  done
  return 1
}

_state_field() {                # <listing> <name> <field 1-5>: that field of that name's line, or nothing
  printf '%s\n' "$1" | awk -v n="$2" -v f="$3" '$2 == n {print $f; exit}'
}

_state_newest() {               # <listing>: the newest whole copy's name, or nothing
  printf '%s\n' "$1" | awk '$5 == "true" {print $2; exit}'
}

_state_id() {                   # <listing> <name>: what that copy holds (its digest; for an old copy GitHub lists
  [ -n "$2" ] || return 0       # no digest for, when and how big), or nothing
  local d
  d=$(_state_field "$1" "$2" 4)
  if [ "$d" != "-" ]; then echo "$d"; else echo "$(_state_field "$1" "$2" 1) $2 $(_state_field "$1" "$2" 3)"; fi
}

_state_is() {                   # <listing> <name> <sha>: is that copy listed whole, as this file?
  [ "$(_state_field "$1" "$2" 5)" = "true" ] && [ "$(_state_field "$1" "$2" 4)" = "sha256:$3" ]
}

_state_put() {                  # <file> <name> <asset> <name's createdAt before, or nothing>: upload, then check it
  local file="$1" name="$2" asset="$3" before="$4" sha try dir now c send=1
  sha=$(_state_sha "$file")
  dir=$(mktemp -d)
  cp "$file" "$dir/$name" || { rm -rf "$dir"; return 1; }
  for try in 1 2 3; do
    # whatever the upload says, the list decides: GitHub can store a file whole and still answer 502
    if [ "$send" = 1 ]; then
      gh release upload "$STATE_RELEASE" "$dir/$name#$name sha256:$sha" --clobber < /dev/null \
        || echo "state_release: uploading $name returned an error (try $try)"
    fi
    if now=$(_state_list "$asset"); then
      _state_is "$now" "$name" "$sha" && { rm -rf "$dir"; return 0; }
      c=$(_state_field "$now" "$name" 1)
      # whole, made since this upload began, and not this file: a second writer's. Never sent over (see below).
      [ -n "$c" ] && [ "$c" != "$before" ] && [ "$(_state_field "$now" "$name" 5)" = "true" ] && break
      send=1
      echo "state_release: the release doesn't list $name whole at sha256 ${sha:0:12}… (try $try)"
    else
      send=0                    # it may be up whole already: read the list again before sending it again
      echo "state_release: could not check $name after uploading it; the list is read again before any new upload (try $try)"
    fi
    [ "$try" -lt 3 ] && _state_wait "$try"
  done
  rm -rf "$dir"
  # The failed upload may have left a broken copy. A copy this upload made that isn't whole is taken down (it is never
  # read anyway). A whole copy of another file, or a copy the release had before this upload, is never deleted here.
  if now=$(_state_list "$asset"); then
    _state_is "$now" "$name" "$sha" && return 0                  # the last read of the list failed, but it is up
    c=$(_state_field "$now" "$name" 1)
    if [ -n "$c" ] && [ "$c" != "$before" ]; then
      if [ "$(_state_field "$now" "$name" 5)" = "true" ]; then
        echo "::warning::state_release: $name is whole but holds another upload's file: left alone (is a second writer running?)"
      else
        gh release delete-asset "$STATE_RELEASE" "$name" --yes < /dev/null \
          && echo "state_release: took down $name (not whole)" \
          || echo "::warning::state_release: $name is not whole and could not be taken down (it is never read)"
      fi
    fi
  else
    echo "::warning::state_release: could not read the release to check $name after the failed upload (a copy that isn't whole is never read)"
  fi
  return 1
}

state_unchanged() {             # <asset> <from>: is the newest whole copy still the one this run started from?
  local asset="$1" from="$2" base listing newest now
  base=$(cat "$from" 2> /dev/null)
  [ -n "$base" ] || { echo "::error::state_release: $from is missing or empty, so this run can't tell which state it started from"; return 1; }
  listing=$(_state_list "$asset") || { echo "::error::state_release: could not read the $STATE_RELEASE release"; return 1; }
  newest=$(_state_newest "$listing")
  if [ -z "$newest" ]; then                     # it held one when this run started: read once more before believing it
    listing=$(_state_list "$asset") || { echo "::error::state_release: could not read the $STATE_RELEASE release"; return 1; }
    newest=$(_state_newest "$listing")
  fi
  [ -z "$newest" ] && return 0                  # emptied meanwhile: state_upload says so and puts this run's state up
  now=$(_state_id "$listing" "$newest")
  [ "$now" = "$base" ] && return 0
  echo "::error::state_release: the state on the release changed while this run worked (it started from $base; $newest now holds $now): the newer state stays, and this run's state is not up. The next run starts from the newer one."
  return 1
}

state_upload() {                # <file> <asset> [<from>]
  local file="$1" asset="$2" from="${3:-}" spare listing newest first second base now
  spare=$(state_spare "$asset")
  [ -s "$file" ] || { echo "::error::state_release: $file is missing or empty; nothing was uploaded"; return 1; }
  if [ -n "$from" ]; then
    base=$(cat "$from" 2> /dev/null)
    [ -n "$base" ] || { echo "::error::state_release: $from is missing or empty, so this run can't tell which state it started from: nothing was uploaded"; return 1; }
  fi
  listing=$(_state_list "$asset") || {
    echo "::error::state_release: could not read the $STATE_RELEASE release, so nothing was uploaded: the release keeps what it had, and the new state is not up"
    return 1; }
  newest=$(_state_newest "$listing")
  if [ -n "$from" ] && [ -z "$newest" ]; then   # it held one when this run started: read once more (fourth review)
    listing=$(_state_list "$asset") || {
      echo "::error::state_release: could not read the $STATE_RELEASE release, so nothing was uploaded: the release keeps what it had, and the new state is not up"
      return 1; }
    newest=$(_state_newest "$listing")
  fi
  if [ -n "$from" ]; then
    now=$(_state_id "$listing" "$newest")
    if [ -z "$newest" ]; then
      echo "::warning::state_release: the release holds no whole $asset or $spare now (it did when this run started): putting this run's state up"
    elif [ "$now" != "$base" ]; then
      echo "::error::state_release: the state on the release changed while this run worked (it started from $base; $newest now holds $now), so nothing was uploaded: the newer state stays, and this run's state is not up. The next run starts from the newer one."
      return 1
    fi
  fi
  if [ "$newest" = "$spare" ]; then first="$asset"; second="$spare"; else first="$spare"; second="$asset"; fi
  if ! _state_put "$file" "$first" "$asset" "$(_state_field "$listing" "$first" 1)"; then
    if [ -n "$newest" ]; then
      echo "::error::the new state could not be confirmed as $first. $newest, the newest whole copy before this upload, was not written over"
    else
      echo "::error::the new state could not be confirmed as $first, and the release held no whole copy of the state before this upload"
    fi
    return 1
  fi
  # Read the list again before the second copy: the first may have taken minutes (fourth review, Dec 10).
  if ! now=$(_state_list "$asset"); then
    echo "::error::the new state is up only as $first: the release could not be read again, so $second was not replaced. The next run starts from $first."
    return 1
  fi
  c=$(_state_field "$now" "$second" 1)
  if [ -n "$c" ] && [ "$c" != "$(_state_field "$listing" "$second" 1)" ] && [ "$(_state_field "$now" "$second" 5)" = "true" ] \
      && ! _state_is "$now" "$second" "$(_state_sha "$file")"; then
    echo "::error::$second was put up whole by another upload while $first went up (a person, or a --seed): it was left alone, and this run's state is up only as $first."
    return 1
  fi
  if ! _state_put "$file" "$second" "$asset" "$(_state_field "$listing" "$second" 1)"; then
    echo "::error::the new state is up only as $first: $second could not be replaced. The next run starts from $first."
    return 1
  fi
  echo "state_release: $asset and $spare up, $(wc -c < "$file" | tr -d ' ') bytes"
}

state_download() {              # <asset> <dir>
  local asset="$1" dir="$2" spare listing try name size digest tmp got
  spare=$(state_spare "$asset")
  for try in 1 2 3; do
    listing=$(_state_list "$asset") || { echo "state_release: could not read the $STATE_RELEASE release"; return 2; }
    name=$(_state_newest "$listing")
    [ -n "$name" ] || { echo "state_release: the $STATE_RELEASE release has no whole $asset or $spare"; return 1; }
    size=$(_state_field "$listing" "$name" 3); digest=$(_state_field "$listing" "$name" 4)
    tmp=$(mktemp -d)
    if gh release download "$STATE_RELEASE" -p "$name" -D "$tmp" --clobber < /dev/null && [ -f "$tmp/$name" ]; then
      if [ "$digest" = "-" ]; then got=$(wc -c < "$tmp/$name" | tr -d ' '); [ "$got" = "$size" ] || got=
      else got=$(_state_sha "$tmp/$name"); [ "sha256:$got" = "$digest" ] || got=; fi
      if [ -n "$got" ]; then
        # after a night a copy failed, the spare is the newest; it holds something else only if the digests differ
        [ "$name" = "$asset" ] || [ "$(_state_field "$listing" "$asset" 4)" = "$digest" ] \
          || echo "::warning::starting from $spare: $asset is missing, older or not whole (a run could not replace it)"
        if mkdir -p "$dir" && mv "$tmp/$name" "$dir/$asset" && _state_id "$listing" "$name" > "$dir/$asset.from"; then
          rm -rf "$tmp"; return 0
        fi
        rm -rf "$tmp"; echo "state_release: could not put $name in $dir"; return 4
      fi
    fi
    rm -rf "$tmp"
    echo "state_release: $name, the newest whole copy, did not download whole (try $try)"
    [ "$try" -lt 3 ] && _state_wait "$try"      # read the list again: never fall back to an older copy in one pass
  done
  return 3
}

state_cloud_idle() {            # 0 if no gm-savant-cloud run is queued or running; 1 if one is, or gh can't tell
  local n
  n=$(gh run list --workflow gm-savant-cloud.yml --limit 20 --json status \
      --jq '[.[] | select(.status != "completed")] | length' < /dev/null) || return 1
  [ "$n" = "0" ]
}
