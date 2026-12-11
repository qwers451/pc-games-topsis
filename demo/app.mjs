import {games} from "./catalog.mjs";
import {criteria, genres, rankGames} from "./topsis.mjs";

const $ = id => document.getElementById(id);
const form = $("preferences");
for (const name of genres) {
  const label = document.createElement("label");
  const input = document.createElement("input");
  input.type = "checkbox"; input.name = "genre"; input.value = name;
  label.append(input, document.createTextNode(name)); $("genres").append(label);
}
for (const c of criteria) {
  const label = document.createElement("label");
  label.className = "weight";
  const name = document.createElement("span"); name.textContent=c.label;
  const input = document.createElement("input");
  input.type="range";input.min="0";input.max="5";input.step="1";input.name=c.key+"-weight";
  input.defaultValue=String(c.weight);
  const output = document.createElement("output");output.textContent=input.value;
  input.addEventListener("input",()=>output.textContent=input.value);
  label.append(name,input,output);$("weights").append(label);
}
const fmt = (n,d=3) => Number(n).toLocaleString("ru-RU",{maximumFractionDigits:d,minimumFractionDigits:d});
const td = (row, value) => {const cell=row.insertCell();cell.textContent=value;return cell;};
function getPrefs() {
  const data = new FormData(form);
  const optional = key => data.get(key)==="" ? null : Number(data.get(key));
  return {budget:optional("budget"),ram:optional("ram"),disk:optional("disk"),hours:optional("hours"),
    genres:data.getAll("genre"),requireCoop:data.has("requireCoop"),requireRussian:data.has("requireRussian"),
    weights:Object.fromEntries(criteria.map(c=>[c.key,Number(data.get(c.key+"-weight"))]))};
}
function clearResults() {
  for(const id of ["ranking","matrix","distance-head","distances"]) $(id).replaceChildren();
  $("winner").textContent="Нет результата";$("winner-score").textContent="";
}
function render() {
  $("error").textContent="";
  clearResults();
  try {
    const {ranking,columns,excluded} = rankGames(games,getPrefs());
    $("count").textContent=ranking.length+" из "+games.length+" игр подходят; исключено: "+excluded;
    if(ranking.length) {
      $("winner").textContent=ranking[0].game.title;
      $("winner-score").textContent=fmt(ranking[0].score,4);
    } else {
      const row=$("ranking").insertRow();td(row,"Нет подходящих игр. Измените ограничения.").colSpan=5;
    }
    ranking.forEach((item,i)=>{
      const g=item.game,row=$("ranking").insertRow(),cell=row.insertCell();
      const name=document.createElement("div");name.className="game-name";
      const rank=document.createElement("span");rank.className="rank";rank.textContent=String(i+1).padStart(2,"0");
      const info=document.createElement("div"),link=document.createElement("a"),subtitle=document.createElement("small");
      link.href=g.url;link.target="_blank";link.rel="noopener noreferrer";link.textContent=g.title;subtitle.textContent=g.genres.join(" · ");
      info.append(link,subtitle);name.append(rank,info);cell.append(name);
      td(row,g.price===0?"Бесплатно":"$"+g.price.toFixed(2));td(row,g.ram+" ГБ");td(row,g.reviews+"%");
      const score=td(row,fmt(item.score,4));score.className="score";
      const bar=document.createElement("div");bar.className="track";bar.setAttribute("aria-hidden","true");
      const fill=document.createElement("div");fill.className="fill";fill.style.width=(item.score*100)+"%";bar.append(fill);score.append(bar);
    });
    if(!ranking.length)return;
    for(const c of columns){const row=$("matrix").insertRow();td(row,c.label);td(row,fmt(c.weight));td(row,fmt(c.norm));td(row,fmt(c.best,4));td(row,fmt(c.worst,4));}
    const header=$("distance-head").insertRow();
    for(const label of ["Игра","D+","D−","C",...columns.map(c=>c.label)]){const th=document.createElement("th");th.textContent=label;header.append(th);}
    for(const item of ranking){const row=$("distances").insertRow();td(row,item.game.title);td(row,fmt(item.distanceBest,4));td(row,fmt(item.distanceWorst,4));td(row,fmt(item.score,4));for(const c of columns)td(row,fmt(item.values[c.key],2));}
  } catch(error) {
    $("count").textContent="Расчёт не выполнен.";
    $("error").textContent=error.message;
  }
}
form.addEventListener("submit",event=>{event.preventDefault();render();});
form.addEventListener("reset",()=>setTimeout(()=>{for(const output of form.querySelectorAll("output"))output.textContent=output.parentElement.querySelector("input").value;render();},0));
render();
