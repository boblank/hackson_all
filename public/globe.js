/* An orthographic globe, tilted toward the main Europe–Asia event corridor. */
(()=>{
 const canvas=document.getElementById("globe"),ctx=canvas.getContext("2d");if(!ctx)return;
 const continents=[
 [[-10,36],[-9,43],[0,44],[-5,49],[2,51],[4,54],[9,55],[8,58],[6,58],[6,60],[12,65],[18,69],[28,71],[31,68],[23,65],[25,60],[30,60],[40,67],[50,69],[60,69],[68,73],[75,72],[83,74],[95,77],[110,75],[121,72],[135,72],[151,70],[167,67],[179,66],[179,56],[162,60],[157,52],[155,51],[155,57],[142,53],[139,46],[134,43],[132,42],[130,37],[128,35],[126,38],[124,40],[121,39],[122,36],[119,35],[122,31],[121,28],[118,24],[114,22],[110,21],[107,22],[106,19],[109,13],[106,10],[103,11],[100,14],[100,8],[104,2],[102,2],[98,8],[97,17],[94,18],[92,21],[89,22],[86,20],[83,17],[80,13],[78,8],[76,11],[73,17],[71,20],[69,23],[67,24],[62,25],[57,25],[56,27],[55,24],[58,23],[60,21],[54,17],[49,15],[44,12],[42,16],[37,23],[33,29],[32,31],[35,35],[34,36],[28,36],[26,39],[24,40],[24,36],[21,37],[19,40],[18,42],[14,45],[16,41],[18,40],[16,38],[13,41],[10,44],[8,44],[5,43],[3,42],[1,41],[-1,38],[-6,36]],
 [[-17,14],[-16,22],[-12,27],[-9,30],[-7,34],[1,36],[10,37],[13,33],[20,32],[24,31],[31,31],[33,27],[36,22],[41,14],[44,11],[51,12],[49,6],[45,1],[42,-1],[40,-5],[40,-11],[35,-17],[35,-23],[32,-26],[29,-31],[24,-34],[19,-35],[17,-29],[14,-22],[12,-16],[13,-10],[10,-5],[9,0],[9,4],[3,6],[-4,5],[-9,5],[-13,8]],
 [[112,-22],[114,-27],[115,-34],[121,-34],[130,-31],[135,-34],[140,-38],[147,-39],[153,-28],[150,-21],[145,-15],[143,-11],[140,-17],[137,-14],[132,-11],[128,-14],[122,-17],[119,-20]],
 [[-168,65],[-154,72],[-134,69],[-123,72],[-102,74],[-81,73],[-79,68],[-94,63],[-94,59],[-85,55],[-80,53],[-78,61],[-70,62],[-57,54],[-67,47],[-60,45],[-70,41],[-74,40],[-77,35],[-80,32],[-81,25],[-84,29],[-90,29],[-97,26],[-96,19],[-90,18],[-88,22],[-86,21],[-89,16],[-84,15],[-83,10],[-78,8],[-82,8],[-88,12],[-92,15],[-103,18],[-108,23],[-111,28],[-114,27],[-118,32],[-122,37],[-125,47],[-129,53],[-137,58],[-146,60],[-155,58],[-163,55],[-158,61]],
 [[-80,9],[-72,12],[-62,10],[-53,5],[-50,0],[-38,-4],[-35,-8],[-40,-18],[-43,-23],[-49,-28],[-52,-33],[-57,-38],[-63,-42],[-65,-49],[-68,-55],[-73,-51],[-75,-42],[-72,-33],[-70,-20],[-75,-15],[-81,-6]],
 [[-55,60],[-61,68],[-65,76],[-53,82],[-27,83],[-18,77],[-23,70],[-41,62]],
 [[-8,50],[-6,55],[-5,58],[-3,59],[-2,55],[1,52],[0,51]],[[-10,52],[-10,55],[-7,55],[-6,53]],[[-24,64],[-21,67],[-14,66],[-13,64]],[[130,31],[132,34],[136,35],[141,41],[143,44],[146,44],[143,42],[140,36],[138,34],[133,33]],[[119,22],[121,26],[122,25],[121,22]],[[47,-13],[50,-15],[49,-21],[46,-26],[44,-22]],[[94,5],[99,3],[106,-6],[103,-5]],[[108,3],[114,6],[118,2],[116,-3],[111,-4]],[[105,-6],[116,-8],[114,-9],[106,-8]],[[79,10],[82,8],[81,6],[79,7]]
 ];
 function inside(x,y,p){let ok=false;for(let i=0,j=p.length-1;i<p.length;j=i++){const [a,b]=p[i],[c,d]=p[j];if((b>y)!==(d>y)&&x<(c-a)*(y-b)/(d-b)+a)ok=!ok}return ok}
 const land=[];for(let lat=-64;lat<83;lat+=1.9){const step=2/Math.cos(lat*Math.PI/180);for(let lon=-180;lon<180;lon+=step){if(continents.some(p=>inside(lon,lat,p)))land.push([lon,lat])}}
 function draw(){
 const w=canvas.clientWidth,h=canvas.clientHeight;if(!w||!h)return;
 const scale=Math.min(devicePixelRatio||1,2);canvas.width=w*scale;canvas.height=h*scale;ctx.setTransform(scale,0,0,scale,0,0);
 const rad=Math.PI/180,cx=w*.59,cy=h*.72,r=Math.min(w*.37,h*.82),view=29*rad;
 function position(lon,lat){const l=(lon-62)*rad,t=lat*rad;return [cx+r*Math.cos(t)*Math.sin(l),cy-r*(Math.cos(view)*Math.sin(t)-Math.sin(view)*Math.cos(t)*Math.cos(l)), Math.sin(view)*Math.sin(t)+Math.cos(view)*Math.cos(t)*Math.cos(l)]}
 const shine=ctx.createRadialGradient(cx,cy,0,cx,cy,r*1.4);shine.addColorStop(0,"#8373de28");shine.addColorStop(.65,"#7368d62e");shine.addColorStop(1,"#7876e100");ctx.fillStyle=shine;ctx.fillRect(0,0,w,h);
 ctx.beginPath();ctx.arc(cx,cy,r,0,Math.PI*2);ctx.fillStyle="#322e66";ctx.fill();ctx.strokeStyle="#aaa3ff61";ctx.lineWidth=.85;ctx.stroke();
 function curve(coords,color,width){ctx.beginPath();let previous=false;for(const pt of coords){const [x,y,z]=position(...pt);if(z>0){previous?ctx.lineTo(x,y):ctx.moveTo(x,y);previous=true}else previous=false}ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke()}
 for(let lat=-75;lat<90;lat+=15){const line=[];for(let lon=-180;lon<=180;lon+=3)line.push([lon,lat]);curve(line,"#a69afa30",.65)}
 for(let lon=-180;lon<180;lon+=20){const line=[];for(let lat=-90;lat<=90;lat+=3)line.push([lon,lat]);curve(line,"#a69afa30",.65)}
 for(const [lon,lat] of land){const [x,y,z]=position(lon,lat);if(z<=0)continue;ctx.fillStyle="rgba(193,181,255,"+(.38+.45*z)+")";ctx.beginPath();ctx.arc(x,y,Math.max(.55,r*.0065),0,7);ctx.fill()}
 const cities=[[8.54,47.38],[121.47,31.23],[139.69,35.68],[103.82,1.35],[-.12,51.5]];
 for(const [i,j,arc] of [[0,1,.22],[1,3,.13],[0,3,.13],[1,2,.12],[4,0,.08]]){const [a,b]=cities.map(p=>position(...p)).filter((_,k)=>k===i||k===j);ctx.beginPath();ctx.moveTo(a[0],a[1]);ctx.quadraticCurveTo((a[0]+b[0])/2,(a[1]+b[1])/2-r*arc*2,b[0],b[1]);ctx.strokeStyle="#d6d1ffac";ctx.lineWidth=1.15;ctx.stroke()}
 for(const city of cities){const [x,y,z]=position(...city);if(z<0)continue;ctx.beginPath();ctx.arc(x,y,6,0,7);ctx.fillStyle="#cfc9ff33";ctx.fill();ctx.beginPath();ctx.arc(x,y,2.4,0,7);ctx.fillStyle="#e6ffe9";ctx.fill()}
 ctx.save();ctx.translate(cx,cy);ctx.rotate(-.26);ctx.beginPath();ctx.ellipse(0,0,r*1.39,r*.48,0,.05,Math.PI*1.08);ctx.strokeStyle="#c1b7ff66";ctx.setLineDash([3,4]);ctx.stroke();ctx.restore();
 }
 new ResizeObserver(draw).observe(canvas);draw();
})();
