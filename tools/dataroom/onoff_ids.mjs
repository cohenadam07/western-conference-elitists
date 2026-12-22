// B409: a stand-in id ("e4000", a man the coaching build has no NBA id for) went into nba.player_game_onoff as NaN.
//   node --test tools/dataroom/onoff_ids.mjs
import test from 'node:test'
import assert from 'node:assert/strict'
import { nbaId } from '../../pipeline/dataroom/analysis_tables.mjs'

test('a stand-in id is an empty player_id, never NaN; an NBA id is itself', () => {
  assert.equal(nbaId('e4000'), null)
  assert.equal(nbaId(201951), 201951)
  assert.equal(nbaId('201951'), 201951)
})
