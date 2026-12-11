import { games } from "./catalog.mjs";
import { criteria, genres, rankGames } from "./topsis.mjs";

const $ = id => document.getElementById(id);
const form = $("preferences");
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const presets = {
  balanced: Object.fromEntries(criteria.map(c => [c.key, c.weight])),
  budget: {price:5,disk:3,ram:3,reviews:2,genres:0,coop:0,russian:1,hours:0},
  reviews: {price:1,disk:0,ram:0,reviews:5,genres:0,coop:1,russian:1,hours:0}
};
const inputs = new Map();
const rows = new Map();
const points = new Map();
const rowAnimations = new Map();
const fmt = (n, d = 3) => Number(n).toLocaleString("ru-RU", {minimumFractionDigits:d, maximumFractionDigits:d});
const dollars = new Intl.NumberFormat("en-US", {style:"currency",currency:"USD"});
let frame = 0;
let animateNext = false;
let previousWinner = null;
let winnerAnimation;
let firstRender = true;
let lastCount = "";
let lastPlotScale = 0.1;

for (const name of genres) {
  const label = document.createElement("label");
  const input = document.createElement("input");
  input.type = "checkbox"; input.name = "genre"; input.value = name;
  label.append(input, document.createTextNode(name));
  $("genres").append(label);
}

const labels = {
  price:"Низкая цена", disk:"Экономия места", ram:"Меньше ОЗУ",
  reviews:"Положительные отзывы", genres:"Любимые жанры",
  coop:"Кооператив", russian:"Русский интерфейс", hours:"Близкая длительность"
};

for (const c of criteria) {
  const label = document.createElement("label");
  label.className = "weight";
  const name = document.createElement("span");
  name.textContent = labels[c.key];
  const output = document.createElement("output");
  const input = document.createElement("input");
  input.type = "range"; input.min = "0"; input.max = "5"; input.step = "1";
  input.name = c.key + "-weight"; input.id = input.name; input.defaultValue = String(c.weight);
  output.htmlFor = input.id;
  label.append(name, output, input);
  $("weights").append(label);
  inputs.set(c.key, {input, output, label, name});
}

function syncControls() {
  const preferred = form.querySelector('input[name="genre"]:checked');
  const duration = form.elements.hours;
  for (const [key, {input, output, label, name}] of inputs) {
    const unavailable = key === "genres" ? !preferred : key === "hours" ? duration.value === "" || !duration.validity.valid : false;
    input.disabled = unavailable;
    label.classList.toggle("is-unavailable", unavailable);
    label.title = unavailable ? (key === "genres" ? "Сначала выберите жанры" : "Сначала укажите длительность") : "";
    name.textContent = labels[key] + (unavailable ? (key === "genres" ? " · выберите жанры" : " · укажите часы") : "");
    input.setAttribute("aria-label", labels[key] + (unavailable ? (key === "genres" ? ": выберите жанры" : ": укажите длительность") : ""));
    output.value = unavailable ? "0" : input.value;
    input.style.setProperty("--progress", (unavailable ? 0 : Number(input.value) * 20) + "%");
  }
  for (const button of form.querySelectorAll("[data-preset]")) {
    const selected = Object.entries(presets[button.dataset.preset]).every(([key, value]) => Number(inputs.get(key).input.value) === value);
    button.setAttribute("aria-pressed", String(selected));
  }
  const filters = ["budget","ram","disk","hours"].filter(k => form.elements[k].value !== "").length +
    form.querySelectorAll('input[type="checkbox"]:checked').length;
  $("filter-count").textContent = filters ? "(" + filters + ")" : "";
}

function getPrefs() {
  const data = new FormData(form);
  const optional = key => data.get(key) === "" ? null : Number(data.get(key));
  for (const key of ["budget","ram","disk","hours"]) {
    if (!form.elements[key].validity.valid) {
      throw new Error("Проверьте поле «" + form.elements[key].labels[0].childNodes[0].textContent + "»: значение от 0 до 1 000 000.");
    }
  }
  return {
    budget:optional("budget"), ram:optional("ram"), disk:optional("disk"), hours:optional("hours"),
    genres:data.getAll("genre"), requireCoop:data.has("requireCoop"), requireRussian:data.has("requireRussian"),
    weights:Object.fromEntries(criteria.map(c => [c.key, Number(data.get(c.key + "-weight"))]))
  };
}

function td(row, value = "") {
  const cell = row.insertCell();
  cell.textContent = value;
  return cell;
}

function buildRow(game) {
  const row = document.createElement("tr");
  const cell = td(row);
  const name = document.createElement("div");
  name.className = "game-name";
  const rank = document.createElement("span");
  rank.className = "rank";
  const info = document.createElement("div");
  const link = document.createElement("a");
  link.href = game.url; link.target = "_blank"; link.rel = "noopener noreferrer";
  link.textContent = game.title;
  const subtitle = document.createElement("small");
  subtitle.textContent = game.genres.join(" · ");
  info.append(link, subtitle); name.append(rank, info); cell.append(name);
  td(row, game.price === 0 ? "Бесплатно" : dollars.format(game.price));
  td(row, game.ram + " ГБ");
  td(row, game.reviews + "%");
  const score = td(row);
  score.className = "score";
  const value = document.createElement("span");
  const track = document.createElement("div");
  track.className = "track"; track.setAttribute("aria-hidden", "true");
  const fill = document.createElement("div");
  fill.className = "fill"; track.append(fill); score.append(value, track);
  return {row, rank, value, fill};
}

function renderRanking(ranking, motion, emptyMessage) {
  const body = $("ranking");
  const oldPositions = new Map();
  const focus = document.activeElement;
  if (motion) for (const [id, entry] of rows) {
    if (entry.row.isConnected) oldPositions.set(id, entry.row.getBoundingClientRect().top);
  }
  for (const animation of rowAnimations.values()) animation.cancel();
  rowAnimations.clear();
  body.querySelectorAll("[data-empty]").forEach(node => node.remove());
  const present = new Set(ranking.map(item => item.game.id));
  for (const [id, entry] of rows) if (!present.has(id)) entry.row.remove();
  for (const [i, item] of ranking.entries()) {
    const id = item.game.id;
    if (!rows.has(id)) rows.set(id, buildRow(item.game));
    const entry = rows.get(id);
    entry.rank.textContent = String(i + 1).padStart(2, "0");
    entry.value.textContent = fmt(item.score, 4);
    entry.fill.style.transform = "scaleX(" + item.score + ")";
    entry.row.classList.toggle("is-leader", i === 0);
    if (body.children[i] !== entry.row) body.insertBefore(entry.row, body.children[i] ?? null);
  }
  if (focus?.isConnected && document.activeElement !== focus && body.contains(focus)) focus.focus({preventScroll:true});
  if (!ranking.length) {
    const row = body.insertRow();
    row.dataset.empty = "true";
    td(row, emptyMessage).colSpan = 5;
  }
  if (motion && typeof Element.prototype.animate === "function") {
    const moves = ranking.map(({game}) => {
      const row = rows.get(game.id).row;
      const previous = oldPositions.get(game.id);
      return {id:game.id,row,delta:previous == null ? 0 : previous - row.getBoundingClientRect().top, fresh:previous == null};
    });
    for (const {id,row,delta,fresh} of moves) {
      if (Math.abs(delta) > 1 || fresh) {
        const a = row.animate(fresh ? [{opacity:0,transform:"translateY(4px)"},{opacity:1,transform:"translateY(0)"}] :
          [{transform:"translateY(" + delta + "px)"},{transform:"translateY(0)"}],
          {duration:220,easing:"cubic-bezier(.23,1,.32,1)"});
        rowAnimations.set(id,a);
      }
    }
  }
}

function svg(tag, attributes = {}, content) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key,value] of Object.entries(attributes)) element.setAttribute(key, value);
  if (content !== undefined) element.textContent = content;
  return element;
}

function renderPlot(ranking, motion) {
  const grid = $("plot-grid");
  const layer = $("plot-points");
  const left = 43, top = 17, right = 337, bottom = 194;
  const max = Math.max(.001, ...ranking.flatMap(x => [x.distanceBest, x.distanceWorst]));
  const magnitude = 10 ** Math.floor(Math.log10(max));
  const scale = Math.ceil(max / magnitude * 2) / 2 * magnitude * 1.02;
  const oldScale = lastPlotScale;
  lastPlotScale = Number.isFinite(scale) && ranking.length ? scale : lastPlotScale;
  motion = motion && oldScale === lastPlotScale;
  const limit = lastPlotScale;
  grid.replaceChildren();
  grid.append(svg("rect",{x:left,y:top,width:(right-left)*.29,height:(bottom-top)*.34,rx:4,class:"plot-zone"}));
  for (let i=0;i<=4;i++) {
    const x = left + (right-left)*i/4;
    const y = bottom - (bottom-top)*i/4;
    grid.append(svg("line",{x1:x,x2:x,y1:top,y2:bottom,class:"plot-grid-line"}));
    grid.append(svg("line",{x1:left,x2:right,y1:y,y2:y,class:"plot-grid-line"}));
    const value = fmt(limit*i/4,limit<.01?3:2);
    grid.append(svg("text",{x:x,y:bottom+15,"text-anchor":"middle",class:"plot-axis"},value));
    grid.append(svg("text",{x:left-7,y:y+3,"text-anchor":"end",class:"plot-axis"},value));
  }
  grid.append(svg("text",{x:left+7,y:top+13,class:"plot-zone-label"},"Предпочтительно"));
  grid.append(svg("text",{x:(left+right)/2,y:230,"text-anchor":"middle",class:"plot-axis"},"До положительного идеала (D⁺)"));
  grid.append(svg("text",{x:12,y:(top+bottom)/2,"text-anchor":"middle",transform:"rotate(-90 12 "+(top+bottom)/2+")",class:"plot-axis"},"До отрицательного идеала (D⁻)"));
  const ids = new Set(ranking.map(item=>item.game.id));
  for (const [id, point] of points) if (!ids.has(id)) point.group.remove();
  for (const [i,item] of ranking.entries()) {
    const id = item.game.id;
    if (!points.has(id)) {
      const group = svg("g",{class:"point"});
      const title = svg("title");
      const circle = svg("circle",{r:4.2});
      const label = svg("text",{y:-10});
      group.append(title,circle,label);
      points.set(id,{group,title,circle,label});
    }
    const p = points.get(id);
    const x = left + (right-left)*item.distanceBest/limit;
    const y = bottom - (bottom-top)*item.distanceWorst/limit;
    const leader = i === 0;
    p.group.style.transitionDuration = motion ? "" : "0ms";
    p.group.style.transform = "translate(" + x + "px," + y + "px)";
    p.group.classList.toggle("is-leader",leader);
    p.circle.setAttribute("r",leader ? 6.5 : 4.2);
    p.title.textContent = item.game.title + ": D⁺ " + fmt(item.distanceBest,4) + ", D⁻ " + fmt(item.distanceWorst,4) + ", C " + fmt(item.score,4);
    p.label.textContent = leader ? "Лидер" : "";
    p.label.setAttribute("x", x > right-48 ? -10 : 10);
    p.label.setAttribute("text-anchor", x > right-48 ? "end" : "start");
    if (!p.group.isConnected) layer.append(p.group);
  }
  if (ranking.length) layer.append(points.get(ranking[0].game.id).group);
  $("plot-desc").textContent = ranking.length ?
    "Диаграмма для " + ranking.length + " игр. По горизонтали расстояние D⁺, по вертикали D⁻. Предпочтительна верхняя левая часть. Лидер: " + ranking[0].game.title + "." :
    "Нет допустимых альтернатив.";
}

function renderWinner(item, motion) {
  const content = $("winner-content");
  const id = item?.game.id ?? null;
  $("mobile-result").hidden = false;
  $("mobile-winner").textContent = item?.game.title ?? "Нет результата";
  $("mobile-score").textContent = item ? fmt(item.score,3) : "—";
  if (item) {
    const game = item.game;
    $("winner").textContent = game.title;
    $("winner-genre").textContent = game.genres.join(" · ");
    $("winner-score").textContent = fmt(item.score,3);
    $("winner-bar").style.transform = "scaleX(" + item.score + ")";
    $("winner-link").hidden = false;
    $("winner-link").href = game.url;
    const values = [["Цена",game.price ? dollars.format(game.price) : "Бесплатно"],["Отзывы",game.reviews+"%"],["ОЗУ",game.ram+" ГБ"]];
    $("winner-facts").replaceChildren(...values.map(([label,value]) => {
      const wrap = document.createElement("div");
      const strong = document.createElement("strong");
      strong.textContent = value;
      wrap.append(strong,document.createTextNode(label));
      return wrap;
    }));
  } else {
    $("winner").textContent = "Нет подходящих игр";
    $("winner-genre").textContent = "Измените параметры выбора";
    $("winner-score").textContent = "—";
    $("winner-bar").style.transform = "scaleX(0)";
    $("winner-facts").replaceChildren();
    $("winner-link").hidden = true;
  }
  if (id !== previousWinner) {
    winnerAnimation?.cancel();
    if (motion && content.animate) winnerAnimation = content.animate(
      [{opacity:.65,transform:"translateY(4px)"},{opacity:1,transform:"translateY(0)"}],
      {duration:180,easing:"cubic-bezier(.23,1,.32,1)"});
    previousWinner = id;
  }
}

function renderDetails(ranking,columns) {
  for (const id of ["matrix","distance-head","distances"]) $(id).replaceChildren();
  for (const c of columns) {
    const row = $("matrix").insertRow();
    for (const value of [c.label,fmt(c.weight),fmt(c.norm),fmt(c.best,4),fmt(c.worst,4)]) td(row,value);
  }
  const head = $("distance-head").insertRow();
  for (const label of ["Игра","D⁺","D⁻","C",...columns.map(c=>c.label)]) {
    const th = document.createElement("th");
    th.scope = "col"; th.textContent = label; head.append(th);
  }
  for (const item of ranking) {
    const row = $("distances").insertRow();
    for (const value of [item.game.title,fmt(item.distanceBest,4),fmt(item.distanceWorst,4),fmt(item.score,4),...columns.map(c=>fmt(item.values[c.key],2))]) td(row,value);
  }
  if (!ranking.length) {
    td($("matrix").insertRow(),"Нет данных для расчёта.").colSpan = 5;
    td($("distances").insertRow(),"Нет данных для расчёта.").colSpan = head.cells.length;
  }
}

function render(motion = false) {
  syncControls();
  $("error").textContent = "";
  let ranking = [], columns = [], empty = "Нет подходящих игр. Измените ограничения.", count;
  try {
    ({ranking,columns} = rankGames(games,getPrefs()));
    count = ranking.length + " из " + games.length + " игр";
  } catch (error) {
    count = "Расчёт недоступен";
    empty = "Измените веса или ограничения.";
    $("error").textContent = error.message;
  }
  if (count !== lastCount) {
    $("count").textContent = count;
    lastCount = count;
  }
  const animate = motion && !reduced.matches && !firstRender;
  renderWinner(ranking[0],animate);
  renderPlot(ranking,animate);
  renderRanking(ranking,animate,empty);
  renderDetails(ranking,ranking.length ? columns : []);
  firstRender = false;
}

function schedule(motion = false) {
  animateNext = motion;
  syncControls();
  if (frame) return;
  frame = requestAnimationFrame(() => {
    frame = 0;
    render(animateNext);
  });
}

let pointerAction = false;
form.addEventListener("pointerdown",()=>{pointerAction=true;});
form.addEventListener("keydown",()=>{pointerAction=false;});
form.addEventListener("input",()=>schedule(pointerAction));
form.addEventListener("change",()=>schedule(pointerAction));
form.addEventListener("submit",event=>event.preventDefault());
form.addEventListener("reset",()=>setTimeout(()=>schedule(pointerAction),0));
for (const button of form.querySelectorAll("[data-preset]")) {
  button.addEventListener("click",event=>{
    for (const [key,value] of Object.entries(presets[button.dataset.preset])) inputs.get(key).input.value = String(value);
    schedule(event.detail > 0);
  });
}
render();
