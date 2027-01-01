// Food models and small building blocks for the
// background of all other pages (city3d.js). Needs three/three.min.js first.
window.Food3D = window.THREE && (function () {
const T=window.THREE, {PI,sin,cos}=Math, TAU=PI*2, C=h=>new T.Color(h);
T.ColorManagement.legacyMode=false;
/* ---- helpers: material, glowing material, add a part, shapes ---- */
const std=(c,o)=>new T.MeshStandardMaterial(Object.assign({color:C(c),roughness:.55,metalness:.05},o));
const glow=(c,k)=>{const m=new T.MeshBasicMaterial({color:C(c)});m.color.multiplyScalar(k||1.6);return m};
const add=(p,g,m,x,y,z,cast)=>{const o=new T.Mesh(g,m);o.position.set(x||0,y||0,z||0);o.castShadow=cast!==false;o.receiveShadow=true;p.add(o);return o};
const box=(w,h,d)=>new T.BoxGeometry(w,h,d), cyl=(a,b,h,n)=>new T.CylinderGeometry(a,b,h,n||24), ball=(r,n)=>new T.SphereGeometry(r,n||20,(n||20)*.7|0);
/* ---- burger, noodles, donut, milk, pizza, laddu, apple, samosa ---- */
const FOOD=[
 g=>{const b=std('#f0a040');const t=add(g,new T.SphereGeometry(.62,22,12,0,TAU,0,PI/2),b,0,.14,0);t.scale.y=.8;add(g,cyl(.68,.68,.09,18),std('#5fd05a'),0,.1,0);add(g,cyl(.6,.6,.17),std('#7a3420'),0,-.03,0);const c=add(g,box(.95,.05,.95),std('#ffd23a'),0,.06,0);c.rotation.y=.4;add(g,cyl(.6,.5,.22),b,0,-.23,0);for(let i=0;i<9;i++){const a=i*2.4,r=.1+i*.045;add(g,ball(.04,6),std('#fff2cf'),cos(a)*r,.62-r*r*.75,sin(a)*r,false)}},
 g=>{const pr=[[.2,-.42],[.34,-.42],[.66,.02],[.72,.18],[.64,.16],[.5,-.1],[0,-.2]].map(p=>new T.Vector2(p[0],p[1]));add(g,new T.LatheGeometry(pr,28),std('#ff3f5e',{side:T.DoubleSide}));const n=std('#ffd873');for(let i=0;i<5;i++){const o=add(g,new T.TorusGeometry(.2+i*.075,.055,8,22),n,(i%2-.5)*.09,.14+(i%3)*.05,0);o.rotation.set(PI/2+.25*(i%2?1:-1),.2*i,0)}add(g,ball(.17,14),std('#fff8ea'),.22,.26,.14);add(g,ball(.09,10),std('#ff9a1f'),.25,.36,.2);for(const s of[0,.13]){const o=add(g,cyl(.028,.02,1.3,6),std('#8a4a2a'),-.2-s,.5,-.05);o.rotation.set(.2,0,.55)}},
 g=>{add(g,new T.TorusGeometry(.42,.23,14,30),std('#e0944a'));const i=add(g,new T.TorusGeometry(.42,.235,14,30),std('#ff6fae',{roughness:.25}),0,0,.05);i.scale.set(1,1,.9);const c=['#fff','#ffe14a','#5ad8ff','#8cf06a'];for(let k=0;k<20;k++){const a=k*2.39,r=.42+.12*sin(k*4);const o=add(g,box(.11,.035,.035),glow(c[k%4],1),cos(a)*r,sin(a)*r,.26,false);o.rotation.z=k}g.userData.tilt=-.5},
 g=>{const m=std('#f7fbff',{roughness:.15});add(g,cyl(.3,.3,.75),m,0,-.15,0);add(g,cyl(.15,.3,.3),m,0,.37,0);add(g,cyl(.15,.15,.16),m,0,.58,0);add(g,cyl(.18,.18,.12),std('#2f8cff'),0,.7,0);add(g,cyl(.31,.31,.3),std('#4fb4ff'),0,-.15,0)},
 g=>{const s=new T.Shape();s.moveTo(0,-.75);s.lineTo(.5,.45);s.quadraticCurveTo(0,.68,-.5,.45);add(g,new T.ExtrudeGeometry(s,{depth:.08,bevelSize:.03,bevelThickness:.03}),std('#ffc83d'));const c=add(g,cyl(.1,.1,1.02,12),std('#d8853a'),0,.5,.05);c.rotation.z=PI/2;for(const[x,y]of[[-.18,.22],[.2,.12],[0,-.24]]){const p=add(g,cyl(.12,.12,.05,16),std('#e2332f'),x,y,.12);p.rotation.x=PI/2}g.userData.tilt=-.2},
 g=>{const m=std('#ff9d1f',{roughness:.7});for(const[x,y,z]of[[-.3,0,.15],[.3,0,.15],[0,0,-.32],[0,.42,0]])add(g,ball(.32,18),m,x,y,z);add(g,cyl(.78,.55,.1,28),std('#5ad8d0',{metalness:.3}),0,-.33,0);for(const[x,y,z]of[[-.3,.31,.2],[.3,.31,.2],[0,.73,.04]])add(g,ball(.06,8),std('#5fd05a'),x,y,z,false)},
 g=>{const o=add(g,ball(.5,22),std('#ff3148',{roughness:.2}));o.scale.set(1.05,.95,1.05);const s=add(g,cyl(.035,.05,.32,6),std('#6a3a24'),.02,.55,0);s.rotation.z=-.25;const l=add(g,ball(.17,12),std('#4fd06a'),.2,.62,0);l.scale.set(1.2,.3,.6);l.rotation.z=.4},
 g=>{const c=new T.ConeGeometry(.62,.95,4,1);const o=add(g,c,std('#e8a03a',{flatShading:true,roughness:.7}));o.scale.z=.7;add(g,cyl(.74,.6,.08,24),std('#fff0dc'),0,-.5,0);add(g,ball(.15,12),std('#35c06a'),.5,-.38,.3)}
];
return {std,glow,add,box,cyl,ball,FOOD};
})();
