// A tiny landscape drawn locally. All terrain and trees use a fixed seed.
export const landscape = (() => {
  let seed=311, rand=()=>((seed=seed*16807%2147483647)/2147483647), f=x=>+x.toFixed(1);
  let layers='';
  function ridge(pts,color,rough,trees=0,shore='V207Z') {
    let d='', pines='';
    for(let i=1;i<pts.length;i++){
      const [x0,y0]=pts[i-1], [x1,y1]=pts[i];
      for(let x=x0;x<x1;x+=2){
        const y=f(y0+(y1-y0)*(x-x0)/(x1-x0)+rough*(rand()-.5+Math.sin(x/4)*.33+Math.cos(x/8)*.4));
        d+='L'+x+','+y;
        if(trees && rand()>.31){
          const h=f(trees*(.14+rand()*.86)),w=f(h*(.12+rand()*.09));
          pines+='<use href="#pine" x="'+f(x-w)+'" y="'+f(y-h+1)+'" width="'+f(2*w)+'" height="'+h+'"/>';
        }
      }
    }
    layers+='<g fill="'+color+'"><path d="M'+pts[0][0]+',207'+d+shore+'"/>'+pines+'</g>';
  }
  ridge([[0,141],[90,112],[181,122],[254,81],[285,88],[313,76],[337,82],[396,56],[426,68],[453,58],[523,85],[648,42]],'#ccdfce',4);
  ridge([[0,160],[90,121],[182,126],[220,116],[282,91],[335,105],[376,83],[432,100],[478,73],[492,75],[558,46],[576,55],[650,35]],'#abcfc1',4);
  ridge([[0,124],[178,88],[211,95],[286,125],[362,110],[390,114],[446,87],[511,108],[570,100],[651,57]],'#83b8a9',3,4);
  ridge([[0,149],[160,113],[205,127],[294,106],[356,130],[391,126],[456,135],[512,111],[572,88],[651,81]],'#5d9d91',3,8);
  layers+='<path d="M0 133H650V210H0Z" fill="url(#water)"/>';
  for(let i=0;i<85;i++){
    const x=115+rand()*410,y=134+rand()*60;
    layers+='<path d="M'+f(x)+' '+f(y)+'h'+f(3+rand()*40)+'" stroke="'+(i%3?'#fff':'#4c968e')+'" stroke-width="'+f(rand()+.2)+'" opacity=".48"/>';
  }
  layers+='<path d="M646 123 433 138l-62 2 63 3-9 4 63 3 95 13 63-1Z" fill="#4c9385"/>';
  ridge([[420,143],[465,135],[510,115],[538,121],[613,84],[650,79]],'#458b7d',2,13);
  layers+='<path d="M340 145h113l62 7-66 4 29 2 53 10 58 32H295Z" fill="url(#cove)"/>';
  ridge([[0,139],[138,99],[195,119],[240,125],[282,138],[318,142],[350,151]],'#509684',3,11,'L318 154 278 156 250 161 192 170 140 188 0 206Z');
  layers+='<path d="M120 150h234l-42 3-40 3-47 6-70 9-35 11Z" fill="#a7cfc0"/>';
  ridge([[0,176],[90,142],[201,151],[249,178],[308,183],[342,201]],'#287669',3,24);
  ridge([[398,200],[427,186],[467,182],[490,166],[541,163],[607,128],[650,113]],'#256e62',2,25);
  ridge([[461,204],[511,188],[573,178],[614,167],[656,140]],'#15574e',2,46);
  return '<svg class="landscape" viewBox="0 0 640 190" preserveAspectRatio="none" aria-hidden="true"><defs>'+
    '<linearGradient id="sky" x2="0" y2="1"><stop stop-color="#d4ede4"/><stop offset=".54" stop-color="#fcf4ce"/><stop offset="1" stop-color="#ceeadd"/></linearGradient>'+
    '<linearGradient id="water" x2="0" y2="1"><stop stop-color="#f6f1cd"/><stop offset="1" stop-color="#71b7ad"/></linearGradient>'+
    '<linearGradient id="cove" x2="0" y2="1"><stop stop-color="#ebeecd"/><stop offset="1" stop-color="#81beb4"/></linearGradient>'+
    '<linearGradient id="veil"><stop stop-color="#e4f2eb"/><stop offset=".18" stop-color="#e4f2eb" stop-opacity=".87"/><stop offset=".56" stop-color="#e4f2eb" stop-opacity="0"/></linearGradient>'+
    '<symbol id="pine" viewBox="0 0 10 34" preserveAspectRatio="none"><path d="M5 0 3.3 9l.9-1L2 15l1.4-.7L1 22l1.6-1L0 30l4.5-1v5h1v-5l4.5 1-2.6-9L9 22l-2.4-8 1.4 1-2.2-7 .9 1Z"/></symbol>'+
    '</defs><path d="M0 0h640v190H0Z" fill="url(#sky)"/><circle cx="365" cy="71" r="36" fill="#fff4bf" opacity=".55"/><circle cx="365" cy="71" r="29" fill="#ffd47e"/>'+
    '<g fill="#fff" opacity=".61"><path d="M394 47q15-4 30-3 21-9 35 0 17-1 26 3Z"/><path d="M249 57q16-4 35-4 12-6 29 1 18-1 23 3Z"/></g>'+layers+
    '<g stroke="#26584e" fill="none" stroke-width="1.6" stroke-linecap="round"><path d="M452 33q5-1 9 4 1-6 7-7m-34-7q4 0 6 3 1-3 5-5m31 21q3-1 6 2 0-3 4-5"/></g>'+
    '<g transform="translate(389 157)"><path d="M-10 0h21l-5 3H-6Z" fill="#26554b"/><path d="M0-17V-1h-9Z" fill="#fffcea"/><path d="M2-12V-1h6Z" fill="#ffedbb"/></g>'+
    '<path d="M0 0h640v190H0Z" fill="url(#veil)"/></svg>';
})();
