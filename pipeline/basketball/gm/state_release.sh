# state_release.sh — GM Savant's encrypted state in and out of the gm-state pre-release, without ever leaving the
# release with no copy of it (B95). Sourced by gm_cloud_run.sh and mac_pull.sh; needs gh.
#
#   state_upload <file> <asset>     put <file> up as <asset> and its spare, checked; non-zero (with ::error::) if not
#   state_download <asset> <dir>    the newest whole copy of <asset> or its spare, as <dir>/<asset>. Returns 0; or 1 if
#                                   the release lists neither, 2 if the release could not be read, 3 if a copy is listed
#                                   but none downloaded whole, 4 if <dir> could not take it
#
# B95 (Dec 10 2026): `gh release upload --clobber` deletes the asset and then uploads the new one. At 00:52Z the
# upload of gm-state.enc got HTTP 502 after the delete, so the release was left with no state at all. The run still
# reported success, because the upload's exit code was never read. Every cloud run and Mac pull after it failed with
# "no gm-state.enc", and GM Savant stays stopped until the state is put back by hand from a saved copy.
#
# Now the state is kept as two copies, <asset> and its spare (<asset> with "-next" before ".enc": gm-state-next.enc),
# and a download takes the newest whole one. An upload writes both, one at a time, each checked before the next:
#   1. first over the copy a download would NOT pick (the older one, or the missing one). If that fails, the newest
#      copy was never touched, so the next run starts from it, and this run fails;
#   2. then over the other one. If that fails, step 1's copy already holds the new state and is the newest, so the
#      next run starts from it, and this run fails.
# So no sequence of failed uploads can take away the newest copy before a newer one is up (a review of the first
# version found that writing the spare first, always, could: after one failed night the spare is the only copy).
# A copy counts as up when the release lists it, uploaded, at the file's size. Each step is tried 3 times, 20 s and
# 60 s apart, and so is every read of the release's list. An upload that cannot read the list touches nothing.

STATE_RELEASE="${STATE_RELEASE:-gm-state}"
STATE_RETRY_WAITS="${STATE_RETRY_WAITS:-20 60}"

state_spare() {                 # gm-state.enc -> gm-state-next.enc
  echo "${1%.enc}-next.enc"
}

_state_wait() {                 # <try>: the wait after that try
  sleep "$(echo $STATE_RETRY_WAITS | cut -d' ' -f"$1")"
}

_state_list() {                 # <asset>: "createdAt name size" for it and its spare, uploaded only, newest first (a
  local asset="$1" spare out try # tie goes to <asset>, in every locale); non-zero if the release can't be read
  spare=$(state_spare "$asset")
  for try in 1 2 3; do
    if out=$(gh release view "$STATE_RELEASE" --json assets \
        --jq ".assets[] | select(.name == \"$asset\" or .name == \"$spare\") | \"\(.createdAt) \(.name) \(.size) \(.state)\"" < /dev/null); then
      printf '%s\n' "$out" | awk 'NF == 4 && $4 == "uploaded" {print $1, $2, $3}' | LC_ALL=C sort -r
      return 0
    fi
    echo "state_release: could not read the $STATE_RELEASE release's assets (try $try)" >&2
    [ "$try" -lt 3 ] && _state_wait "$try"
  done
  return 1
}

_state_field() {                # <listing> <name> <field 1-3>: that field of that name's line, or nothing
  printf '%s\n' "$1" | awk -v n="$2" -v f="$3" '$2 == n {print $f; exit}'
}

_state_put() {                  # <file> <name> <asset> <name's createdAt before, or nothing>: upload, check the size
  local file="$1" name="$2" asset="$3" before="$4" want got try dir now c s
  want=$(wc -c < "$file" | tr -d ' ')
  dir=$(mktemp -d)
  cp "$file" "$dir/$name" || { rm -rf "$dir"; return 1; }
  for try in 1 2 3; do
    if gh release upload "$STATE_RELEASE" "$dir/$name" --clobber < /dev/null; then
      got=$(_state_field "$(_state_list "$asset")" "$name" 3)
      [ "$got" = "$want" ] && { rm -rf "$dir"; return 0; }
      echo "state_release: $name uploaded, but the release lists it at '${got:-nothing}' bytes, not $want (try $try)"
    else
      echo "state_release: uploading $name failed (try $try)"
    fi
    [ "$try" -lt 3 ] && _state_wait "$try"
  done
  rm -rf "$dir"
  # A copy this upload made that is listed at the wrong size is broken, and the newest: a download would pick it. Take
  # it down. Only when the list can be read now, and the copy is not the one the release held before this upload
  # (its createdAt changed): a copy the release already had is never deleted here.
  if now=$(_state_list "$asset"); then
    c=$(_state_field "$now" "$name" 1); s=$(_state_field "$now" "$name" 3)
    if [ -n "$s" ] && [ "$s" != "$want" ] && [ "$c" != "$before" ]; then
      gh release delete-asset "$STATE_RELEASE" "$name" --yes < /dev/null \
        && echo "state_release: took down $name (listed at $s bytes, not $want)" \
        || echo "::error::state_release: $name is listed at $s bytes, not $want, and could not be taken down: delete it by hand before the next run"
    fi
  else
    echo "::error::state_release: could not read the release to check $name after the failed upload: if it is listed at a size other than $want, delete it by hand before the next run"
  fi
  return 1
}

state_upload() {                # <file> <asset>
  local file="$1" asset="$2" spare listing newest first second
  spare=$(state_spare "$asset")
  [ -s "$file" ] || { echo "::error::state_release: $file is missing or empty; nothing was uploaded"; return 1; }
  listing=$(_state_list "$asset") || {
    echo "::error::state_release: could not read the $STATE_RELEASE release, so nothing was uploaded: the release keeps what it had, and the new state is not up"
    return 1; }
  newest=$(printf '%s\n' "$listing" | awk 'NF {print $2; exit}')
  if [ "$newest" = "$spare" ]; then first="$asset"; second="$spare"; else first="$spare"; second="$asset"; fi
  if ! _state_put "$file" "$first" "$asset" "$(_state_field "$listing" "$first" 1)"; then
    if [ -n "$newest" ]; then
      echo "::error::the new state could not be uploaded as $first. $newest, the newest copy, was not touched: the next run starts from it"
    else
      echo "::error::the new state could not be uploaded as $first, and the release holds no copy of the state"
    fi
    return 1
  fi
  if ! _state_put "$file" "$second" "$asset" "$(_state_field "$listing" "$second" 1)"; then
    echo "::error::the new state is up only as $first: $second could not be replaced. The next run starts from $first."
    return 1
  fi
  echo "state_release: $asset and $spare up, $(wc -c < "$file" | tr -d ' ') bytes"
}

state_download() {              # <asset> <dir>
  local asset="$1" dir="$2" spare listing try c name size tmp mainsize
  spare=$(state_spare "$asset")
  for try in 1 2 3; do
    listing=$(_state_list "$asset") || { echo "state_release: could not read the $STATE_RELEASE release"; return 2; }
    [ -n "$listing" ] || { echo "state_release: the $STATE_RELEASE release has neither $asset nor $spare"; return 1; }
    mainsize=$(_state_field "$listing" "$asset" 3)
    while read -r c name size; do
      [ -n "$name" ] || continue
      tmp=$(mktemp -d)
      if gh release download "$STATE_RELEASE" -p "$name" -D "$tmp" --clobber < /dev/null \
         && [ -f "$tmp/$name" ] && [ "$(wc -c < "$tmp/$name" | tr -d ' ')" = "$size" ]; then
        # after a night a copy failed, the spare is the newest; it holds something else only if the sizes differ
        [ "$name" = "$asset" ] || [ "$mainsize" = "$size" ] \
          || echo "::warning::starting from $spare: $asset is missing, older or unreadable (a run could not replace it)"
        if mkdir -p "$dir" && mv "$tmp/$name" "$dir/$asset"; then rm -rf "$tmp"; return 0; fi
        rm -rf "$tmp"; echo "state_release: could not put $name in $dir"; return 4
      fi
      rm -rf "$tmp"
      echo "state_release: $name (listed at $size bytes) did not download whole (try $try)"
    done <<< "$listing"
    [ "$try" -lt 3 ] && _state_wait "$try"      # a run may be replacing the copies: read the list again
  done
  return 3
}
