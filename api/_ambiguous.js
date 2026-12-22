import { SavantError } from './_core.js'

// Names that belong to an NBA team and a D1 college team at once ("Oklahoma" is the Thunder's
// state and the Sooners' school). A bare one of these in a team argument gets a note that says
// which team the answer is about and asks the assistant to check with the person when the
// conversation has not made the league clear. Codes ("OKC") and full names ("Oklahoma City",
// "Sooners") are not ambiguous and get nothing.
const SHARED = {
  oklahoma: ['Oklahoma City Thunder', 'Oklahoma Sooners'],
  memphis: ['Memphis Grizzlies', 'Memphis Tigers'],
  utah: ['Utah Jazz', 'Utah Utes'],
  houston: ['Houston Rockets', 'Houston Cougars'],
  indiana: ['Indiana Pacers', 'Indiana Hoosiers'],
  miami: ['Miami Heat', 'Miami Hurricanes'],
  charlotte: ['Charlotte Hornets', 'Charlotte 49ers'],
  denver: ['Denver Nuggets', 'Denver Pioneers'],
  portland: ['Portland Trail Blazers', 'Portland Pilots'],
  washington: ['Washington Wizards', 'Washington Huskies'],
  minnesota: ['Minnesota Timberwolves', 'Minnesota Golden Gophers'],
  milwaukee: ['Milwaukee Bucks', 'Milwaukee Panthers'],
  detroit: ['Detroit Pistons', 'Detroit Mercy Titans'],
  boston: ['Boston Celtics', 'Boston College Eagles'],
  sacramento: ['Sacramento Kings', 'Sacramento State Hornets'],
  chicago: ['Chicago Bulls', 'Chicago State Cougars'],
  cleveland: ['Cleveland Cavaliers', 'Cleveland State Vikings'],
  neworleans: ['New Orleans Pelicans', 'New Orleans Privateers'],
}
const key = (q) => String(q || '').toLowerCase().replace(/[^a-z]/g, '')

// The note for a tool call, or null. `tool` is the tool's name; only nba_ and cbb_ tools take
// basketball teams.
export function teamNote(tool, args) {
  const side = tool.startsWith('cbb_') ? 1 : tool.startsWith('nba_') ? 0 : -1
  const pair = side >= 0 && args && SHARED[key(args.team)]
  if (!pair) return null
  const [now, col] = pair
  // the name that franchise wore in the season asked: "Washington" in 1990-91 is the Bullets (B220)
  const nba = side ? now : (teamOrNull(args.team, args.season) || { name: now }).name
  return `Note: "${args.team}" names both the NBA's ${nba} and the college ${col}. This answer is about the ${side ? `college ${col}` : `NBA's ${nba}`}. If the person has not made clear which they mean, ask them before going on${side ? ' (the nba_ tools have the NBA team)' : ' (the cbb_ tools have the college team)'}.`
}

// NBA names that are no D1 team's: on a cbb_ tool they would only fuzzy-match a wrong school
// ("Thunder" is close to Marshall's Thundering Herd), so they are turned back. Nicknames that
// are also D1 mascots (Hornets, Rockets, Bulls, Warriors, Hawks, Cavaliers, Mavericks,
// Grizzlies, Lakers, Blazers) are left out on purpose.
const NBA = {
  okc: 'Oklahoma City Thunder', oklahomacity: 'Oklahoma City Thunder', thunder: 'Oklahoma City Thunder', oklahomacitythunder: 'Oklahoma City Thunder',
  goldenstate: 'Golden State Warriors', gsw: 'Golden State Warriors', goldenstatewarriors: 'Golden State Warriors',
  celtics: 'Boston Celtics', bostonceltics: 'Boston Celtics', nets: 'Brooklyn Nets', brooklynnets: 'Brooklyn Nets',
  knicks: 'New York Knicks', newyorkknicks: 'New York Knicks', sixers: 'Philadelphia 76ers', ers: 'Philadelphia 76ers', philadelphiaers: 'Philadelphia 76ers',
  raptors: 'Toronto Raptors', torontoraptors: 'Toronto Raptors', pistons: 'Detroit Pistons', detroitpistons: 'Detroit Pistons',
  pacers: 'Indiana Pacers', indianapacers: 'Indiana Pacers', bucks: 'Milwaukee Bucks', milwaukeebucks: 'Milwaukee Bucks',
  chicagobulls: 'Chicago Bulls', clevelandcavaliers: 'Cleveland Cavaliers', cavs: 'Cleveland Cavaliers', atlantahawks: 'Atlanta Hawks',
  charlottehornets: 'Charlotte Hornets', heat: 'Miami Heat', miamiheat: 'Miami Heat', magic: 'Orlando Magic', orlandomagic: 'Orlando Magic',
  wizards: 'Washington Wizards', washingtonwizards: 'Washington Wizards', nuggets: 'Denver Nuggets', denvernuggets: 'Denver Nuggets',
  timberwolves: 'Minnesota Timberwolves', wolves: 'Minnesota Timberwolves', minnesotatimberwolves: 'Minnesota Timberwolves',
  trailblazers: 'Portland Trail Blazers', portlandtrailblazers: 'Portland Trail Blazers', jazz: 'Utah Jazz', utahjazz: 'Utah Jazz',
  clippers: 'LA Clippers', laclippers: 'LA Clippers', losangelesclippers: 'LA Clippers', losangeleslakers: 'Los Angeles Lakers',
  suns: 'Phoenix Suns', phoenixsuns: 'Phoenix Suns', sacramentokings: 'Sacramento Kings', dallasmavericks: 'Dallas Mavericks', mavs: 'Dallas Mavericks',
  houstonrockets: 'Houston Rockets', memphisgrizzlies: 'Memphis Grizzlies', pelicans: 'New Orleans Pelicans', neworleanspelicans: 'New Orleans Pelicans',
  spurs: 'San Antonio Spurs', sanantoniospurs: 'San Antonio Spurs',
}
export function nbaOnly(tool, args) {
  if (!tool.startsWith('cbb_') || !args || !args.team) return null
  const nba = NBA[key(args.team)]
  return nba ? `"${args.team}" is an NBA team (the ${nba}), not a college one; the nba_ tools have it. For a college team, use its school's name. If it is not clear which league the person means, ask them.` : null
}

// A team that was not found may be the other league's.
export function notFoundNote(tool) {
  if (tool.startsWith('cbb_')) return 'If the person meant an NBA team, the nba_ tools have it; if it is not clear which league they mean, ask them.'
  if (tool.startsWith('nba_')) return 'If the person meant a college team, the cbb_ tools have it; if it is not clear which league they mean, ask them.'
  return null
}

export const SHARED_NAMES = SHARED

// The thirty codes and the names nba.com gives them (LA Clippers, not Los Angeles).
export const FULL_NAME = {
  ATL: 'Atlanta Hawks', BOS: 'Boston Celtics', BKN: 'Brooklyn Nets', CHA: 'Charlotte Hornets', CHI: 'Chicago Bulls', CLE: 'Cleveland Cavaliers',
  DAL: 'Dallas Mavericks', DEN: 'Denver Nuggets', DET: 'Detroit Pistons', GSW: 'Golden State Warriors', HOU: 'Houston Rockets', IND: 'Indiana Pacers',
  LAC: 'LA Clippers', LAL: 'Los Angeles Lakers', MEM: 'Memphis Grizzlies', MIA: 'Miami Heat', MIL: 'Milwaukee Bucks', MIN: 'Minnesota Timberwolves',
  NOP: 'New Orleans Pelicans', NYK: 'New York Knicks', OKC: 'Oklahoma City Thunder', ORL: 'Orlando Magic', PHI: 'Philadelphia 76ers', PHX: 'Phoenix Suns',
  POR: 'Portland Trail Blazers', SAC: 'Sacramento Kings', SAS: 'San Antonio Spurs', TOR: 'Toronto Raptors', UTA: 'Utah Jazz', WAS: 'Washington Wizards',
}
// B220 (Dec 2026): every NBA team by the code its players carry in the season files, 1979-80 on, with the first and
// last season (start years) it wore that name; the last field is the franchise's code today. One list for every tool
// that takes a team, read for the season asked: "Hornets" in 2009-10 is New Orleans, and in 2001-02 Charlotte's first team.
// tools/bug-squash/b215_connector.mjs holds it to the codes in the data, season by season.
const ERAS = [
  ['ATL', 'Atlanta', 'Hawks', 1979], ['BOS', 'Boston', 'Celtics', 1979], ['CHI', 'Chicago', 'Bulls', 1979], ['CLE', 'Cleveland', 'Cavaliers', 1979],
  ['DAL', 'Dallas', 'Mavericks', 1980], ['DEN', 'Denver', 'Nuggets', 1979], ['DET', 'Detroit', 'Pistons', 1979], ['GSW', 'Golden State', 'Warriors', 1979],
  ['HOU', 'Houston', 'Rockets', 1979], ['IND', 'Indiana', 'Pacers', 1979], ['LAL', 'Los Angeles', 'Lakers', 1979], ['MIA', 'Miami', 'Heat', 1988],
  ['MIL', 'Milwaukee', 'Bucks', 1979], ['MIN', 'Minnesota', 'Timberwolves', 1989], ['NYK', 'New York', 'Knicks', 1979], ['ORL', 'Orlando', 'Magic', 1989],
  ['PHI', 'Philadelphia', '76ers', 1979], ['POR', 'Portland', 'Trail Blazers', 1979], ['SAS', 'San Antonio', 'Spurs', 1979], ['TOR', 'Toronto', 'Raptors', 1995],
  ['UTA', 'Utah', 'Jazz', 1979],
  ['PHO', 'Phoenix', 'Suns', 1979, 1995, 'PHX'], ['PHX', 'Phoenix', 'Suns', 1996],
  ['KCK', 'Kansas City', 'Kings', 1979, 1984, 'SAC'], ['SAC', 'Sacramento', 'Kings', 1985],
  ['SDC', 'San Diego', 'Clippers', 1979, 1983, 'LAC'], ['LAC', 'LA', 'Clippers', 1984],
  ['NJN', 'New Jersey', 'Nets', 1979, 2011, 'BKN'], ['BKN', 'Brooklyn', 'Nets', 2012],
  ['SEA', 'Seattle', 'SuperSonics', 1979, 2007, 'OKC'], ['OKC', 'Oklahoma City', 'Thunder', 2008],
  ['WSB', 'Washington', 'Bullets', 1979, 1995, 'WAS'], ['WAS', 'Washington', 'Bullets', 1996, 1996], ['WAS', 'Washington', 'Wizards', 1997],
  ['VAN', 'Vancouver', 'Grizzlies', 1995, 2000, 'MEM'], ['MEM', 'Memphis', 'Grizzlies', 2001],
  ['CHH', 'Charlotte', 'Hornets', 1988, 2001, 'CHA'], ['CHA', 'Charlotte', 'Bobcats', 2004, 2013], ['CHA', 'Charlotte', 'Hornets', 2014],
  ['NOH', 'New Orleans', 'Hornets', 2002, 2004, 'NOP'], ['NOK', 'New Orleans/Oklahoma City', 'Hornets', 2005, 2006, 'NOP'], ['NOH', 'New Orleans', 'Hornets', 2007, 2012, 'NOP'],
  ['NOP', 'New Orleans', 'Pelicans', 2013],
].map(([code, city, nick, from, to = Infinity, franchise = code]) => ({ code, city, nick, from, to, franchise, name: `${city} ${nick}` }))
// the same letters-only key as above, with digits kept: 76ers
const tkey = (q) => String(q || '').toLowerCase().replace(/[^a-z0-9]/g, '')
const CODE_ALIAS = { BRK: 'BKN', CHO: 'CHA', WSH: 'WAS', GS: 'GSW', SA: 'SAS', NY: 'NYK', NO: 'NOP', NJ: 'NJN', KC: 'KCK', SD: 'SDC', PHL: 'PHI', UTH: 'UTA' }
const NICK_ALIAS = {
  Cavaliers: ['cavs'], '76ers': ['sixers', 'seventysixers'], Mavericks: ['mavs'], Timberwolves: ['wolves', 'twolves'], 'Trail Blazers': ['blazers'],
  SuperSonics: ['sonics'], Knicks: ['knickerbockers'], Pelicans: ['pels'], Grizzlies: ['grizz'],
}
const CITY_ALIAS = { LAL: ['la'], LAC: ['losangeles'], NOK: ['neworleans', 'oklahomacity', 'oklahoma'], NOH: ['nola'], NOP: ['nola'], OKC: ['oklahoma'], PHI: ['philly'] }
for (const e of ERAS) {
  const cities = [tkey(e.city), ...(CITY_ALIAS[e.code] || [])], nicks = [tkey(e.nick), ...(NICK_ALIAS[e.nick] || [])]
  // a city, a nickname, a city with a nickname, a code with a nickname ("OKC Thunder")
  e.said = new Set([...cities, ...nicks, ...cities.flatMap((c) => nicks.map((n) => c + n)), ...nicks.map((n) => e.code.toLowerCase() + n)])
}
const startOf = (season) => { const y = parseInt(season, 10); return Number.isFinite(y) ? y : null }
const either = (es) => es.map((e) => `the ${e.name}`).join(' or ')

// A team argument, read for a season ('2009-10'; none means today): { code, name, note }. It takes a code, a city, a
// nickname or a full name. A name the franchise wore in another season finds the franchise, and `note` says which team
// that is; a city or a name with two teams is turned back with both named, so the person is asked.
export function nbaTeam(q, season) {
  const y = startOf(season), said = `"${String(q ?? '').trim()}"`, k = tkey(q), up = String(q ?? '').trim().toUpperCase()
  const live = (e) => (y == null ? e.to === Infinity : y >= e.from && y <= e.to)
  const when = y == null ? 'today' : `in ${season}`
  const one = (es, note) => {
    const teams = [...new Map(es.map((e) => [e.code, e])).values()]
    if (teams.length > 1) throw new SavantError(`${said} could be ${either(teams)}${y == null ? '' : ` ${when}`}. Ask which one is meant, then use its code (${teams.map((e) => e.code).join(' or ')}).`)
    return teams.length ? { code: teams[0].code, name: teams[0].name, note: note ? note(teams[0]) : null } : null
  }
  const moved = (e) => (e.said.has(k) ? null : `${said} is a name from another season: the franchise ${y == null ? 'is' : 'was'} the ${e.name} (${e.code}) ${when}.`)
  const franchises = (es) => { const f = new Set(es.map((e) => e.franchise)); return ERAS.filter((e) => live(e) && f.has(e.franchise)) }
  if (k) {
    const code = CODE_ALIAS[up] || up, coded = ERAS.filter((e) => e.code === code)
    if (coded.length) {
      const now = coded.find(live)
      if (now) return { code, name: now.name, note: null }
      const t = one(franchises(coded), (e) => (CODE_ALIAS[up] || coded.some((c) => c.name === e.name) ? null : moved(e)))
      if (t) return t
    }
    const t = one(ERAS.filter((e) => live(e) && e.said.has(k)))
      || one(franchises(ERAS.filter((e) => e.said.has(k))), moved)
      || (k.length > 2 ? one(ERAS.filter((e) => live(e) && [...e.said].some((n) => n.startsWith(k)))) : null)
    if (t) return t
  }
  const known = ERAS.filter((e) => e.code === up || e.said.has(k)).sort((a, b) => a.from - b.from)
  const yr = (n) => `${n}-${String(n + 1).slice(2)}`
  const gone = known.length && y != null ? ` On file: ${known.map((e) => `${e.name} ${yr(e.from)}${e.to === Infinity ? ' on' : e.to === e.from ? '' : ` to ${yr(e.to)}`}`).join(', ')}.` : ''
  throw new SavantError(`No team matches ${said}${y == null ? '' : ` ${when}`}.${gone} Use an abbreviation like BOS or a name like Celtics.`)
}
function teamOrNull(q, season) { try { return nbaTeam(q, season) } catch { return null } }
