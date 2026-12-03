"use strict";

window.TransitCharts = (() => {
  const ink = "#a3a8bc";
  const violet = "#b6a7ff";
  const cyan = "#72dbc9";
  const amber = "#f8bb82";

  function surface(canvas) {
    const {width, height} = canvas.getBoundingClientRect();
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    const pixelWidth = Math.max(1, Math.round(width * ratio));
    const pixelHeight = Math.max(1, Math.round(height * ratio));
    if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
      canvas.width = pixelWidth;
      canvas.height = pixelHeight;
    }
    const context = canvas.getContext("2d");
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.clearRect(0, 0, width, height);
    return {c: context, w: width, h: height};
  }

  function disk(c, x, y, r, fill) {
    c.beginPath();
    c.arc(x, y, r, 0, 2 * Math.PI);
    c.fillStyle = fill;
    c.fill();
  }

  function sky(canvas) {
    const {c, w, h} = surface(canvas);
    if (w < 2 || h < 2) return;
    let seed = 709;
    function random() {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      return seed / 4294967296;
    }
    const x = w * .58, y = h * .48, r = Math.min(h * .267, w * .135);
    const halo = c.createRadialGradient(x, y, r * .25, x, y, r * 2.28);
    halo.addColorStop(0, "#ffbd825a");
    halo.addColorStop(.44, "#fda9683b");
    halo.addColorStop(.55, "#e68a6520");
    halo.addColorStop(1, "#d37b4000");
    c.fillStyle = halo;
    c.fillRect(0, 0, w, h);
    for (let i = 0; i < 82; i++) {
      const sx = random() * w, sy = random() * h * .9;
      disk(c, sx, sy, .2 + random() * .8, "rgba(201,211,253," + (.18 + random() * .5) + ")");
    }
    function orbit(start, end, dashed) {
      c.save();
      c.translate(x, y);
      c.rotate(-.19);
      c.beginPath();
      c.setLineDash(dashed ? [2, 5] : []);
      c.ellipse(0, 0, Math.min(w * .38, r * 3.55), r * .62, 0, start, end);
      c.strokeStyle = dashed ? "#8d8da77a" : "#cac6d588";
      c.lineWidth = .9;
      c.stroke();
      c.restore();
    }
    orbit(Math.PI, 2 * Math.PI, true);
    const star = c.createRadialGradient(x - .21*r, y - .18*r, .06*r, x, y, r);
    star.addColorStop(0, "#ffe8ae");
    star.addColorStop(.55, "#ffd092");
    star.addColorStop(.82, "#f7a66d");
    star.addColorStop(1, "#d7804e");
    disk(c, x, y, r, star);
    c.save();
    c.beginPath();
    c.arc(x, y, r, 0, 2*Math.PI);
    c.clip();
    for (let i = 0; i < 3700; i++) {
      const sx = x + (random()*2-1)*r, sy = y + (random()*2-1)*r;
      const band = Math.sin(sy*.16 + Math.sin(sx*.08)*1.4);
      c.fillStyle = band + random() > .48 ? "#fff4c82c" : "#96472528";
      c.fillRect(sx, sy, .55+random()*1.8, .5+random());
    }
    c.restore();
    orbit(0, Math.PI, false);
    const px=x+r*.61, py=y+r*.49, pr=r*.235;
    const planet = c.createRadialGradient(px-pr*.4, py-pr*.65, 0, px, py, pr);
    planet.addColorStop(0, "#3f3841");
    planet.addColorStop(.5, "#27232d");
    planet.addColorStop(.95, "#16151f");
    planet.addColorStop(1, "#ad8770");
    disk(c, px, py, pr, planet);
  }

  function spark(canvas, points) {
    const {c,w,h} = surface(canvas);
    if (points.length < 2 || w < 2) return;
    const bins = Math.max(8, Math.round(w/2));
    const values = Array.from({length: bins}, (_,index) => {
      const a = Math.floor(index * points.length / bins);
      const b = Math.max(a + 1, Math.floor((index + 1) * points.length / bins));
      return Math.min(...points.slice(a,b).map(point => point[1]));
    });
    const lo = Math.min(...values), range = Math.max(...values) - lo || 1;
    c.strokeStyle = "#a59bd2";
    c.lineWidth = 1;
    c.beginPath();
    values.forEach((v,i) => {
      const x = 1 + (w-2) * i/(bins-1), y = h-3 - (h-6)*(v-lo)/range;
      if (i === 0) c.moveTo(x,y);
      else c.lineTo(x,y);
    });
    c.stroke();
  }

  function series(star, result, mode) {
    if (mode === "spectrum") return result.spectrum.slice().sort((a,b) => a[0]-b[0]);
    if (mode === "time") return star.points;
    return star.points.map(([time, flux]) => {
      const cycles = (time - result.epoch_days)/result.period_days;
      return [cycles - Math.floor(cycles+.5), flux];
    }).sort((a,b) => a[0]-b[0]);
  }

  function plot(canvas, points, mode, result, selected) {
    const {c,w,h} = surface(canvas);
    if (!points.length || w < 80 || h < 60) return;
    const l = w < 400 ? 44 : 54, r = w-14, top = 16, bottom = h-28;
    const first = mode === "phase" ? -.5 : points[0][0];
    const last = mode === "phase" ? .5 : points[points.length-1][0];
    let low = Infinity, high = -Infinity;
    for (const [,y] of points) { low = Math.min(low,y); high = Math.max(high,y); }
    const spread = (high-low) || Math.max(.001, Math.abs(high)*.01);
    low -= spread*.09; high += spread*.09;
    const X = v => l + (r-l)*(v-first)/(last-first || 1);
    const Y = v => bottom - (bottom-top)*(v-low)/(high-low);
    c.font = "10px Consolas, monospace";
    c.fillStyle = ink;
    c.textAlign = "right";
    for (let i=0;i<=4;i++) {
      const value = low + (high-low)*i/4, y = Y(value);
      c.strokeStyle = "#303547";
      c.beginPath(); c.moveTo(l,y); c.lineTo(r,y); c.stroke();
      c.fillText(value.toFixed(mode === "spectrum" ? 1 : spread < .01 ? 4 : 3), l-6,y+3);
    }
    const ticks = w < 450 ? 4 : 6;
    for (let i=0;i<=ticks;i++) {
      const value = first+(last-first)*i/ticks, x = X(value);
      c.strokeStyle = "#252938";
      c.beginPath(); c.moveTo(x,top); c.lineTo(x,bottom); c.stroke();
      c.textAlign = i === 0 ? "left" : i === ticks ? "right" : "center";
      c.fillText(value.toFixed(mode === "phase" ? 2 : last-first<10 ? 1 : 0),x,bottom+16);
    }
    c.save();
    c.beginPath(); c.rect(l,top,r-l,bottom-top); c.clip();
    if (mode === "phase") {
      const half = Math.min(.5, result.duration_days / (2*result.period_days));
      c.fillStyle = "#9a82ed1a"; c.fillRect(X(-half),top,X(half)-X(-half),bottom-top);
    }
    if (mode === "spectrum") {
      c.beginPath();
      points.forEach(([v,s],i) => i ? c.lineTo(X(v),Y(s)) : c.moveTo(X(v),Y(s)));
      c.strokeStyle = amber; c.lineWidth = 1.6; c.stroke();
      c.lineTo(X(points[points.length-1][0]),bottom); c.lineTo(X(points[0][0]),bottom); c.closePath();
      const fill = c.createLinearGradient(0,top,0,bottom);
      fill.addColorStop(0,"#df9e5c42"); fill.addColorStop(1,"#df9e5c06");
      c.fillStyle = fill; c.fill();
      c.strokeStyle = "#f6c99c"; c.setLineDash([3,4]);
      c.beginPath(); c.moveTo(X(result.period_days),top); c.lineTo(X(result.period_days),bottom); c.stroke();
      c.setLineDash([]);
    } else {
      if (mode === "time") {
        const gaps = points.slice(1).map((p,i) => p[0]-points[i][0]).sort((a,b) => a-b);
        const maxGap = 3*gaps[Math.floor(gaps.length/2)];
        c.beginPath(); c.strokeStyle = "#a494eb55"; c.lineWidth = .85;
        points.forEach(([px,py],i) => {
          if (!i || px-points[i-1][0] > maxGap) c.moveTo(X(px),Y(py));
          else c.lineTo(X(px),Y(py));
        });
        c.stroke();
      }
      c.fillStyle = mode === "phase" ? "#b5a2f18c" : "#bdadf6cf";
      c.beginPath();
      const radius = points.length > 850 ? 1.05 : 1.4;
      for (const [px,py] of points) {
        const x = X(px), y = Y(py);
        c.moveTo(x+radius,y); c.arc(x,y,radius,0,2*Math.PI);
      }
      c.fill();
      if (mode === "phase") {
        const bins = Array.from({length: 36}, () => [0,0]);
        for (const [phase,flux] of points) {
          const b = bins[Math.min(bins.length-1, Math.floor((phase+.5)*bins.length))];
          b[0] += flux; b[1]++;
        }
        c.beginPath(); c.strokeStyle = cyan; c.lineWidth=2;
        let started=false;
        bins.forEach(([sum,count],i) => {
          if (!count) { started=false; return; }
          const x=X((i+.5)/bins.length-.5), y=Y(sum/count);
          if (started) c.lineTo(x,y); else c.moveTo(x,y);
          started=true;
        });
        c.stroke();
      }
    }
    if (selected >= 0 && selected < points.length) {
      const [px, py] = points[selected], x = X(px), y = Y(py);
      c.setLineDash([3,4]); c.strokeStyle="#c5c7d594";
      c.beginPath(); c.moveTo(x,top); c.lineTo(x,bottom); c.stroke(); c.setLineDash([]);
      disk(c,x,y,3.3,mode === "spectrum" ? amber : violet);
    }
    c.restore();
    return {first,last,l,r};
  }
  return { sky, spark, plot, series };
})();
