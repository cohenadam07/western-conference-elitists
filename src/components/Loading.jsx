// The site's one loader: the WCE progress meter and a skeleton (public/wce-load.js, LOADING.md).
// index.html loads that script before the app, so the tag works anywhere in the React pages.
//   <Loading kind="board" label="Loading the standings" size="sm" />
export default function Loading({ kind = 'title rows', label = 'Loading', size, skin, className }) {
  return <wce-loading kind={kind} label={label} size={size} skin={skin} class={className}>{label}…</wce-loading>
}

// fetch with its bytes counted, so the meter shows real progress
export const loadFetch = (url, options) => (window.wceLoad ? window.wceLoad.fetch : window.fetch)(url, options)
