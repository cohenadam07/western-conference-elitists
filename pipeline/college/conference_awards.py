"""The conference awards other people voted on: each league's all-conference teams, its all-defensive, all-freshman and all-newcomer teams, and
its Defensive Player, Freshman, Newcomer, Sixth Man and Most Improved Player of the Year (Adam, Jan 1, 2027). Player of the Year has its own
list, tools/savant-cbb/conference-poy.json.

    python3 pipeline/college/conference_awards.py pull 2026-27        fetch each league's season article from Wikipedia (about ten a minute)
    python3 pipeline/college/conference_awards.py read                both sources -> tools/savant-cbb/conference-awards.json, and what was left out

Two sources. First, what the leagues themselves published (record books, media guides, announcements), copied into
seed/conference_award_books.txt with the address of each. Then Wikipedia's article on each league's season ("2018-19 Ivy League men's
basketball season"), about two in three of which have the lists. Where both have a list the league's own counts, and any difference is printed
("DIFFERS") to be settled by hand. A league and season in neither is simply not in the file, and the page says so. Nothing is guessed:
  - a name counts only when it is a man who played for a team of that league that season, by our own files (names spelled another way: ALIAS,
    or the same school and last name, printed as "spelled" so each can be read);
  - a table naming men who were in the league only the year before or after is an article copied from another season: left out whole;
  - a list shorter than four, or whose Defensive Player (Freshman) of the Year is not on the all-defensive (all-freshman) team, is left out;
  - a list from a league's book with two or more names nobody in the league had is a misread one: left out;
  - an article whose Player of the Year is not the one on the league's own list is left out.
Where the coaches and the press each name a team (the Big Ten, the SEC), a man has the better of his two places. Honorable mention, academic and
preseason teams are not read. CBB_PUBLIC reads the season files from somewhere else, as in finishes.py.
"""
import collections
import difflib
import gzip
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
HOME = os.path.join(REPO, "public", "cbb")
CBB = os.environ.get("CBB_PUBLIC") or HOME
CACHE = os.environ.get("CONF_AWARDS_CACHE") or os.path.join(HERE, ".espn-cbb-cache", "conference-awards.json")
OUT = os.path.join(REPO, "tools", "savant-cbb", "conference-awards.json")
POY = os.path.join(REPO, "tools", "savant-cbb", "conference-poy.json")
BOOKS = os.path.join(HERE, "seed", "conference_award_books.txt")
LISTS = ["t1", "t2", "t3", "def", "fr", "new", "dpoy", "foy", "newc", "six", "mip"]
# ESPN's id for a league -> the names its season articles go by
LEAGUES = {
    "1": ["America East Conference"],
    "2": ["Atlantic Coast Conference"],
    "3": ["Atlantic 10 Conference"],
    "4": ["Big East Conference"],
    "5": ["Big Sky Conference"],
    "6": ["Big South Conference"],
    "7": ["Big Ten Conference"],
    "8": ["Big 12 Conference"],
    "9": ["Big West Conference"],
    "10": ["Colonial Athletic Association", "Coastal Athletic Association"],
    "11": ["Conference USA"],
    "12": ["Ivy League"],
    "13": ["Metro Atlantic Athletic Conference"],
    "14": ["Mid-American Conference"],
    "16": ["Mid-Eastern Athletic Conference"],
    "18": ["Missouri Valley Conference"],
    "19": ["Northeast Conference"],
    "20": ["Ohio Valley Conference"],
    "21": ["Pac-12 Conference", "Pacific-10 Conference"],
    "22": ["Patriot League"],
    "23": ["Southeastern Conference"],
    "24": ["Southern Conference"],
    "25": ["Southland Conference"],
    "26": ["Southwestern Athletic Conference"],
    "27": ["Sun Belt Conference"],
    "29": ["West Coast Conference"],
    "30": ["Western Athletic Conference"],
    "44": ["Mountain West Conference"],
    "45": ["Horizon League"],
    "46": ["Atlantic Sun Conference", "ASUN Conference"],
    "49": ["Summit League", "The Summit League"],
    "57": ["Great West Conference"],
    "62": ["American Athletic Conference", "American Conference"],
}
# (season, the article's name for him) -> our id: nicknames and changed names no rule would find, each looked up by hand
ALIAS = {
    ("2015-16", "sheldon mcclellan"): "57404",       # Sheldon Mac, Miami
    ("2013-14", "nigel hayes"): "66198", ("2014-15", "nigel hayes"): "66198", ("2015-16", "nigel hayes"): "66198", ("2016-17", "nigel hayes"): "66198",   # Nigel Hayes-Davis, Wisconsin
    ("2015-16", "william adala moto"): "61166",      # Arnaud William Adala Moto, Towson
    ("2019-20", "lee hyun jung"): "4592308",         # Hyunjung Lee, Davidson
    ("2020-21", "sherif kenney"): "4431790",         # Sherif Gross-Bullock, La Salle
    ("2025-26", "budd clark"): "5177275",            # Adam Clark, Seton Hall
    ("2024-25", "kameron taylor"): "5241756",        # Kam Taylor, UNC Asheville
    ("2020-21", "jeenathan williams"): "4397821", ("2021-22", "jeenathan williams"): "4397821",                      # Nate Williams, Buffalo
    ("2021-22", "kevin miller"): "4898283",          # Boopie Miller, Central Michigan
    ("2025-26", "obanla zion"): "5314171",           # Zion Obanla, Maryland Eastern Shore
    ("2014-15", "byron ashe"): "66948",              # B.K. Ashe, Mount St. Mary's
    ("2016-17", "grant williamstennessee"): "4066218",
    ("2023-24", "john ojiako"): "4592425",           # Ginika Ojiako, Coastal Carolina
    ("2022-23", "juan sebastian gorosito"): "4870444",   # Juanse Gorosito, Portland
    ("2022-23", "moe odum"): "5105457",              # Maurice Odum, Pacific
    ("2024-25", "tomas valur rastarson"): "5241071",     # Tomas Thrastarson, Washington State
    ("2015-16", "alec winterling"): "66469",         # Alec Wintering, Portland
    ("2013-14", "rodney elliot"): "66490",           # Rodney Elliott, UMBC
    ("2020-21", "pinky wiley"): "4283602",           # Johquin Wiley, Delaware State
    ("2022-23", "antonio madlock"): "4898331",       # TJ Madlock, Alabama State
    ("2016-17", "james scott"): "4067159",           # Monty Scott, Kennesaw State
    ("2010-11", "trevon harmon"): "41783",           # Trey Harmon, Cleveland State
    ("2011-12", "moe harkless"): "57023",            # Maurice Harkless, St. John's
    ("2023-24", "david jones"): "4713010",           # David Jones Garcia, Memphis
}


def rd(d, s):
    p = os.path.join(CBB, d, s + ".json.gz")
    return json.load(gzip.open(p if os.path.exists(p) else os.path.join(HOME, d, s + ".json.gz")))


def plain(n):
    n=unicodedata.normalize('NFKD',n.replace('ø','o').replace('Ø','O').replace('đ','d').replace('ı','i').replace('ł','l')).encode('ascii','ignore').decode().lower().replace('-',' ')
    n=re.sub(r'\b([a-z])\. ?([a-z])\.',r'\1\2 ',n); n=' '.join(re.sub(r"[^a-z ]",'',n).split())
    return re.sub(r'(?<=[a-z]) (jr|sr|ii|iii|iv|v)\b','',n)              # "J.R. Lynch" keeps his jr


def strip(x): return re.sub(r'<ref[^>]*?/>|<ref.*?</ref>','',re.sub(r'<!--.*?-->','',x,flags=re.S),flags=re.S)
ANY=r'preseason|pre-season|academic|district|draft|NCAA|tournament'; LAST=r'week|watch|all-american|national'
def skiphead(head): return bool(re.search(ANY,head,re.I) or re.search(LAST,head.split(' / ')[-1],re.I))
def clean(t):
    t=re.sub(r'<!--.*?-->','',t,flags=re.S); t=re.sub(r'<ref[^>]*?/>|<ref.*?</ref>','',t,flags=re.S)
    t=re.sub(r'\[\[(?:[^|\]]*\|)?([^\]]*)\]\]',r'\1',t)
    for _ in range(4): t=re.sub(r'\{\{(?:nowrap|small|sortname|center|nobr|big)\|([^{}]*)\}\}',lambda m:m.group(1).replace('|',' '),t,flags=re.I)
    t=re.sub(r'\{\{(?:ubl|unbulleted list|plainlist|flatlist|hlist|ublist)\|?([^{}]*)\}\}',lambda m:m.group(1).replace('|','\n'),t,flags=re.I)
    t=re.sub(r'\{\{[^{}]*\}\}','',t); t=re.sub(r"'''?",'',t); t=re.sub(r'<br ?/?>|</?br>|</p>|\\n','\n',t,flags=re.I); t=re.sub(r'<[^>]+>','',t)
    return html.unescape(t).replace('\xa0',' ')
def tables(x):
    """every wikitable as a grid of raw cells with spans filled, and the heading it sits under"""
    out=[]; heads=[]; x=strip(x)
    for m in re.finditer(r'^(=+)\s*(.*?)\s*=+\s*$|\{\|',x,re.M):
        if m.group(1): 
            heads=[h for h in heads if h[0]<len(m.group(1))]+[(len(m.group(1)),clean(m.group(2)))]; continue
        d=1;i=m.end()
        for k in re.finditer(r'\{\||\|\}(?!\})',x[m.end():]):
            d+=1 if k.group()=='{|' else -1
            if d==0: i=m.end()+k.start();break
        body=x[m.end():i]; body=re.sub(r'<!--.*?-->','',body,flags=re.S); body=re.sub(r'<ref[^>]*?/>|<ref.*?</ref>','',body,flags=re.S)
        pre=[l for l in clean(x[max(0,m.start()-250):m.start()]).split('\n') if l.strip()]; out.append((' / '.join(h[1] for h in heads),grid(body),caption(body) or (pre[-1].strip("' =:;*") if pre else '')))
    return out
def caption(body):
    m=re.match(r'[^\n]*\n\s*\|\+(.*)',body); c=clean(m.group(1)).split('|')[-1].strip("' ") if m else ''
    return c if c and label(c) else ''
def grid(body):
    rows=re.split(r'^\s*\|-.*$',body,flags=re.M); G=[]; span={}
    for r in rows:
        cells=[]
        for ln in re.split(r'\n(?=\s*[|!])',('\n'+r)):
            ln=ln.strip()
            if not ln or ln[0] not in '|!' : 
                continue
            if ln.startswith('|+') : continue
            h=ln[0]=='!'; ln=ln[1:]
            parts=re.split(r'\|\||!!' if h else r'\|\|',ln)
            for c in parts:
                a='';t=c
                q=re.match(r'([^\[\]{}|]*(?:\{\{[^{}]*\}\}[^\[\]{}|]*)*)\|(?!\|)(.*)',c,re.S)
                if q and ('=' in q.group(1) or not q.group(1).strip()): a,t=q.group(1),q.group(2)
                cs=int((re.search(r'colspan\s*=\s*"?\s*(\d+)',a) or [0,1])[1]); rs=int((re.search(r'rowspan\s*=\s*"?\s*(\d+)',a) or [0,1])[1])
                cells.append((clean(t).strip(),cs,rs,h))
        if not cells and not span: continue
        row=[];k=0;c=0
        while cells or c in span:
            if c in span:
                t,n,h=span[c]; row.append((t,h,True)); 
                if n>1: span[c]=(t,n-1,h)
                else: del span[c]
                c+=1;continue
            t,cs,rs,h=cells.pop(0)
            for _ in range(min(cs,12)):
                row.append((t,h,False)); 
                if rs>1: span[c]=(t,rs-1,h)
                c+=1
        # a row whose cells all come from spans above is an empty "|-": keep the spans
        if row: G.append(row)
    return G
NUM=[('1',r'\b(first|1st)\b'),('2',r'\b(second|2nd)\b'),('3',r'\b(third|3rd)\b')]
def label(t):
    """what an award's name cell says -> our key"""
    u=' '.join(plain(t.replace('/',' ').replace('1st','first').replace('2nd','second').replace('3rd','third')).split())
    if not u or len(u)>90 or 'preseason' in u: return None
    if re.search('honorable|coach|scholar|academic|sportsmanship|week',u): return 'skip'
    if re.search(r'tournament',u): return 'skip'
    if re.search(r'defens(e|ive)',u) and re.search(r'player|mvp',u) and 'team' not in u: return 'dpoy'
    if re.search(r'defens(e|ive)',u) and re.search('team|all',u): return 'def'
    if re.search(r'(freshman|freshmen|rookie|newcomer)s?\b.*team|all (freshm|rookie|newcomer)',u): return 'new' if 'newcomer' in u else 'fr'
    if re.search(r'newcomer',u): return 'newc'
    if re.search(r'freshman|rookie',u) and 'year' in u: return 'foy'
    if re.search(r'sixth|6th',u): return 'six'
    if re.search(r'most improved|improved player',u): return 'mip'
    if re.search(r'players? of the year|most valuable|\bmvp\b',u): return 'poy'
    for k,w in NUM:
        if re.search(w,u) and len(u)<60: return 't'+k
    if re.search(r'^all [a-z ]*(conference|league|team)',u) and len(u)<45: return 't0'
    return None


def nick(a): return {'mike':'michael','matt':'matthew','josh':'joshua','nick':'nicholas','zach':'zachary','alex':'alexander','chris':'christopher','dan':'daniel','joe':'joseph','rob':'robert','will':'william','ben':'benjamin','sam':'samuel','cam':'cameron','nate':'nathan','tony':'anthony','jon':'jonathan','greg':'gregory','jeff':'jeffrey','pat':'patrick','ken':'kenneth','tim':'timothy','steve':'steven','ed':'edward','dave':'david','andy':'andrew','drew':'andrew','max':'maxwell','vince':'vincent','ty':'tyler'}.get(a,a)
def find(piece,men):
    """the man a piece of text names, or None; 'two' when it could be either"""
    u=plain(re.split(r'[,–—(]| - ',piece)[0]); 
    u=re.sub(r'( (fr|so|gr|rs|r|redshirt|freshman|sophomore|junior|senior|graduate|g|f|c))+$','',u) if len(u.split())>2 else u
    if len(u.split())<2: return None,u
    hit=[m for m in men if plain(m[1])==u]
    if not hit: hit=[m for m in men if plain(m[1]).replace(' ','')==u.replace(' ','')]
    if not hit:
        a=u.split(); hit=[m for m in men if (b:=plain(m[1]).split()) and b[-1]==a[-1] and (nick(b[0])==nick(a[0]))]
    if not hit:                                                   # "KeVaughn Allen Florida", "Kevin Knox Fr., F, Kentucky"
        v=plain(piece); hit=[m for m in men if v.startswith(plain(m[1])+' ') or ' ' not in v[:1] and re.match(r' ?'.join(map(re.escape,plain(m[1]).replace(' ','')))+r'\b',v)]
        if len(hit)>1: hit=[max(hit,key=lambda m:len(m[1]))]
    if len(hit)>1:                                                # two men by that name: the school after it says which
        v=plain(piece); h=[m for m in hit if any(re.search(r'\b'+re.escape(k)+r'\b',v) for k in TEAM[m[2]])]
        if len(h)==1: hit=h
    return hit,u
TEAM = {}; FUZZ = []; SCHOOLS = set()
def junk(t,men):
    """not a man's name: a school, a score, a note"""
    u=plain(t)
    if u in SCHOOLS or re.search(r'unanimous|defeated|lost to|eliminated|not selected|selection|denotes|tie in|total wins|^w |^l |position',u) or re.search(r'\d\d.\d\d',t): return True
    return False
def close(t,men):
    """a man our list spells another way: same school and last name, or nearly the same letters. Each one is printed and read"""
    u=re.sub(r'( (fr|so|gr|gs|rs|r))+$','',plain(re.split(r'[,–—(]| - ',t)[0])); v=plain(t)
    at=[m for m in men if any(re.search(r'\b'+re.escape(k)+r'\b',v) for k in TEAM[m[2]])]
    a=u.split()
    if len(a)<2: return None
    h=[m for m in at if plain(m[1]).split()[-1:]==a[-1:] and plain(m[1])[:1]==u[:1]]
    if len(h)!=1: h=[m for m in men if difflib.SequenceMatcher(None,plain(m[1]),u).ratio()>=.84]
    return h[0] if len(h)==1 else None
def read(s,c,x,men,near):
    """every table on its own: one that names men who weren't in the league that season (an article copied from the year before) is left out whole"""
    parts=[]
    for part in blocks(s,c,x,men):
        g,ms=part; real=[]
        for k,t in ms:
            if junk(t,men) or len(plain(t).split())<2: continue
            m=ALIAS.get((s,plain(re.split(r'[,–—(]| - ',t)[0]))); m=next((q for q in men if q[0]==m),None) if m else close(t,men)
            if m: FUZZ.append((s,c,k,t,m[1],m[2])); g.setdefault(k,[]); m[0] in g[k] or g[k].append(m[0])
            else: real.append((k,t))
        n=sum(map(len,g.values())); old=[t for k,t in real if find(t,near)[0]]
        parts.append((g,real,old,n))
    got=collections.defaultdict(list); miss=[]
    for g,real,old,n in parts:
        if len(old)>=2 or len(real)>=3 and len(real)>n*.25: miss.append(('OLD' if len(old)>=2 else 'MANY',n,len(real),[t for _,t in real][:4])); continue
        miss+=real
        for k,l in g.items(): got[k]+=[i for i in l if i not in got[k]]
    return dict(got),miss
def blocks(s,c,x,men):
    got=collections.defaultdict(list); miss=[]; out=[]
    for head,G,pre in tables(x):
        if skiphead(head): continue
        if any(re.search(r'preseason|pre-season',c0[0],re.I) for r in G[:3] for c0 in r): continue
        out.append((dict(got),miss)); got=collections.defaultdict(list); miss=[]
        pend={}
        h0=[plain(t) for t,_,_ in (G[0] if G else [])]
        if h0 and h0[0] in ('name','player') and label(h0[0]) is None:
            k=(label(pre) if len(pre)<60 else None) or label(head.split(' / ')[-1])
            if k and k!='skip': G=[[(k,True,False),(t,False,False)] for r in G[1:] for t,_,_ in r[:1]]; pend=None
        one=None
        for r in G:
            if pend is not None:
                tx={t for t,_,_ in r}
                if len(tx)==1 and len(r)>=1:                       # a title row over names one to a row
                    l=label(next(iter(tx)))
                    if l: one=l if (len(G)>2 and l!='skip') else None
                elif one and not pend and label(r[0][0]) is None:
                    hit,u=find(r[0][0],men)
                    if hit and len(hit)==1:
                        if hit[0][0] not in got[one]: got[one].append(hit[0][0])
                        continue
                    if hit is not None and not re.search('school|class',u): miss.append((one,r[0][0][:50])); continue
            if pend is None:
                labs=[r[0][0]]
                hit,u=find(r[1][0],men)
                if hit and len(hit)==1: got[labs[0]].append(hit[0][0])
                elif hit is not None and r[1][0].strip(): miss.append((labs[0],r[1][0][:50]))
                continue
            labs=[label(t) for t,_,_ in r]
            # a header row: two or more team names side by side
            if sum(l is not None and re.match(r't\d|def|fr|new$|skip',l) is not None for l in labs)>=2 and len({t for t,_,_ in r})>1 and not any(isinstance(find(t,men)[0],list) and find(t,men)[0] for t,_,_ in r):
                pend=dict(enumerate(labs)); continue
            if labs and labs[0] and (not pend or labs[0] not in pend.values()) and len({t for t,_,_ in r})>1:
                keys=[labs[0]]*len(r); cells=r[1:]; off=1; pend={} if not pend else pend
                seq=[(labs[0],t) for t,_,sp in cells if not sp]
            elif pend: seq=[(pend.get(i),t) for i,(t,_,sp) in enumerate(r) if not sp]
            else: continue
            for k,t in seq:
                if not k or k=='skip': continue
                for piece in re.split(r'\n|;| and (?=[A-Z])|\*|•|&(?= [A-Z])',t):
                    if not piece.strip(): continue
                    hit,u=find(piece,men)
                    if hit is None: continue
                    if not hit: 
                        if len(u)<40: miss.append((k,piece.strip()[:60]))
                    elif len(hit)>1: miss.append((k,'TWO '+piece.strip()[:50]))
                    elif hit[0][0] not in got[k]: got[k].append(hit[0][0])
    out.append((dict(got),miss)); got=collections.defaultdict(list); miss=[]
    head='';hl=[]; x=strip(x)
    for ln in x.split('\n'):
        m=re.match(r'(=+)\s*(.*?)\s*=+\s*$',ln)
        if m: hl=[h for h in hl if h[0]<len(m.group(1))]+[(len(m.group(1)),clean(m.group(2)))]; head=' / '.join(h[1] for h in hl); continue
        if not re.search('award|honor|all-',head,re.I) or skiphead(head): continue
        if ln[:1] in '*:#' or ln.startswith("'''"):
            t=clean(ln).strip('*:# '); q=re.match(r'([^:–—]{6,60}?)\s*(?::|–|—| - )\s*(.+)',t)
            if not q: continue
            k=label(q.group(1))
            if not k or k=='skip': continue
            for piece in re.split(r';| and (?=[A-Z])|&(?= [A-Z])',q.group(2)) if k in('poy','dpoy','foy','six','mip','newc') else re.split(r',|;| and (?=[A-Z])',q.group(2)):
                hit,u=find(piece,men)
                if hit and len(hit)==1:
                    if hit[0][0] not in got[k]: got[k].append(hit[0][0])
                elif hit is not None and not hit and k in('poy','dpoy','foy','six','mip','newc'): miss.append((k,piece.strip()[:50]))
    out.append((dict(got),miss)); return out


def names(n):
    k = plain(n); o = {k}
    if k.endswith(" st"):
        o.add(k + "ate")
    return list(o | {plain(a) for a in SHORT.get(n, [])})


# short names the articles use for a school
SHORT = {"Mississippi State": ["miss state"], "Ole Miss": ["mississippi"], "Kansas State": ["ksu", "k state"], "Texas Tech": ["tt", "ttu"], "UConn": ["connecticut"], "Long Island University": ["liu", "liu brooklyn"], "Miami (OH)": ["miami"]}


def roster(s):
    """{league: [(id, name, team id)]} and the teams' names, by the league each team was in that season"""
    lg = {t: x["c"][0] for t, x in json.load(gzip.open(os.path.join(HOME, "finish", s + ".json.gz")))["teams"].items() if x.get("c")}
    by = collections.defaultdict(list)
    for p in rd("s", s)["players"]:
        if str(p[2]) in lg:
            by[lg[str(p[2])]].append((str(p[0]), p[1], str(p[2])))
    return by, {str(t["id"]): t["name"] for t in rd("teams", s)["teams"]}


SHORTS = []


def settle(got, poy):
    """a season's lists with the doubtful ones taken out, and why. got: {key: [id]}, poy: the ids of the league's Player of the Year"""
    why = []
    if got.get("poy") and poy and set(got["poy"]) != set(poy):
        return {}, ["its Player of the Year is not the one on the league's own list"]
    g = {k: list(v) for k, v in got.items() if k in LISTS and v}
    for a, b in (("t1", "t2"), ("t1", "t3"), ("t2", "t3")):            # the better of his two places
        if a in g and b in g:
            g[b] = [i for i in g[b] if i not in g[a]]
    for one, team in (("dpoy", "def"), ("foy", "fr")):
        if g.get(one) and g.get(team) and not set(g[one]) <= set(g[team]):
            why.append(f"{team}: without the {one}"); del g[team]
    if poy and g.get("t1") and not set(poy) <= set(g["t1"]):
        why.append("t1: without the Player of the Year")
        for k in ("t1", "t2", "t3"):
            g.pop(k, None)
    for k in LISTS[:6]:
        if k in g and len(got[k]) == 4:
            SHORTS.append(k)
        if k in g and len(got[k]) < 4:
            why.append(f"{k}: only {len(got[k])}"); del g[k]
    return g, why


def books():
    """{season: {league: {list: [name (school)]}}} from the leagues' own record books and announcements"""
    B = collections.defaultdict(lambda: collections.defaultdict(dict))
    for l in open(BOOKS):
        m = re.match(r"(\d+) (\d{4}-\d\d) (\w+): (.+)", l)
        if m:
            B[m[2]][m[1]][m[3]] = m[4].split("; ")
    return B


def read_book(s, c, lists, men):
    """a league's own lists, matched the same way. Two names nobody in the league had means a list was misread or is another year's: left out"""
    got, miss = {}, []
    for k, L in lists.items():
        ids, no = [], []
        for t in L:
            a = ALIAS.get((s, plain(t.split("(")[0]))); hit = [m for m in men if m[0] == a] if a else find(t, men)[0]
            if hit and len(hit) == 1:
                ids.append(hit[0][0])
            elif not hit and (m := close(t, men)):
                FUZZ.append((s, c, k, t, m[1], m[2])); ids.append(m[0])
            else:
                no.append(t)
        miss += [(k, "book", t) for t in no]
        if len(no) < 2 and ids:
            got[k] = list(dict.fromkeys(ids))
    return got, miss


def articles(s):
    return [(c, f"{s[:4]}–{s[5:]} {n} men's basketball season") for c, L in LEAGUES.items() for n in L]


def build(pages):
    poy = json.load(open(POY))["leagues"]; idx = [x["season"] for x in json.load(gzip.open(os.path.join(HOME, "index.json.gz")))["seasons"]]
    B = books(); seasons = sorted({f"{t[:4]}-{t[5:7]}" for t in pages} | set(B)); R = {}; out = {}; left = []
    have = lambda s: os.path.exists(os.path.join(HOME, "finish", s + ".json.gz")) and any(os.path.exists(os.path.join(d, "s", s + ".json.gz")) for d in (CBB, HOME))

    def ros(s):
        if s not in R:
            R[s] = roster(s) if have(s) else ({}, {})
        return R[s]
    for s in seasons:
        if not have(s):
            continue
        by, tn = ros(s); y = int(s[:4]); near = [ros(f"{z}-{(z + 1) % 100:02d}")[0] for z in (y - 1, y + 1)]
        TEAM.update({i: names(n) for i, n in tn.items()})
        for c, t in articles(s):
            text, men = (pages.get(t) or [None, None])[1], by.get(c, [])
            book = B.get(s, {}).get(c, {})
            if not (text or book) or not men or c in out.get(s, {}):
                continue
            SCHOOLS.clear(); SCHOOLS.update(k for m in men for k in TEAM[m[2]])
            got, miss = read(s, c, text or "", men, [m for n in near for m in n.get(c, [])])
            # the league's own list has more than one name where the press and the coaches differ: the article may have either
            P = [m[0] for n in poy.get(c, {}).get(s, []) for m in men if plain(m[1]).replace(" ", "") == plain(n).replace(" ", "")]
            if got.get("poy") and set(got["poy"]) < set(P):
                got["poy"] = P
            mine, lost = read_book(s, c, book, men); nm = {m[0]: m[1] for m in men}
            for k, ids in mine.items():
                if got.get(k) and set(got[k]) != set(ids):
                    left.append((s, c, "DIFFERS", k, "book " + str([nm[i] for i in ids if i not in got[k]]), "article " + str([nm[i] for i in got[k] if i not in ids])))
                got[k] = ids
            miss += lost
            SHORTS.clear(); g, why = settle(got, P); SHORTS and print("short |", s, c, SHORTS)
            left += [(s, c, *w) for w in miss if w[0] != "poy"] + [(s, c, "LEFT OUT", w) for w in why]
            if g:
                out.setdefault(s, {})[c] = {k: [i + " " + nm[i] for i in g[k]] for k in LISTS if g.get(k)}
    return out, left


def pull(seasons):
    """ten articles to a request, and as long a wait as Wikipedia asks for"""
    have = json.load(open(CACHE)) if os.path.exists(CACHE) else {}; want = [t for s in seasons for _, t in articles(s) if t not in have]; i = tries = 0
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    while i < len(want) and tries < 200:
        part, got, moved, cont = want[i:i + 10], {}, {}, {}
        try:
            while True:
                q = dict(action="query", prop="revisions", rvprop="content", rvslots="main", redirects=1, titles="|".join(part), format="json", formatversion=2, maxlag=5, **cont)
                d = json.load(urllib.request.urlopen(urllib.request.Request("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(q), headers={"User-Agent": "stats-research-script/1.0"}), timeout=40))
                if "error" in d:
                    raise OSError(d["error"].get("code"))
                for x in d["query"].get("normalized", []) + d["query"].get("redirects", []):
                    moved[x["from"]] = x["to"]
                got.update({p["title"]: p["revisions"][0]["slots"]["main"]["content"] for p in d["query"]["pages"] if p.get("revisions")})
                if "continue" not in d:
                    break
                cont = d["continue"]; time.sleep(8)
        except urllib.error.HTTPError as e:
            tries += 1; time.sleep(int(e.headers.get("Retry-After") or 60) + 5); continue
        except OSError:
            tries += 1; time.sleep(30); continue
        for t in part:
            r = t
            for _ in range(4):
                r = moved.get(r, r)
            have[t] = [r, got.get(r)]
        json.dump(have, open(CACHE, "w")); i += 10; print(min(i, len(want)), "of", len(want), flush=True); time.sleep(12)


def write(out):
    """one league to a line, so a change reads as one. Seasons not read this time stay as they were"""
    old = json.load(open(OUT))["seasons"] if os.path.exists(OUT) else {}
    S = {**old, **out}
    body = ",\n".join(f' {json.dumps(s)}: {{\n' + ",\n".join(f"  {json.dumps(c)}: {json.dumps(S[s][c], ensure_ascii=False)}" for c in sorted(S[s], key=int)) + "\n }" for s in sorted(S))
    with open(OUT, "w") as f:
        f.write('{"about": ' + json.dumps(ABOUT, ensure_ascii=False) + ',\n"source": "https://en.wikipedia.org (each league\'s season article, CC BY-SA 4.0: facts read from it, not its text), and the leagues\' own record books and announcements listed in pipeline/college/seed/conference_award_books.txt",\n"seasons": {\n' + body + "\n}}\n")


ABOUT = "All-conference teams (t1 first, t2 second, t3 third), all-defensive (def), all-freshman (fr) and all-newcomer (new) teams, and the Defensive Player (dpoy), Freshman (foy), Newcomer (newc), Sixth Man (six) and Most Improved Player (mip) of the Year, by season and ESPN's id for the league. Each man is our player id and name. Made by pipeline/college/conference_awards.py, which says how a name or a list gets in. A league, a season or an award that is missing was not confirmed."


def main(argv):
    if argv[:1] == ["pull"]:
        return pull(argv[1:])
    out, left = build(json.load(open(CACHE)))
    for x in FUZZ:
        print("spelled |", *x[:5], sep=" | ")
    for x in left:
        print("left out |", *x, sep=" | ")
    write(out); print("conference awards:", sum(len(x) for x in out.values()), "league seasons")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
