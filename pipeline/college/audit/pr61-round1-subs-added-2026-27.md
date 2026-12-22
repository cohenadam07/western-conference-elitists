# PR #61, round 1: every lineup change the box-minutes repair adds, 2026-27

95 changes in 28 repaired sides (1,780 games, the Mac's ESPN cache of Dec 3 2026; PR code rebased on e2e46e3f0b, PYTHONHASHSEED=0).
A change is a personnel difference between two consecutive plays that the repaired lineups have and the unrepaired ones don't.

- **lasts**: seconds to the side's next change in the repaired lineups (0 = a flicker at one clock or at 0:00).
- **moved**: the same men in and out, taken from another play of the period.
- **ESPN sub log**: ESPN's own substitution rows for the two men up to the change. *with the log*: the outgoing man was last logged out, or the incoming man last logged in, and neither the other way; *against the log*: the outgoing man was last logged in, or the incoming man last logged out.
- **reviewer**: the independent check by eye against ESPN (10 random real changes, seed 61).
- **minutes**: box / rebuilt without the repair / with it.

Summary: 26 last no game time; 69 real (6 moved); 44 with the log, 25 against it (15 sides). Reviewer: 7 supported, 3 contradicted, all 3 against the log.

| # | ESPN game | date | game | team | clock | in | out | lasts (s) | moved | ESPN sub log | reviewer | minutes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 401928357 | 2026-11-02 | NCF at FIU | FIU | 1st 16:08 | CJ Hall | Jaylin Payne | 61 |  | against the log |  | Jaylin Payne 14 / 16.3 / 13.98; CJ Hall 7 / 6.35 / 6.97 |
| 1 | 401928357 | 2026-11-02 | NCF at FIU | FIU | 1st 15:07 | Jaylin Payne | CJ Hall | 34 |  | with the log |  | Jaylin Payne 14 / 16.3 / 13.98; CJ Hall 7 / 6.35 / 6.97 |
| 2 | 401928357 | 2026-11-02 | NCF at FIU | FIU | 2nd 6:25 | Corey Caulker | Jaylin Payne | 78 |  | with the log |  | Corey Caulker 26 / 23.45 / 25.15; Jaylin Payne 14 / 16.3 / 13.98 |
| 3 | 401928357 | 2026-11-02 | NCF at FIU | FIU | 2nd 5:07 | Jaylin Payne | CJ Hall | 24 |  | against the log |  | Jaylin Payne 14 / 16.3 / 13.98; CJ Hall 7 / 6.35 / 6.97 |
| 4 | 401928357 | 2026-11-02 | NCF at FIU | FIU | 2nd 4:43 | CJ Hall | Corey Caulker | 46 |  | against the log | contradicted | Corey Caulker 26 / 23.45 / 25.15; CJ Hall 7 / 6.35 / 6.97 |
| 5 | 401921766 | 2026-11-02 | NIA at WVU | WVU | 2nd 6:57 | Mouhamed Sylla | Brenen Lorient | 84 |  | with the log |  | Brenen Lorient 24 / 30.73 / 24.77; Mouhamed Sylla 17 / 16.5 / 17.12 |
| 6 | 401921766 | 2026-11-02 | NIA at WVU | WVU | 2nd 2:01 | Brenen Lorient | Aliou Dioum | 26 |  | against the log |  | Brenen Lorient 24 / 30.73 / 24.77; Aliou Dioum 4 / 3 / 3.73 |
| 7 | 401921766 | 2026-11-02 | NIA at WVU | WVU | 2nd 1:35 | Aliou Dioum | Brenen Lorient | 18 |  | with the log | supported | Brenen Lorient 24 / 30.73 / 24.77; Aliou Dioum 4 / 3 / 3.73 |
| 8 | 401921766 | 2026-11-02 | NIA at WVU | WVU | 2nd 1:17 | Brenen Lorient | Amadou Seini | 0 |  | no game time |  | Brenen Lorient 24 / 30.73 / 24.77; Amadou Seini 16 / 14.25 / 15.8 |
| 9 | 401921766 | 2026-11-02 | NIA at WVU | WVU | 2nd 1:17 | Amadou Seini | Brenen Lorient | 44 |  | with the log |  | Brenen Lorient 24 / 30.73 / 24.77; Amadou Seini 16 / 14.25 / 15.8 |
| 10 | 401921766 | 2026-11-02 | NIA at WVU | WVU | 2nd 0:33 | Brenen Lorient | Max Olejasz | 33 |  | against the log |  | Brenen Lorient 24 / 30.73 / 24.77; Max Olejasz 2 / 1.72 / 1.72 |
| 11 | 401925887 | 2026-11-02 | COLC at UNCO | UNCO | 1st 1:07 | Chiante' Tramble | Andrew Crawford | 67 |  | with the log |  | Andrew Crawford 19 / 20.75 / 19.63; Chiante' Tramble 15 / 14.83 / 14.83 |
| 12 | 401925887 | 2026-11-02 | COLC at UNCO | UNCO | 1st 0:00 | Andrew Crawford | Jeremiah Hammond | 0 |  | no game time |  | Andrew Crawford 19 / 20.75 / 19.63; Jeremiah Hammond 17 / 15.83 / 16.95 |
| 13 | 401920133 | 2026-11-05 | STN at CSUB | CSUB | 2nd 7:45 | Pietro Iannuzzi | Kristian Payne | 32 |  | with the log |  | Kristian Payne 15 / 17.28 / 15.17; Pietro Iannuzzi 19 / 16.4 / 18.52 |
| 14 | 401920133 | 2026-11-05 | STN at CSUB | CSUB | 2nd 5:38 | Kristian Payne | Pietro Iannuzzi | 0 |  | no game time |  | Kristian Payne 15 / 17.28 / 15.17; Pietro Iannuzzi 19 / 16.4 / 18.52 |
| 15 | 401922248 | 2026-11-06 | UWF at FIU | UWF | 1st 3:28 | Sano Rutatika | Alex Godley Jr. | 9 | from 1:40 | with the log |  | Alex Godley Jr. 30 / 29.43 / 30.28; Sano Rutatika 16 / 13.72 / 15.52 |
| 16 | 401922248 | 2026-11-06 | UWF at FIU | UWF | 1st 0:49 | Daylon Dickerson | Eze Wali | 40 |  | against the log |  | Daylon Dickerson 19 / 22.58 / 19.93; Eze Wali 27 / 26.6 / 26.6 |
| 17 | 401920305 | 2026-11-06 | GASO at GT | GASO | 1st 14:34 | Jeromy Davis | Josh Dixon | 28 |  | against the log |  | Josh Dixon 28 / 28.7 / 27.95; Jeromy Davis 17 / 15.88 / 16.63 |
| 18 | 401920305 | 2026-11-06 | GASO at GT | GASO | 1st 13:49 | Josh Dixon | Jeromy Davis | 110 |  | with the log |  | Josh Dixon 28 / 28.7 / 27.95; Jeromy Davis 17 / 15.88 / 16.63 |
| 19 | 401925097 | 2026-11-06 | AMCC at UL | AMCC | 2nd 8:46 | Daniel Michelini-Jackson | CJ Worsham | 32 | from 7:56 | with the log | supported | Daniel Michelini-Jackson 27 / 25.93 / 26.77; CJ Worsham 13 / 14.33 / 13.5 |
| 20 | 401920807 | 2026-11-06 | NKU at TA&M | TA&M | 2nd 2:57 | Rylan Griffen | Mackenzie Mgbako | 88 |  | with the log | supported | Rylan Griffen 16 / 14.27 / 15.73; Mackenzie Mgbako 28 / 30.37 / 28.9 |
| 21 | 401920807 | 2026-11-06 | NKU at TA&M | TA&M | 2nd 1:29 | Mackenzie Mgbako | Josh Irving | 28 |  | against the log |  | Mackenzie Mgbako 28 / 30.37 / 28.9; Josh Irving 10 / 9.68 / 9.68 |
| 22 | 401916304 | 2026-11-06 | STMN at MINN | MINN | 2nd 15:09 | Nolan Groves | Malick Kordel | 56 | from 13:17 | with the log |  | Nolan Groves 29 / 27.37 / 29.23; Malick Kordel 6 / 8.43 / 6.57 |
| 23 | 401919824 | 2026-11-07 | PSSH at MERC | MERC | 2nd 2:19 | Or Faran | Jake Lemelman | 139 |  | with the log | supported | Jake Lemelman 29 / 31.47 / 29.15; Or Faran 16 / 13.17 / 15.48 |
| 24 | 401919824 | 2026-11-07 | PSSH at MERC | MERC | 2nd 0:00 | Jake Lemelman | Or Faran | 0 |  | no game time |  | Jake Lemelman 29 / 31.47 / 29.15; Or Faran 16 / 13.17 / 15.48 |
| 25 | 401921174 | 2026-11-07 | UTM at IUIN | IUIN | 2nd 10:54 | Kameron Tinsley | Reece Hagy | 18 |  | with the log |  | Reece Hagy 14 / 25.03 / 14.48; Kameron Tinsley 30 / 28.25 / 30.27 |
| 26 | 401921174 | 2026-11-07 | UTM at IUIN | IUIN | 2nd 7:51 | Reece Hagy | Markus Pastorcic-Straun | 0 |  | no game time |  | Reece Hagy 14 / 25.03 / 14.48; Markus Pastorcic-Straun 14 / 12.07 / 13.75 |
| 27 | 401921174 | 2026-11-07 | UTM at IUIN | IUIN | 2nd 7:51 | Markus Pastorcic-Straun | Reece Hagy | 0 |  | no game time |  | Reece Hagy 14 / 25.03 / 14.48; Markus Pastorcic-Straun 14 / 12.07 / 13.75 |
| 28 | 401921174 | 2026-11-07 | UTM at IUIN | IUIN | 2nd 5:32 | Reece Hagy | Peyton Heiss | 21 |  | against the log |  | Reece Hagy 14 / 25.03 / 14.48; Peyton Heiss 31 / 24.18 / 31.03 |
| 29 | 401921174 | 2026-11-07 | UTM at IUIN | IUIN | 2nd 5:11 | Peyton Heiss | Reece Hagy | 4 |  | with the log | supported | Reece Hagy 14 / 25.03 / 14.48; Peyton Heiss 31 / 24.18 / 31.03 |
| 30 | 401921174 | 2026-11-07 | UTM at IUIN | IUIN | 2nd 0:00 | Reece Hagy | Peyton Heiss | 0 |  | no game time |  | Reece Hagy 14 / 25.03 / 14.48; Peyton Heiss 31 / 24.18 / 31.03 |
| 31 | 401921815 | 2026-11-09 | SIUE at MIZ | MIZ | 1st 8:10 | Toni Bryant | Luke Northweather | 82 |  | with the log |  | Luke Northweather 3 / 4.25 / 2.88; Toni Bryant 34 / 31.63 / 33 |
| 32 | 401921815 | 2026-11-09 | SIUE at MIZ | MIZ | 1st 6:48 | Luke Northweather | Toni Bryant | 16 |  | against the log |  | Luke Northweather 3 / 4.25 / 2.88; Toni Bryant 34 / 31.63 / 33 |
| 33 | 401917915 | 2026-11-10 | ECCL at CARK | CARK | 2nd 9:55 | Isaiah Templeton | Tucker Anderson | 36 |  | with the log |  | Tucker Anderson 17 / 27.47 / 17.98; Isaiah Templeton 17 / 14.27 / 16.38 |
| 34 | 401917915 | 2026-11-10 | ECCL at CARK | CARK | 2nd 9:18 | R.J. Newton | Andrew Hoerner | 32 |  | with the log | supported | R.J. Newton 14 / 13.4 / 13.93; Andrew Hoerner 20 / 16.03 / 19.68 |
| 35 | 401917915 | 2026-11-10 | ECCL at CARK | CARK | 2nd 8:46 | Tucker Anderson | Simm-Marten Saadi | 26 |  | against the log |  | Tucker Anderson 17 / 27.47 / 17.98; Simm-Marten Saadi 20 / 19.9 / 19.9 |
| 36 | 401917915 | 2026-11-10 | ECCL at CARK | CARK | 2nd 8:20 | Simm-Marten Saadi | Tucker Anderson | 24 |  | with the log |  | Tucker Anderson 17 / 27.47 / 17.98; Simm-Marten Saadi 20 / 19.9 / 19.9 |
| 37 | 401917915 | 2026-11-10 | ECCL at CARK | CARK | 2nd 7:56 | Tucker Anderson | Harry Beauchamp | 0 |  | no game time |  | Tucker Anderson 17 / 27.47 / 17.98; Harry Beauchamp 16 / 14.98 / 16 |
| 38 | 401917915 | 2026-11-10 | ECCL at CARK | CARK | 2nd 7:56 | Harry Beauchamp | Tucker Anderson | 45 |  | with the log |  | Tucker Anderson 17 / 27.47 / 17.98; Harry Beauchamp 16 / 14.98 / 16 |
| 39 | 401917915 | 2026-11-10 | ECCL at CARK | CARK | 2nd 7:11 | Tucker Anderson | J.C. Shulman | 0 |  | no game time |  | Tucker Anderson 17 / 27.47 / 17.98; J.C. Shulman 15 / 13.97 / 14.72 |
| 40 | 401917915 | 2026-11-10 | ECCL at CARK | CARK | 2nd 7:11 | J.C. Shulman | Tucker Anderson | 35 |  | with the log |  | Tucker Anderson 17 / 27.47 / 17.98; J.C. Shulman 15 / 13.97 / 14.72 |
| 41 | 401917915 | 2026-11-10 | ECCL at CARK | CARK | 2nd 6:10 | Tucker Anderson | R.J. Young | 0 |  | no game time |  | Tucker Anderson 17 / 27.47 / 17.98; R.J. Young 16 / 14.63 / 15.58 |
| 42 | 401917915 | 2026-11-10 | ECCL at CARK | CARK | 2nd 6:10 | R.J. Young | Tucker Anderson | 51 |  | with the log |  | Tucker Anderson 17 / 27.47 / 17.98; R.J. Young 16 / 14.63 / 15.58 |
| 43 | 401917915 | 2026-11-10 | ECCL at CARK | CARK | 2nd 2:56 | Tucker Anderson | Andrew Hoerner | 0 |  | no game time |  | Tucker Anderson 17 / 27.47 / 17.98; Andrew Hoerner 20 / 16.03 / 19.68 |
| 44 | 401917915 | 2026-11-10 | ECCL at CARK | CARK | 2nd 2:56 | Andrew Hoerner | Tucker Anderson | 176 |  | with the log |  | Tucker Anderson 17 / 27.47 / 17.98; Andrew Hoerner 20 / 16.03 / 19.68 |
| 45 | 401917915 | 2026-11-10 | ECCL at CARK | CARK | 2nd 0:00 | Tucker Anderson | Andrew Hoerner | 0 |  | no game time |  | Tucker Anderson 17 / 27.47 / 17.98; Andrew Hoerner 20 / 16.03 / 19.68 |
| 46 | 401911275 | 2026-11-11 | BING at MISE | BING | 2nd 10:14 | Jayden Kelsey | Dylan Godfrey | 27 |  | with the log |  | Dylan Godfrey 16 / 26.63 / 16.78; Jayden Kelsey 32 / 30.45 / 31.65 |
| 47 | 401911275 | 2026-11-11 | BING at MISE | BING | 2nd 6:29 | Dylan Godfrey | Jayden Kelsey | 13 |  | against the log |  | Dylan Godfrey 16 / 26.63 / 16.78; Jayden Kelsey 32 / 30.45 / 31.65 |
| 48 | 401911275 | 2026-11-11 | BING at MISE | BING | 2nd 6:16 | Jayden Kelsey | Dylan Godfrey | 12 |  | with the log |  | Dylan Godfrey 16 / 26.63 / 16.78; Jayden Kelsey 32 / 30.45 / 31.65 |
| 49 | 401911275 | 2026-11-11 | BING at MISE | BING | 2nd 1:39 | Dylan Godfrey | Kofi Peyton | 10 |  | against the log |  | Dylan Godfrey 16 / 26.63 / 16.78; Kofi Peyton 24 / 17.78 / 23.92 |
| 50 | 401911275 | 2026-11-11 | BING at MISE | BING | 2nd 1:29 | Kofi Peyton | Dylan Godfrey | 89 |  | with the log |  | Dylan Godfrey 16 / 26.63 / 16.78; Kofi Peyton 24 / 17.78 / 23.92 |
| 51 | 401911275 | 2026-11-11 | BING at MISE | BING | 2nd 0:00 | Dylan Godfrey | Konstantin Popovic | 0 |  | no game time |  | Dylan Godfrey 16 / 26.63 / 16.78; Konstantin Popovic 6 / 3.08 / 5.6 |
| 52 | 401925755 | 2026-11-13 | UNI at MSU | MSU | 2nd 11:39 | Ethan Taylor | Jordan Scott | 69 |  | with the log |  | Jordan Scott 17 / 22.57 / 17.53; Ethan Taylor 9 / 5.82 / 8.4 |
| 53 | 401925755 | 2026-11-13 | UNI at MSU | MSU | 2nd 9:47 | Jordan Scott | Ethan Taylor | 0 |  | no game time |  | Jordan Scott 17 / 22.57 / 17.53; Ethan Taylor 9 / 5.82 / 8.4 |
| 54 | 401925755 | 2026-11-13 | UNI at MSU | MSU | 2nd 9:47 | Ethan Taylor | Jordan Scott | 67 |  | with the log |  | Jordan Scott 17 / 22.57 / 17.53; Ethan Taylor 9 / 5.82 / 8.4 |
| 55 | 401925755 | 2026-11-13 | UNI at MSU | MSU | 2nd 8:40 | Jordan Scott | Jasiah Jervis | 0 |  | no game time |  | Jordan Scott 17 / 22.57 / 17.53; Jasiah Jervis 23 / 20.8 / 23.25 |
| 56 | 401925755 | 2026-11-13 | UNI at MSU | MSU | 2nd 8:33 | Jasiah Jervis | Jordan Scott | 57 | from 6:30 | with the log |  | Jordan Scott 17 / 22.57 / 17.53; Jasiah Jervis 23 / 20.8 / 23.25 |
| 57 | 401917525 | 2026-11-13 | UIC at SMC | SMC | 2nd 7:45 | Darius Bivins | Vangelis Zougris | 33 |  | with the log |  | Darius Bivins 27 / 25.47 / 26.02; Vangelis Zougris 26 / 26.78 / 26.23 |
| 58 | 401917525 | 2026-11-13 | UIC at SMC | SMC | 2nd 7:12 | Vangelis Zougris | Darius Bivins | 0 |  | no game time |  | Darius Bivins 27 / 25.47 / 26.02; Vangelis Zougris 26 / 26.78 / 26.23 |
| 59 | 401922220 | 2026-11-14 | CIT at UNF | UNF | 2nd 4:06 | JR Bartelus | Ethan Bergantino | 50 | from 3:02 | with the log | supported | Ethan Bergantino 0 / 1.07 / 0; JR Bartelus 29 / 28.02 / 29.08 |
| 60 | 401909525 | 2026-11-15 | MARQ at MIZ | MARQ | 1st 3:48 | Alex Egbuonu | Nigel James Jr. | 36 |  | against the log | contradicted | Nigel James Jr. 36 / 37 / 36.4; Alex Egbuonu 11 / 11.83 / 11.83 |
| 61 | 401909525 | 2026-11-15 | MARQ at MIZ | MARQ | 1st 3:12 | Nigel James Jr. | Royce Parham | 106 |  | against the log |  | Royce Parham 36 / 37.67 / 35.9; Nigel James Jr. 36 / 37 / 36.4 |
| 62 | 401909525 | 2026-11-15 | MARQ at MIZ | MARQ | 1st 1:26 | Royce Parham | Damarius Owens | 76 |  | against the log |  | Damarius Owens 13 / 14.07 / 12.8; Royce Parham 36 / 37.67 / 35.9 |
| 63 | 401909525 | 2026-11-15 | MARQ at MIZ | MARQ | 1st 0:10 | Damarius Owens | Joshua Clark | 10 |  | against the log |  | Damarius Owens 13 / 14.07 / 12.8; Joshua Clark 17 / 9.22 / 12.85 |
| 64 | 401925841 | 2026-11-20 | BFC at UMES | UMES | 1st 7:18 | Ebenezer Ogoh | Alvin Cole | 21 |  | with the log |  | Ebenezer Ogoh 25 / 23.93 / 24.28; Alvin Cole 29 / 29.35 / 29 |
| 65 | 401925841 | 2026-11-20 | BFC at UMES | UMES | 1st 6:57 | Alvin Cole | Ebenezer Ogoh | 6 |  | against the log |  | Ebenezer Ogoh 25 / 23.93 / 24.28; Alvin Cole 29 / 29.35 / 29 |
| 66 | 401921418 | 2026-11-20 | OKST at MINN | OKST | 2nd 6:17 | Latrell Allmond | Jacob Walker | 0 |  | no game time |  | Jacob Walker 22 / 22.62 / 22.62; Latrell Allmond 11 / 10.02 / 10.45 |
| 67 | 401921418 | 2026-11-20 | OKST at MINN | OKST | 2nd 5:51 | Benjamin Ahmed | Latrell Allmond | 0 |  | no game time |  | Benjamin Ahmed 13 / 14.12 / 13.68; Latrell Allmond 11 / 10.02 / 10.45 |
| 68 | 401923402 | 2026-11-21 | COLU at BU | COLU | 1st 13:48 | Hampton Sanders | Josiah Cunningham | 39 |  | with the log |  | Josiah Cunningham 30 / 31.48 / 30.42; Hampton Sanders 18 / 16.95 / 17.37 |
| 69 | 401923402 | 2026-11-21 | COLU at BU | COLU | 1st 13:09 | Josiah Cunningham | Douglas Langford | 17 |  | against the log |  | Josiah Cunningham 30 / 31.48 / 30.42; Douglas Langford 23 / 22.05 / 22.7 |
| 70 | 401923402 | 2026-11-21 | COLU at BU | COLU | 1st 12:52 | Douglas Langford | Josiah Cunningham | 25 |  | with the log |  | Josiah Cunningham 30 / 31.48 / 30.42; Douglas Langford 23 / 22.05 / 22.7 |
| 71 | 401923402 | 2026-11-21 | COLU at BU | COLU | 1st 12:27 | Josiah Cunningham | Hampton Sanders | 2 |  | against the log |  | Josiah Cunningham 30 / 31.48 / 30.42; Hampton Sanders 18 / 16.95 / 17.37 |
| 72 | 401920905 | 2026-11-22 | DEL at UCLA | UCLA | 2nd 10:00 | Joe Philon III | Brandon Williams | 87 |  | with the log |  | Joe Philon III 30 / 27.25 / 29.38; Brandon Williams 19 / 20.95 / 18.82 |
| 73 | 401920905 | 2026-11-22 | DEL at UCLA | UCLA | 2nd 7:52 | Brandon Williams | Joe Philon III | 4 |  | against the log | contradicted | Joe Philon III 30 / 27.25 / 29.38; Brandon Williams 19 / 20.95 / 18.82 |
| 74 | 401921207 | 2026-11-23 | MTSU at SIU | MTSU | 1st 8:15 | Quintero Barnett | Jahvin Carter | 31 |  | with the log |  | Jahvin Carter 0 / 6.88 / 0.9; Quintero Barnett 35 / 31.88 / 34.83 |
| 75 | 401921207 | 2026-11-23 | MTSU at SIU | MTSU | 1st 7:13 | Jahvin Carter | Jax Howard | 4 |  | against the log |  | Jahvin Carter 0 / 6.88 / 0.9; Jax Howard 13 / 12.87 / 12.87 |
| 76 | 401921207 | 2026-11-23 | MTSU at SIU | MTSU | 1st 7:09 | Jax Howard | Jahvin Carter | 45 |  | with the log |  | Jahvin Carter 0 / 6.88 / 0.9; Jax Howard 13 / 12.87 / 12.87 |
| 77 | 401921207 | 2026-11-23 | MTSU at SIU | MTSU | 1st 5:51 | Jahvin Carter | Jax Howard | 8 |  | against the log |  | Jahvin Carter 0 / 6.88 / 0.9; Jax Howard 13 / 12.87 / 12.87 |
| 78 | 401921207 | 2026-11-23 | MTSU at SIU | MTSU | 1st 5:43 | Jax Howard | Jahvin Carter | 0 |  | no game time |  | Jahvin Carter 0 / 6.88 / 0.9; Jax Howard 13 / 12.87 / 12.87 |
| 79 | 401921207 | 2026-11-23 | MTSU at SIU | MTSU | 1st 5:01 | Jahvin Carter | Luka Jovanovic | 19 |  | against the log |  | Jahvin Carter 0 / 6.88 / 0.9; Luka Jovanovic 16 / 15.43 / 16.13 |
| 80 | 401921207 | 2026-11-23 | MTSU at SIU | MTSU | 1st 4:42 | Luka Jovanovic | Jahvin Carter | 0 |  | no game time |  | Jahvin Carter 0 / 6.88 / 0.9; Luka Jovanovic 16 / 15.43 / 16.13 |
| 81 | 401921207 | 2026-11-23 | MTSU at SIU | MTSU | 1st 1:45 | Jahvin Carter | Quintero Barnett | 0 |  | no game time |  | Jahvin Carter 0 / 6.88 / 0.9; Quintero Barnett 35 / 31.88 / 34.83 |
| 82 | 401924705 | 2026-11-25 | SPU at COLU | COLU | 1st 5:46 | Mason Ritter | Douglas Langford | 81 |  | with the log |  | Mason Ritter 29 / 27.02 / 28.37; Douglas Langford 19 / 20.58 / 19.23 |
| 83 | 401924705 | 2026-11-25 | SPU at COLU | COLU | 1st 4:25 | Douglas Langford | Hampton Sanders | 8 |  | against the log |  | Douglas Langford 19 / 20.58 / 19.23; Hampton Sanders 19 / 19.15 / 19.15 |
| 84 | 401921703 | 2026-11-25 | GAST at FGCU | GAST | 1st 6:18 | Jaden Jackson | AJ Smith | 76 |  | with the log |  | AJ Smith 9 / 15.5 / 9.43; Jaden Jackson 38 / 36 / 37.07 |
| 85 | 401921703 | 2026-11-25 | GAST at FGCU | GAST | 1st 4:49 | AJ Smith | David Thomas | 0 |  | no game time |  | AJ Smith 9 / 15.5 / 9.43; David Thomas 27 / 25 / 27.07 |
| 86 | 401921703 | 2026-11-25 | GAST at FGCU | GAST | 1st 4:35 | Jacob Meyer | AJ Smith | 13 |  | with the log |  | AJ Smith 9 / 15.5 / 9.43; Jacob Meyer 36 / 32.63 / 35.57 |
| 87 | 401921703 | 2026-11-25 | GAST at FGCU | GAST | 1st 0:00 | AJ Smith | Jacob Meyer | 0 |  | no game time |  | AJ Smith 9 / 15.5 / 9.43; Jacob Meyer 36 / 32.63 / 35.57 |
| 88 | 401912711 | 2026-11-27 | WVU at UNC | WVU | 2nd 3:48 | Javan Buchanan | Amadou Seini | 92 | from 0:28 | with the log |  | Javan Buchanan 23 / 19.35 / 22.68; Amadou Seini 12 / 15.7 / 12.37 |
| 89 | 401921192 | 2026-11-29 | IONA at BRY | BRY | 2nd 7:57 | Roi Behar | Eric Chatfield Jr. | 119 |  | with the log |  | Eric Chatfield Jr. 18 / 25.92 / 17.97; Roi Behar 35 / 32.22 / 34.28 |
| 90 | 401921192 | 2026-11-29 | IONA at BRY | BRY | 2nd 2:04 | Eric Chatfield Jr. | Elijah Hayeems | 0 |  | no game time |  | Eric Chatfield Jr. 18 / 25.92 / 17.97; Elijah Hayeems 18 / 12.1 / 17.98 |
| 91 | 401921192 | 2026-11-29 | IONA at BRY | BRY | 2nd 2:04 | Elijah Hayeems | Eric Chatfield Jr. | 80 |  | with the log |  | Eric Chatfield Jr. 18 / 25.92 / 17.97; Elijah Hayeems 18 / 12.1 / 17.98 |
| 92 | 401921192 | 2026-11-29 | IONA at BRY | BRY | 2nd 0:00 | Eric Chatfield Jr. | Roi Behar | 0 |  | no game time |  | Eric Chatfield Jr. 18 / 25.92 / 17.97; Roi Behar 35 / 32.22 / 34.28 |
| 93 | 401922242 | 2026-12-02 | TCJ at STET | STET | 1st 1:19 | Bankston Pourchier | Daniel Macgregor | 79 |  | with the log |  | Daniel Macgregor 13 / 14.68 / 13.37; Bankston Pourchier 11 / 9.52 / 10.83 |
| 94 | 401922242 | 2026-12-02 | TCJ at STET | STET | 1st 0:00 | Daniel Macgregor | Bankston Pourchier | 0 |  | no game time |  | Daniel Macgregor 13 / 14.68 / 13.37; Bankston Pourchier 11 / 9.52 / 10.83 |
