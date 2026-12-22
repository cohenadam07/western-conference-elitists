// B409: a stand-in id ("e4000", a man the coaching build has no NBA id for) went into nba.player_game_onoff as NaN.
//   node --test tools/dataroom/onoff_ids.mjs
import test from 'node:test'
import assert from 'node:assert/strict'
import { nbaId } from '../../pipeline/dataroom/analysis_tables.mjs'
import { inferKinds, readManifest } from '../../pipeline/dataroom/parquet.mjs'
import { EXTRA } from '../../pipeline/dataroom/parquet_sources.mjs'

test('a stand-in id is an empty player_id, never NaN; an NBA id is itself', () => {
  assert.equal(nbaId('e4000'), null)
  assert.equal(nbaId(201951), 201951)
  assert.equal(nbaId('201951'), 201951)
})

test('player_id keeps its published type when the schema is read from the rows again', () => {
  // every id whole: the rows alone would now say BIGINT, and the widen guard would stop the table's next new column
  assert.equal(inferKinds(['player_id'], [[201951], [null]]).player_id, 'BIGINT')
  const [, published] = readManifest().tables['nba.player_game_onoff'].columns.find(([c]) => c === 'player_id')
  assert.equal(published, 'DOUBLE')
  assert.equal(EXTRA['nba.player_game_onoff'].types?.player_id, published)
})
