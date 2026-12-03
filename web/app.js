"use strict";

const $ = id => document.getElementById(id);
const charts = window.TransitCharts;
const numberFormat = new Intl.NumberFormat("ru", {maximumFractionDigits:4});
const percentFormat = new Intl.NumberFormat("ru", {style:"percent", maximumFractionDigits:1});
const percent = value => Number.isFinite(value) ? percentFormat.format(value) : "—";
const num = value => Number.isFinite(value) ? numberFormat.format(value) : "—";
const names = {transit:"Транзит", variable:"Переменная звезда", quiet:"Спокойная звезда"};
const state = {stars:[], meta:null, active:null, result:null, mode:"time", filter:"all",
  csv:null, initialRange:null, revealed:false, points:[], cursor:-1, geometry:null, controller:null};

function status(id, message, problem=false) {
  const element=$(id);
  element.textContent=message;
  element.classList.toggle("problem",problem);
}
function errorBox(id, message) {
  const element=$(id);
  element.textContent=message;
  element.hidden=!message;
}
function defaults() {
  return [state.meta?.min_period_days ?? .7,state.meta?.max_period_days ?? 5.5];
}
function resetInputs() {
  const [lo,hi]=state.initialRange || defaults();
  $("min-period").value=lo;
  $("max-period").value=hi;
}
function controls() {
  const busy=Boolean(state.controller);
  $("run").disabled=!state.active || busy;
  $("restore").disabled=!state.active || busy;
  $("open-kepler").disabled=busy || !state.meta;
  $("import-open").disabled=busy || !state.meta;
  $("import-submit").disabled=busy;
  $("search").disabled=!state.meta;
}
function begin() {
  state.controller?.abort();
  state.controller=new AbortController();
  controls();
  return state.controller;
}
function finish(task) {
  if (state.controller !== task) return;
  state.controller=null;
  controls();
}
async function send(path, payload, signal) {
  const response = await fetch(path, payload ? {
    method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload),signal
  } : {signal});
  if (!response.ok) {
    let reason = "Ошибка HTTP " + response.status;
    try { reason = (await response.json()).error || reason; } catch {}
    throw new Error(reason);
  }
  return response.json();
}

function list() {
  const query=$("search").value.trim().toLowerCase();
  const filtered=state.stars.filter(star => star.id.toLowerCase().includes(query) &&
    (state.filter==="all" || star.probability >= state.meta.threshold));
  $("star-list").replaceChildren();
  const sparks=[];
  for (const star of filtered) {
    const li=document.createElement("li"), row=document.createElement("button");
    row.type="button";
    row.className="star-row";
    row.dataset.id=star.id;
    row.setAttribute("aria-pressed",String(state.active?.id===star.id && !state.csv));
    row.setAttribute("aria-label",star.id + ", оценка модели " + percent(star.probability));
    const name=document.createElement("span"), spark=document.createElement("canvas"), probability=document.createElement("span");
    name.className="star-id"; name.textContent=star.id;
    spark.className="spark"; spark.setAttribute("aria-hidden","true");
    probability.className="star-p"; probability.textContent=percent(star.probability);
    row.append(name,spark,probability);
    li.append(row); $("star-list").append(li);
    sparks.push([spark,star.points]);
  }
  for (const [canvas,points] of sparks) charts.spark(canvas,points);
  if (!filtered.length) {
    const item=document.createElement("li");
    item.className="empty"; item.textContent="Подходящих объектов нет.";
    $("star-list").append(item);
  }
  $("catalog-count").textContent=state.stars.length;
  $("catalog-foot").textContent="Показано " + filtered.length + " из " + state.stars.length;
}

function metrics() {
  const meta=state.meta;
  $("split").textContent=meta.train_count + " для обучения · " + meta.validation_count + " для выбора порога · " + meta.test_count + " для оценки";
  $("precision").textContent=percent(meta.precision);
  $("recall").textContent=percent(meta.recall);
  $("f1").textContent=num(Number(meta.f1.toFixed(3)));
  $("recovery").textContent=percent(meta.period_recovery);
  $("recovery").title=meta.period_recovered_count + " из " + meta.test_transits + " транзитов с ошибкой периода до " + percent(meta.period_tolerance);
  for (const key of ["tp","tn","fp","fn"]) $(key).textContent=meta.confusion[key];
}
async function recoveryStudy() {
  try {
    const report=await send("/api/recovery");
    if (!Array.isArray(report.summary) || !report.summary.length) return;
    $("injection-note").textContent="Одинаковые шумовые наблюдения проверяются с разной глубиной сигнала. Допуск периода " +
      percent(report.period_tolerance ?? .05) + ". При нулевой глубине совпадение случайно. Тонкая отметка показывает 95%-й интервал Уилсона.";
    const rows=document.createDocumentFragment();
    for (const group of report.summary) {
      const li=document.createElement("li"), label=document.createElement("span");
      const track=document.createElement("span"), fill=document.createElement("span"), value=document.createElement("span");
      li.className="bar-row"; label.textContent=percent(group.depth); track.className="track";
      track.setAttribute("aria-hidden","true"); fill.className="fill"; fill.style.width=group.fraction*100+"%";
      track.append(fill);
      if (group.wilson95?.length===2) {
        const ci=document.createElement("i");
        ci.className="ci"; ci.style.left=group.wilson95[0]*100+"%";
        ci.style.width=(group.wilson95[1]-group.wilson95[0])*100+"%"; track.append(ci);
        li.title="95%-й интервал " + group.wilson95.map(percent).join(" – ");
      }
      value.className="value"; value.textContent=group.matches + "/" + group.total + " · " + percent(group.fraction);
      li.append(label,track,value); rows.append(li);
    }
    $("recovery-bars").replaceChildren(rows); $("injections").hidden=false;
  } catch { $("injections").hidden=true; }
}
function classifier() {
  const star=state.active;
  const labeled=Number.isFinite(star.probability);
  $("probability").textContent=percent(star.probability);
  $("decision").textContent=labeled ? (star.probability >= state.meta.threshold ? "Кандидат в транзиты" : "Ниже порога") : "";
  $("class-caption").textContent=labeled ? "Оценка от 0 до 1 по исходному поиску." : "Для внешних наблюдений доступны графики и поиск периода. Оценка классификатора вычислена для каталога симуляций.";
  $("meter").hidden=!labeled;
  $("threshold-text").textContent=labeled ? "Порог модели " + percent(state.meta.threshold) : "";
  $("meter-fill").style.width=(100*(star.probability || 0))+"%";
  $("threshold-mark").style.left=100*state.meta.threshold+"%";
  $("reveal").disabled=!star.truth;
  $("reveal").hidden=!star.truth;
  $("reveal").textContent=state.revealed ? "Скрыть разметку" : "Показать разметку";
  $("reveal").setAttribute("aria-expanded",String(state.revealed));
  $("truth").hidden=!state.revealed;
  $("truth").textContent=state.revealed ? (names[star.truth] || star.truth) +
    (Number.isFinite(star.true_period_days) ? " · заданный период " + num(star.true_period_days) + " сут" : "") : "";
}
const modes = {
  time:{heading:"Кривая блеска", axes:"Сутки · относительный блеск", legend:"Наблюдения", color:"#b6a7ff"},
  phase:{heading:"Фазовая кривая", axes:"Фаза · относительный блеск", legend:"Точки · бирюзовая линия — средний блеск по фазе", color:"#75d6c8"},
  spectrum:{heading:"Спектр пробных периодов", axes:"Период, сут · оценка сигнала", legend:"Оценка коробчатого сигнала", color:"#f3b277"}
};
function draw() {
  if (!state.active) return;
  state.geometry=charts.plot($("plot"),state.points,state.mode,state.result,state.cursor);
  const selected=state.points[state.cursor];
  $("plot-readout").textContent=selected ? (state.mode==="phase" ? "Фаза " : state.mode==="time" ? "t " : "P ") +
    num(selected[0]) + (state.mode==="phase" ? "" : " сут") + " · " + num(selected[1]) : modes[state.mode].axes;
}
function renderPlot() {
  const mode=modes[state.mode], result=state.result;
  $("plot-title").textContent=mode.heading;
  $("legend").replaceChildren();
  const swatch=document.createElement("i");
  swatch.style.background=mode.color;
  $("legend").append(swatch,document.createTextNode(mode.legend));
  $("period").textContent=num(result.period_days)+" сут";
  $("depth").textContent=num(result.depth*100)+" %";
  $("duration").textContent=num(result.duration_days*24)+" ч";
  state.points=charts.series(state.active,result,state.mode);
  $("point-count").textContent=state.points.length + (state.mode==="spectrum" ? " пробных периодов" : " наблюдений");
  $("plot").setAttribute("aria-label",mode.heading + ". " + mode.axes + ". Клавиши влево и вправо выбирают точки.");
  for (const button of document.querySelectorAll("[data-view]")) button.setAttribute("aria-pressed",String(button.dataset.view===state.mode));
  draw();
}
function choose(star, label=star.id, csv=null, initialRange=defaults()) {
  state.controller?.abort();
  state.controller=null;
  state.active=star; state.result=star; state.csv=csv; state.initialRange=initialRange;
  state.revealed=false; state.mode="time"; state.cursor=-1;
  $("object-title").textContent=label;
  resetInputs();
  status("run-status","");
  status("kepler-status","");
  for (const row of document.querySelectorAll(".star-row")) row.setAttribute("aria-pressed",String(!csv && row.dataset.id===star.id));
  classifier(); renderPlot(); controls();
}

function range(minId="min-period",maxId="max-period") {
  const lower=$(minId).valueAsNumber, upper=$(maxId).valueAsNumber;
  if (!Number.isFinite(lower) || !Number.isFinite(upper) || lower < .05 || upper > 1000 || lower >= upper) {
    throw new Error("Введите два периода от 0,05 до 1 000 суток. Верхняя граница должна быть больше нижней.");
  }
  return {min_period:lower,max_period:upper};
}
async function recalculate(event) {
  event.preventDefault();
  if (!state.active || state.controller) return;
  let bounds;
  try { bounds=range(); } catch (error) { status("run-status",error.message,true); return; }
  const task=begin();
  status("run-status","Идёт поиск периода…");
  try {
    const result=state.csv ?
      await send("/api/import",{csv:state.csv,...bounds},task.signal) :
      await send("/api/analyze",{star_id:state.active.id,...bounds},task.signal);
    if (state.controller!==task) return;
    state.result=result; state.cursor=-1;
    renderPlot();
    status("run-status","Графики обновлены для " + num(bounds.min_period) + "–" + num(bounds.max_period) + " сут.");
  } catch (error) {
    if (!task.signal.aborted) status("run-status",error.message,true);
  } finally { finish(task); }
}
async function importStar(event, kepler=false) {
  event.preventDefault();
  if (state.controller) return;
  errorBox("import-error","");
  const file=$("csv-file").files[0];
  if (!kepler && (!file || !/\.csv$/i.test(file.name) || !file.size || file.size>1.9*1024*1024)) {
    errorBox("import-error","Выберите непустой файл .csv размером до 1,9 МиБ.");
    return;
  }
  const task=begin();
  if (kepler) status("kepler-status","Читаем наблюдения Kepler…");
  else $("import-submit").textContent="Обработка…";
  try {
    let csv;
    if (kepler) {
      const sample=await fetch("/api/sample.csv",{signal:task.signal});
      if (!sample.ok) throw new Error("Не удалось открыть наблюдения Kepler.");
      csv=await sample.text();
    } else csv=await file.text();
    const [lo,hi]=defaults();
    const bounds=kepler ? {min_period:lo,max_period:hi} : range("import-min","import-max");
    const star=await send("/api/import",{csv,...bounds},task.signal);
    if (state.controller!==task) return;
    finish(task);
    if ($("import-dialog").open) $("import-dialog").close();
    choose(star,kepler ? "HAT-P-7 · Kepler Q1" : file.name,csv,[bounds.min_period,bounds.max_period]);
    $("observations").scrollIntoView({block:"start"});
  } catch (error) {
    if (!task.signal.aborted) {
      if (kepler) status("kepler-status",error.message,true);
      else errorBox("import-error",error.message);
    }
  } finally {
    finish(task);
    $("import-submit").textContent="Открыть наблюдения";
  }
}

function nearest(x) {
  const g=state.geometry, points=state.points;
  const target=g.first+(Math.max(g.l,Math.min(g.r,x))-g.l)/(g.r-g.l)*(g.last-g.first);
  let lo=0, hi=points.length-1;
  while (lo<hi) {
    const middle=(lo+hi)>>1;
    if (points[middle][0]<target) lo=middle+1;
    else hi=middle;
  }
  return lo && Math.abs(target-points[lo-1][0]) < Math.abs(target-points[lo][0]) ? lo-1 : lo;
}
let frame=0;
function scheduleDraw() {
  if (!frame) frame=requestAnimationFrame(() => { frame=0; draw(); });
}
$("plot").addEventListener("pointermove", event => {
  if (!state.geometry || !state.points.length) return;
  if (event.pointerType==="touch" && !event.buttons) return;
  state.cursor=nearest(event.clientX-$("plot").getBoundingClientRect().left);
  scheduleDraw();
});
$("plot").addEventListener("pointerleave", () => { state.cursor=-1; scheduleDraw(); });
$("plot").addEventListener("keydown", event => {
  if (!state.points.length || !["ArrowRight","ArrowLeft","Home","End"].includes(event.key)) return;
  event.preventDefault();
  if (event.key==="Home") state.cursor=0;
  else if (event.key==="End") state.cursor=state.points.length-1;
  else state.cursor=Math.max(0,Math.min(state.points.length-1,state.cursor+(event.key==="ArrowRight"?1:-1)));
  draw();
});
$("star-list").addEventListener("click",event => {
  const row=event.target.closest(".star-row");
  if (row) choose(state.stars.find(star=>star.id===row.dataset.id));
});
$("search").addEventListener("input",list);
for (const button of document.querySelectorAll("[data-filter]")) {
  button.addEventListener("click", () => {
    if (!state.meta) return;
    state.filter=button.dataset.filter;
    for (const item of document.querySelectorAll("[data-filter]")) item.setAttribute("aria-pressed",String(item===button));
    list();
  });
}
for (const button of document.querySelectorAll("[data-view]")) {
  button.addEventListener("click", () => {
    if (!state.active) return;
    state.mode=button.dataset.view; state.cursor=-1; renderPlot();
  });
}
$("reveal").addEventListener("click", () => { state.revealed=!state.revealed; classifier(); });
$("period-form").addEventListener("submit",recalculate);
$("restore").addEventListener("click", () => {
  state.result=state.active; state.cursor=-1; resetInputs(); renderPlot();
  status("run-status","Восстановлен исходный диапазон.");
});
$("open-kepler").addEventListener("click",event => importStar(event,true));
$("import-open").addEventListener("click",() => {
  const [lo,hi]=defaults();
  $("import-min").value=lo; $("import-max").value=hi;
  errorBox("import-error",""); $("csv-file").value=""; $("import-dialog").showModal();
});
$("import-close").addEventListener("click",()=> $("import-dialog").close());
$("import-dialog").addEventListener("close",() => {
  if (state.controller && $("import-submit").textContent==="Обработка…") {
    state.controller.abort(); state.controller=null; controls();
  }
});
$("import-form").addEventListener("submit",event=>importStar(event,false));

const resize=new ResizeObserver(entries => {
  for (const entry of entries) {
    if (entry.target===$("sky")) charts.sky($("sky"));
    else scheduleDraw();
  }
});
resize.observe($("sky"));
resize.observe($("plot"));
async function init() {
  resetInputs();
  try {
    const catalog=await send("/api/catalog");
    if (!catalog.stars?.length || !catalog.meta) throw new Error("Каталог наблюдений пуст.");
    state.meta=catalog.meta;
    state.stars=catalog.stars.slice().sort((a,b)=>b.probability-a.probability || a.id.localeCompare(b.id));
    metrics(); list(); choose(state.stars[0]);
    recoveryStudy();
  } catch (error) {
    errorBox("load-error","Не удалось открыть каталог. " + error.message + " Обновите страницу после запуска сервера.");
    $("object-title").textContent="Каталог недоступен"; $("star-list").replaceChildren(); controls();
  }
}
init();
