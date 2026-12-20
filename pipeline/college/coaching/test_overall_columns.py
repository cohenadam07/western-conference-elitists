"""B201: a table that heads its record columns by group (Conference, then Overall) reads the Overall ones.

Oklahoma's season list gives each season "Conference: Finish, Win(s), Loss(es)" and then "Overall: Win(s), Loss(es)".
The reader kept only the lower header labels, so the first Win(s) and Loss(es), the conference's, stood for the
season: Billy Tubbs's 1987-88 read 12-2, the Big Eight record, for 35-4. Mississippi State's coach list heads
"First Year, Last Year" before "Overall Games: Games, Won, Loss", and "Last Year" was read as his losses (Ben Howland
134-2022). The rows below are the real ones, with the reference cells cut."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

OU = """{| class="wikitable sortable sticky-header-multi" style="font-size: 95%; width:101%; text-align:center;"
!rowspan="3" |Season
!rowspan="3" |Head coach
!colspan="5" |Season results
!rowspan="3" |Postseason results
!colspan="2" |Final ranking
!rowspan="3" |{{abbr|Refs.|References}}
|-
! colspan="3" |Conference
! colspan="2" |Overall
!rowspan="2" |[[AP Poll|AP]]
!rowspan="2" |[[Coaches Poll|Coaches']]
|-
!Finish
!Win(s)
!Loss(es)
!Win(s)
!Loss(es)
|-
! [[1909–10 Oklahoma Sooners men's basketball team|1909–10]]
| [[Bennie Owen]]
| bgcolor="#cccccc"|
| bgcolor="#cccccc"|
| bgcolor="#cccccc"|
| 8
| 0
| bgcolor="#cccccc"|
| bgcolor="#cccccc"|
| bgcolor="#cccccc"|
|
|-
| bgcolor="ddffdd" | '''[[1983–84 Oklahoma Sooners men's basketball team|1983–84]]''' *
| [[Billy Tubbs]]
| bgcolor="ddffdd" | '''1st'''
| 13
| 1
| 29
| 5
| style="background:#ffe6bd;" | [[1984 NCAA Division I men's basketball tournament|NCAA Division I second round]]
| 7
| 8
|
|}"""

MSU = """{| class="wikitable" style="text-align:center"
|-
! rowspan=2 style="background:#660000; color:white;" | Coach
! rowspan=2 style="background:#660000; color:white;" | Alma mater
! rowspan=2 style="background:#660000; color:white;" | First Year
! rowspan=2 style="background:#660000; color:white;" | Last Year
! rowspan=2 style="background:#660000; color:white;" | Years
! colspan=4 style="background:#660000; color:white;" | Overall Games
! colspan=4 style="background:#660000; color:white;" | SEC Games
|-
! style="background:#660000; color:white" | Games
! style="background:#660000; color:white" | Won
! style="background:#660000; color:white" | Loss
! style="background:#660000; color:white" | Pct.
! style="background:#660000; color:white" | Games
! style="background:#660000; color:white" | Won
! style="background:#660000; color:white" | Loss
! style="background:#660000; color:white" | Pct.
|-
| [[Ben Howland]]
| [[Weber State College|Weber State]]
| 2015
| 2022
|7
| 232
| 134
| 98
| .578
| 126
| 59
| 67
|.468
|}"""


class OverallColumns(unittest.TestCase):
    def setUp(self):
        import wiki
        self.W = wiki

    def test_a_season_reads_its_overall_record(self):
        rows = self.W.parse_tables(OU, "u")[0]
        self.assertEqual([(r["season"], r["coach"], r["w"], r["l"]) for r in rows],
                         [("1909-10", "Bennie Owen", 8, 0), ("1983-84", "Billy Tubbs", 29, 5)])

    def test_the_groups_over_each_column(self):
        header = self.W.wikitables(OU)[0][0]
        self.assertEqual(header.groups[3:7], ["season results conference"] * 2 + ["season results overall"] * 2)
        self.assertEqual(self.W.overall_cols(header, None, 3, 4), (None, 5, 6))

    def test_a_coach_list_reads_its_overall_losses(self):
        rows = self.W.parse_tables(MSU, "u")[1]
        self.assertEqual([(r["coach"], r["frm"], r["to"], r["w"], r["l"], r["seasons"]) for r in rows],
                         [("Ben Howland", 2015, 2022, 134, 98, 7)])

    def test_a_table_with_no_groups_is_as_it_was(self):
        # a made-up table with one Overall column and no groups over it
        wt = "{| class=\"wikitable\"\n! Season !! Coach !! Overall\n|-\n| 2001–02 || [[Some Coach]] || 20–10\n|}"
        header = self.W.wikitables(wt)[0][0]
        self.assertEqual(self.W.overall_cols(header, 2, None, None), (2, None, None))
        self.assertEqual([(r["season"], r["w"], r["l"]) for r in self.W.parse_tables(wt, "u")[0]], [("2001-02", 20, 10)])


if __name__ == "__main__":
    unittest.main()
