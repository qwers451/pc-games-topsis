import test from "node:test";
import assert from "node:assert/strict";
import {rankGames} from "./topsis.mjs";
import {games} from "./catalog.mjs";

const game = (id,price,reviews,extra={}) => ({id,title:String(id),price,reviews,disk:10,ram:4,genres:[],coop:0,russian:1,hours:10,...extra});
const a=game(1,10,60), b=game(2,20,90);
const rank=(options,weights,prefs={})=>rankGames(options,{weights,...prefs}).ranking;
test("matches the Python reference calculation",()=>{
  const result=rank([a,b],{price:3,reviews:1});
  assert.equal(result[0].game.id,1);
  assert.ok(Math.abs(result[0].score-0.828689)<1e-5);
  assert.equal(rank([a,b],{price:1,reviews:3})[0].game.id,2);
});
test("handles zero columns, a singleton and empty candidates",()=>{
  assert.equal(rank([a],{coop:1})[0].score,1);
  assert.deepEqual(rank([a,b],{coop:1}).map(x=>x.score),[0.5,0.5]);
  assert.equal(rank([a,b],{price:1},{budget:0}).length,0);
});
test("equal decimal gaps share a score",()=>{
  const result=rank([game(1,1,99,{hours:7.15}),game(2,1,99,{hours:32.2})],{hours:1},{hours:19.675});
  assert.deepEqual(result.map(x=>x.values.hours),[12.525,12.525]);
  assert.deepEqual(result.map(x=>x.score),[0.5,0.5]);
});
test("validates weights and unavailable preferences",()=>{
  assert.throws(()=>rank([a],{genres:5}));
  assert.throws(()=>rank([a],{price:6}));
});
test("uses all 16 catalog entries",()=>{
  assert.equal(games.length,16);
  assert.equal(rank(games,{price:1,reviews:3}).length,16);
});
