# state_release.sh — GM Savant's encrypted state in and out of the gm-state pre-release, without ever leaving the
# release with no copy of it (B95). Sourced by gm_cloud_run.sh and mac_pull.sh; needs gh.
#
#   state_upload <file> <asset>     put <file> up as <asset>, checked; non-zero (with ::error::) if it could not be
#   state_download <asset> <dir>    the newer of <asset> and its spare, as <dir>/<asset>; non-zero if there is neither
#
# B95 (Dec 10 2026): `gh release upload --clobber` deletes the asset and then uploads the new one. At 00:52Z the
# upload of gm-state.enc got HTTP 502 after the delete, so the release was left with no state at all. The run still
# reported success, because the upload's exit code was never read. The next six cloud runs and the Mac's pull each
# failed with "no gm-state.enc", and GM Savant stopped for the day until the state was put back by hand.
#
# Now every upload goes up twice, one copy at a time, each checked before the next is touched:
#   1. as the spare, <asset> with "-next" before ".enc" (gm-state-next.enc); if that fails, <asset> is never touched,
#      so the release keeps yesterday's state, and the run fails;
#   2. as <asset> itself; if that fails, the spare already holds the new state, and the run fails.
# A copy counts as up when the release lists it at the file's size. Each upload is tried 3 times, 20 s and 60 s apart.
# A download takes whichever of the two the release made more recently, so a spare left by a failed second step is
# what the next run starts from.

STATE_RELEASE="${STATE_RELEASE:-gm-state}"
STATE_RETRY_WAITS="${STATE_RETRY_WAITS:-20 60}"

state_spare() {                 # gm-state.enc -> gm-state-next.enc
  echo "${1%.enc}-next.enc"
}

_state_size_listed() {          # the size the release lists for an asset, or nothing
  gh release view "$STATE_RELEASE" --json assets --jq ".assets[] | select(.name == \"$1\") | .size" 2>/dev/null | head -1
}

_state_created() {              # when the release made an asset, or nothing
  gh release view "$STATE_RELEASE" --json assets --jq ".assets[] | select(.name == \"$1\") | .createdAt" 2>/dev/null | head -1
}

_state_put() {                  # <file> <asset name>: upload, then check the release lists it at the file's size
  local file="$1" name="$2" want got try dir before
  want=$(wc -c < "$file" | tr -d ' ')
  before=$(_state_created "$name")
  dir=$(mktemp -d)
  cp "$file" "$dir/$name"
  for try in 1 2 3; do
    if gh release upload "$STATE_RELEASE" "$dir/$name" --clobber; then
      got=$(_state_size_listed "$name")
      [ "$got" = "$want" ] && { rm -rf "$dir"; return 0; }
      echo "state_release: $name uploaded, but the release lists it at '${got:-nothing}' bytes, not $want (try $try)"
    else
      echo "state_release: uploading $name failed (try $try)"
    fi
    [ $try -lt 3 ] && sleep "$(echo $STATE_RETRY_WAITS | cut -d' ' -f$try)"
  done
  rm -rf "$dir"
  # a copy this upload made that is listed at the wrong size is broken, and the newest: a download would pick it. Take
  # it down, so the other copy is read (if that fails too, the unpack fails on it and the run goes red). A copy the
  # release already had (yesterday's, untouched by a failed upload) is left alone.
  got=$(_state_size_listed "$name")
  if [ -n "$got" ] && [ "$got" != "$want" ] && [ "$(_state_created "$name")" != "$before" ]; then
    gh release delete-asset "$STATE_RELEASE" "$name" --yes \
      && echo "state_release: took down $name (listed at $got bytes, not $want)" \
      || echo "::error::state_release: $name is listed at $got bytes, not $want, and could not be taken down"
  fi
  return 1
}

state_upload() {
  local file="$1" asset="$2" spare
  spare=$(state_spare "$asset")
  [ -s "$file" ] || { echo "::error::state_release: $file is missing or empty; nothing was uploaded"; return 1; }
  if ! _state_put "$file" "$spare"; then
    echo "::error::the new state could not be uploaded as $spare; $asset was left as it was (yesterday's state)"
    return 1
  fi
  if ! _state_put "$file" "$asset"; then
    echo "::error::the new state is up only as $spare: $asset could not be replaced. The next run reads $spare."
    return 1
  fi
  echo "state_release: $asset and $spare up, $(wc -c < "$file" | tr -d ' ') bytes"
}

state_download() {
  local asset="$1" dir="$2" spare pick
  spare=$(state_spare "$asset")
  # the more recently made of the two: an asset uploaded again is a new asset, so createdAt is when its bytes went up
  pick=$(gh release view "$STATE_RELEASE" --json assets \
    --jq ".assets[] | select(.name == \"$asset\" or .name == \"$spare\") | \"\(.createdAt) \(.name)\"" 2>/dev/null \
    | sort -r | head -1 | cut -d' ' -f2)
  if [ -z "$pick" ]; then
    echo "state_release: the $STATE_RELEASE release has neither $asset nor $spare"
    return 1
  fi
  [ "$pick" = "$asset" ] || echo "::warning::starting from $spare: $asset is missing or older (a run could not replace it)"
  local tmp
  tmp=$(mktemp -d)
  gh release download "$STATE_RELEASE" -p "$pick" -D "$tmp" --clobber || { rm -rf "$tmp"; return 1; }
  mkdir -p "$dir" && mv "$tmp/$pick" "$dir/$asset"
  rm -rf "$tmp"
}
