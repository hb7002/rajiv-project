(() => {
  const canvas = document.querySelector(".seeds canvas");
  const button = document.querySelector("#motion");
  const ctx = canvas?.getContext("2d");
  if (!button) return;
  const t = window.AgriI18n.t;
  const media = matchMedia("(prefers-reduced-motion: reduce)");
  const field = document.querySelector(".orchard");
  for (let n=0;n<26;n++) {
    const seed = document.createElement("i");
    seed.style.cssText = "left:"+((n*37)%103)+"%;top:"+((n*63)%101)+"%;--size:"+(7+n%6*6)+"px;animation-delay:-"+n*3+"s;animation-duration:"+(13+n%7*2)+"s";
    field.append(seed);
  }
  const {width:w,height:h}=canvas || {};
  const colors = ["#e7ffef","#9dffd8","#73fbc4","#5ddfe2","#ffdd89","#abed9c"];
  const pointer = {x:-500,y:0};
  let particles=[], frame, last=0, visible=true, paused=media.matches;
  try { paused ||= localStorage.getItem("agri-pause")==="yes"; } catch {}
  function build() {
    ctx.clearRect(0,0,w,h);
    ctx.font="700 193px Manrope, sans-serif";
    ctx.textBaseline="alphabetic";
    ctx.fillText("AgriRoute",5,163,w-16);
    const data=ctx.getImageData(0,0,w,h).data;
    particles=[];
    for(let y=2;y<h;y+=5) for(let x=2;x<w;x+=5) {
      if(data[4*(y*w+x)+3]<120)continue;
      particles.push({x:x+Math.random()*2,y:y+Math.random()*2,dx:0,dy:0,
        r:1.65+Math.random()*1.35,color:colors[Math.floor(Math.random()*colors.length)],phase:Math.random()*6.28});
    }
    canvas.parentElement.classList.add("ready");
    update();
  }
  function draw(time) {
    ctx.clearRect(0,0,w,h);
    for (const p of particles) {
      const x=p.x-pointer.x, y=p.y-pointer.y;
      const d=Math.sqrt(x*x+y*y)||1;
      const f=Math.max(0,90-d)/d;
      p.dx=paused?0:p.dx*.81+x*f*.18;
      p.dy=paused?0:p.dy*.81+y*f*.18;
      ctx.fillStyle=p.color;
      ctx.beginPath();
      ctx.arc(p.x+p.dx,p.y+p.dy,p.r+(paused?0:.52*Math.sin(time*.003+p.phase)),0,Math.PI*2);
      ctx.fill();
    }
  }
  function tick(time) {
    if(time-last>32){draw(time);last=time;}
    frame=requestAnimationFrame(tick);
  }
  function update(){
    cancelAnimationFrame(frame);
    document.documentElement.classList.toggle("still",paused);
    button.hidden=false;
    button.title=t(paused?"Resume motion":"Pause motion");
    button.setAttribute("aria-label",button.title);
    button.firstElementChild.textContent=paused?"▶":"Ⅱ";
    if(!ctx) return;
    draw(0);
    if(!paused && visible && !document.hidden)frame=requestAnimationFrame(tick);
  }
  canvas?.addEventListener("pointermove",e=>{
    const b=canvas.getBoundingClientRect();
    pointer.x=(e.clientX-b.left)*w/b.width;
    pointer.y=(e.clientY-b.top)*h/b.height;
  });
  canvas?.addEventListener("pointerleave",()=>pointer.x=-500);
  button.onclick=()=>{
    paused=!paused;
    try {localStorage.setItem("agri-pause",paused?"yes":"no");}catch{}
    update();
  };
  function restoreMotion(){
    paused=media.matches;
    try {paused ||= localStorage.getItem("agri-pause")==="yes";} catch {}
    update();
  }
  media.addEventListener("change",restoreMotion);
  window.addEventListener?.("pageshow",event=>{if(event.persisted)restoreMotion();});
  document.addEventListener("visibilitychange",update);
  if(canvas && "IntersectionObserver" in window)new IntersectionObserver(([e])=>{visible=e.isIntersecting;update();}).observe(canvas);
  if(!ctx){update();return;}
  document.fonts.load("700 193px Manrope").then(build,build);
})();

if(document.body?.dataset?.page){
(() => {
  const root = document.documentElement;
  try {
    if (localStorage.getItem("agri-pause")==="yes") root.classList.add("still");
  } catch {}
  const rememberKey = "agriroute.activeView";

  function moveHighlight(){
    let previous;
    const page = document.body.dataset.page;
    try {
      previous = sessionStorage.getItem(rememberKey);
      sessionStorage.setItem(rememberKey,page);
    } catch {}
    if (!previous && document.referrer) {
      try {
        const ref = new URL(document.referrer);
        if (ref.origin === location.origin) {
          previous = ref.searchParams.get("view") || ref.pathname.split("/").pop().split(".")[0];
        }
      } catch {}
    }
    for (const nav of document.querySelectorAll(".bulletin-nav,.bulletin-bottom-nav")) {
      const current = nav.querySelector('a[aria-current="page"]');
      if (!current) continue;
      current.classList.remove("moving-tab");
      if (!previous || previous===page || root.classList.contains("still") || matchMedia("(prefers-reduced-motion: reduce)").matches) continue;
      const before = Array.from(nav.querySelectorAll("a")).find(a=>a.getAttribute("href")===previous+".html");
      if (!before || !current.offsetWidth || !before.offsetWidth) continue;
      const start = before.getBoundingClientRect(), end = current.getBoundingClientRect();
      current.style.setProperty("--nav-offset", (start.left-end.left)+"px");
      current.style.setProperty("--nav-scale",String(start.width/end.width));
      current.classList.add("moving-tab");
    }
  }
  if (document.readyState==="loading") document.addEventListener("DOMContentLoaded",moveHighlight,{once:true});
  else moveHighlight();
  window.addEventListener("pageshow",event=>{if(event.persisted) moveHighlight();});
})();
}
