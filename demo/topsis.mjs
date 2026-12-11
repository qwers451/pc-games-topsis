export const criteria = [
  {key:"price", label:"Низкая цена", max:false, weight:2},
  {key:"disk", label:"Мало места на диске", max:false, weight:1},
  {key:"ram", label:"Мало оперативной памяти", max:false, weight:1},
  {key:"reviews", label:"Положительные отзывы", max:true, weight:3},
  {key:"genres", label:"Любимые жанры", max:true, weight:0},
  {key:"coop", label:"Кооператив", max:true, weight:1},
  {key:"russian", label:"Русский интерфейс", max:true, weight:1},
  {key:"hours", label:"Близкая длительность", max:false, weight:0},
];
export const genres = ["Головоломка","Приключение","Платформер","Ролевая","Симулятор","Стратегия","Шутер","Экшен"];

function decimalParts(value) {
  const [mantissa, exponent = "0"] = String(value).toLowerCase().split("e");
  const [integer, fractional = ""] = mantissa.split(".");
  let places = fractional.length - Number(exponent);
  let digits = BigInt(integer + fractional);
  if (places < 0) { digits *= 10n ** BigInt(-places); places = 0; }
  return [digits, places];
}
function decimalGap(a,b) {
  const [x,p] = decimalParts(a), [y,q] = decimalParts(b);
  const scale = Math.max(p,q);
  const diff = x * 10n ** BigInt(scale-p) - y * 10n ** BigInt(scale-q);
  return Number((diff < 0n ? -diff : diff).toString() + "e-" + scale);
}

export function rankGames(games, prefs) {
  const weights = Object.fromEntries(criteria.map(c => [c.key, prefs.weights[c.key] ?? 0]));
  if (Object.values(weights).some(w => !Number.isInteger(w) || w < 0 || w > 5))
    throw new Error("Вес должен быть целым числом от 0 до 5.");
  const preferred = new Set(prefs.genres ?? []);
  if (!preferred.size) weights.genres = 0;
  if (prefs.hours == null) weights.hours = 0;
  const active = criteria.filter(c => weights[c.key] > 0);
  const total = Object.values(weights).reduce((a,b) => a+b,0);
  if (!total) throw new Error("Укажите положительный вес хотя бы для одного доступного критерия.");
  const candidates = games.filter(g =>
    (prefs.budget == null || g.price <= prefs.budget) &&
    (prefs.ram == null || g.ram <= prefs.ram) &&
    (prefs.disk == null || g.disk <= prefs.disk) &&
    (!prefs.requireCoop || g.coop) && (!prefs.requireRussian || g.russian)
  );
  const values = candidates.map(g => ({
    price:g.price, disk:g.disk, ram:g.ram, reviews:g.reviews,
    genres:preferred.size ? [...preferred].filter(x=>g.genres.includes(x)).length/preferred.size : 0,
    coop:Number(g.coop), russian:Number(g.russian),
    hours:prefs.hours == null ? 0 : decimalGap(g.hours,prefs.hours),
  }));
  const columns = active.map(c => {
    const raw = values.map(v => v[c.key]);
    const norm = Math.hypot(...raw);
    const weight = weights[c.key]/total;
    const weighted = raw.map(x => norm ? x/norm*weight : 0);
    const low = weighted.length ? Math.min(...weighted) : 0;
    const high = weighted.length ? Math.max(...weighted) : 0;
    return {...c,norm,weight,weighted,best:c.max?high:low,worst:c.max?low:high};
  });
  const ranking = candidates.map((game,i) => {
    const row = columns.map(c=>c.weighted[i]);
    const distanceBest = Math.hypot(...columns.map((c,j)=>row[j]-c.best));
    const distanceWorst = Math.hypot(...columns.map((c,j)=>row[j]-c.worst));
    const sum = distanceBest+distanceWorst;
    return {game,values:values[i],row,distanceBest,distanceWorst,
      score:sum ? distanceWorst/sum : candidates.length===1 ? 1 : 0.5};
  });
  ranking.sort((a,b)=>b.score-a.score || (a.game.title.toLowerCase()<b.game.title.toLowerCase()?-1:a.game.title.toLowerCase()>b.game.title.toLowerCase()?1:0) || a.game.id-b.game.id);
  return {ranking,columns,excluded:games.length-candidates.length};
}
