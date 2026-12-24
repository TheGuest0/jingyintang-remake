/* ============ v0.10.42 BLENDER OUTDOOR + PUDDLE STEPS ============
   User: 「室外場景更真實 面數更高」「用blender捏」
   「室外地形、植被、店面細節、街道道具」
   「水坑採過去要向月台一樣」(踩過去要像月台一樣)
   Procedural v0.10.42 was deleted at user request
   (「你剛剛做的都先刪掉」) and redone as Blender models
   (blender/outdoor42.py -> assets/outdoor/*.glb: sculpted
   island terrain, trees/palm/bush/flowerbed/grass, facade
   kit, street props, vending machine). All static pieces
   are merged per material in JS: ~8 draw calls total.
   Upstream synced to TheGuest0/jingyintang 113be8b
   (「要和jingyintang同步更新」): NPC full-bone cabinet
   actions + gait v2 kept alongside rain-hurry/blob shadows.
   Puddle stepping follows norio/tokyo-platform: footfall
   ripple rings (uniform-age shader, cf. ripples.ts ring()),
   splash particles, CC0 puddle footsteps by j1987
   (freesound 106395, nine slots, speed-scaled), wet
   footprints that dry out, vehicle spray. Local visuals
   only; judgement/multiplayer untouched. */
var OUTDOOR_BASE='__OUTDOOR_BASE__';
var outdoorHiGroup=new THREE.Group();scene.add(outdoorHiGroup);
var outdoorGrassUni={value:0};
window.__outdoorTick=function(dt){
  outdoorGrassUni.value+=dt;
  if(window.__puddleStep)window.__puddleStep(dt);};
function outdoorApplyDetail(){
  outdoorHiGroup.visible=GFX.outdoor!=='low';}
(function loadBlenderOutdoor(){
  var kits={};var pending=5;
  function fail(file,err){
    console.warn('outdoor kit failed',file,err&&err.message||err);
    if(--pending===0)build();}
  ['terrain','vegetation','facade','street','vending'].forEach(function(name){
    var file=OUTDOOR_BASE+name+'.glb';
    var embedded=window.__OUTDOOR_B64&&window.__OUTDOOR_B64[name];
    var load=embedded?new Promise(function(resolve,reject){
      var bin=atob(embedded),buf=new Uint8Array(bin.length);
      for(var i=0;i<bin.length;i++)buf[i]=bin.charCodeAt(i);
      new THREE.GLTFLoader().parse(buf.buffer,'',resolve,reject);
    }):fetchGlb(file);
    load.then(function(gltf){
      kits[name]=gltf.scene;
      if(--pending===0)build();
    }).catch(function(err){fail(file,err);});});
  function kitObj(kit,name){
    var found=null;
    if(kits[kit])kits[kit].traverse(function(o){
      if(o.name===name)found=o;});
    return found;}
  /* merge collector: geometry baked to world, grouped by
     material name so the whole kit is a handful of draws */
  var buckets={core:{},hi:{},grass:{}};
  function collect(bucket,kit,name,x,y,z,ry,s){
    var src=kitObj(kit,name);if(!src)return;
    s=s||1;
    var m=new THREE.Matrix4().compose(
      new THREE.Vector3(x,y,z),
      new THREE.Quaternion().setFromAxisAngle(
        new THREE.Vector3(0,1,0),ry||0),
      new THREE.Vector3(s,s,s));
    src.updateMatrixWorld(true);
    src.traverse(function(o){
      if(!o.isMesh)return;
      var mats=Array.isArray(o.material)?o.material:[o.material];
      var groups=o.geometry.groups&&o.geometry.groups.length?
        o.geometry.groups:[{start:0,count:Infinity,materialIndex:0}];
      groups.forEach(function(g){
        var mat=mats[g.materialIndex||0];if(!mat)return;
        var geo=o.geometry.clone();
        if(g.count!==Infinity&&geo.index){
          var idx=geo.index.array.slice(g.start,g.start+g.count);
          geo.setIndex(new THREE.BufferAttribute(idx,1));}
        ['uv','uv1','tangent'].forEach(function(a){
          if(geo.attributes[a])geo.deleteAttribute(a);});
        if(!geo.attributes.color){
          var n=geo.attributes.position.count;
          var col=new Float32Array(n*3).fill(1);
          geo.setAttribute('color',
            new THREE.BufferAttribute(col,3));}
        geo.applyMatrix4(new THREE.Matrix4()
          .multiplyMatrices(m,o.matrixWorld));
        geo.clearGroups();
        var key=mat.name||'vc';
        (buckets[bucket][key]=buckets[bucket][key]||
          {mat:mat,geos:[]}).geos.push(geo);});});}
  function flush(bucket,parent,cast){
    Object.keys(buckets[bucket]).forEach(function(key){
      var b=buckets[bucket][key];
      var merged=THREE.BufferGeometryUtils
        .mergeGeometries(b.geos,false);
      if(!merged)return;
      var mat=b.mat.clone();
      mat.vertexColors=true;
      if(mat.name==='leaf')mat.side=THREE.DoubleSide;
      if(bucket==='grass'){
        mat.side=THREE.DoubleSide;
        mat.onBeforeCompile=function(sh){
          sh.uniforms.uWindT=outdoorGrassUni;
          sh.vertexShader='uniform float uWindT;\n'+
            sh.vertexShader.replace('#include <begin_vertex>',
            '#include <begin_vertex>\n'+
            'float sway=sin(uWindT*1.9+position.x*0.8+'+
            'position.z*0.63)*0.045*max(position.y,0.0);\n'+
            'transformed.x+=sway;transformed.z+=sway*0.6;');};}
      var mesh=new THREE.Mesh(merged,mat);
      mesh.castShadow=!!cast;mesh.receiveShadow=true;
      mesh.frustumCulled=false;mesh.matrixAutoUpdate=false;
      parent.add(mesh);});}
  function build(){
    /* terrain: weather-reactive (wet darkening / snow) */
    if(kits.terrain){
      var terr=kitObj('terrain','terrain');
      if(terr){
        terr.traverse(function(o){
          if(!o.isMesh)return;
          var mats=Array.isArray(o.material)?o.material:[o.material];
          mats.forEach(function(mat){
            mat.vertexColors=true;
            mat.userData.wxBase={rough:mat.roughness,
              env:mat.envMapIntensity||0.4,
              color:mat.color.clone()};
            WX_GROUND.push(mat);});
          o.receiveShadow=true;o.castShadow=false;});
        scene.add(terr);}}
    /* shore rocks ring (instanced placements, merged) */
    var rockNames=['rock_a','rock_b','rock_c'];
    for(var i=0;i<64;i++){
      var t=i/64,px,pz;
      if(t<0.30){px=-17+t/0.30*34;pz=33.6;}
      else if(t<0.52){px=19.6;pz=31-(t-0.30)/0.22*46.5;}
      else if(t<0.80){px=17-(t-0.52)/0.28*34;pz=-18.1;}
      else{px=-19.6;pz=-15.5+(t-0.80)/0.20*46.5;}
      collect('core','terrain',rockNames[i%3],
        px+(wxHash(i*3)-0.5)*2.2,-0.34+wxHash(i*7)*0.22,
        pz+(wxHash(i*5)-0.5)*2.2,wxHash(i)*6.28,
        0.55+wxHash(i*11)*1.5);}
    /* vegetation */
    [['tree_a',-15.3,-8,0.4],['tree_b',15.4,-5,2.1],
     ['tree_b',-15.5,5,4.0],['tree_a',15.3,9,1.2],
     ['tree_a',-15.6,29.6,2.8],['tree_b',15.6,29.6,5.1],
     ['tree_a',-15.4,-13.5,0.9],['tree_b',15.5,-13.2,3.3]
    ].forEach(function(p){
      collect('core','vegetation',p[0],p[1],0,p[2],p[3],1);});
    [['palm',-15.9,18,0.7],['palm',15.9,20,2.9],
     ['palm',-15.9,25.5,4.4],['palm',15.9,12.5,1.8]
    ].forEach(function(p){
      collect('core','vegetation',p[0],p[1],0,p[2],p[3],1);});
    for(var bx=-12;bx<=12;bx+=4){
      if(bx>-6&&bx<2)continue; /* entrance clear */
      collect('hi','vegetation','bush',bx,0,14.75,wxHash(bx)*3,0.95);}
    collect('hi','vegetation','flowerbed',-8.6,0,15.05,0,1);
    collect('hi','vegetation','flowerbed',6.4,0,15.05,0,1);
    collect('hi','vegetation','flowerbed',-14.9,0,22,Math.PI/2,1);
    collect('hi','vegetation','flowerbed',14.9,0,24,-Math.PI/2,1);
    /* grass tufts: side yards, back strip, shore verge */
    var grassN=IS_TOUCH?500:1200;
    for(var gi=0;gi<grassN;gi++){
      var gx,gz,zone=wxHash(gi*13);
      if(zone<0.42){gx=(wxHash(gi*3)<0.5?-1:1)*(14.1+wxHash(gi*5)*2.6);
        gz=-14.5+wxHash(gi*7)*28;}
      else if(zone<0.58){gx=-16+wxHash(gi*5)*32;gz=-15.2+wxHash(gi*7)*0.9;}
      else if(zone<0.80){gx=-16.5+wxHash(gi*5)*33;gz=28.7+wxHash(gi*7)*2.0;}
      else{gx=(wxHash(gi*3)<0.5?-1:1)*(16.2+wxHash(gi*5)*1.6);
        gz=-14+wxHash(gi*7)*44;}
      collect('grass','vegetation','grass_tuft',gx,0.0,gz,
        wxHash(gi)*6.28,0.8+wxHash(gi*11)*0.9);}
    /* facade kit */
    collect('core','facade','awning',-2.2,2.78,13.92,Math.PI,1);
    collect('core','facade','sign_frame',0,3.08,14.22,Math.PI,1);
    collect('core','facade','ramp',1.35,0,13.95,Math.PI,1);
    [[-13.85,-8,-Math.PI/2],[-13.85,1,-Math.PI/2],
     [13.85,-4,Math.PI/2],[13.85,6,Math.PI/2],
     [-7,-14.75,Math.PI],[7,-14.75,Math.PI]].forEach(function(p){
      collect('core','facade','ac_unit',p[0],0.55,p[1],p[2],1);});
    collect('core','facade','water_tank',-8.5,4.02,-8,0.4,1);
    collect('core','facade','vent_pipe',6,4.02,-6,0,1);
    collect('core','facade','vent_pipe',10.5,4.02,5,0,0.8);
    collect('core','facade','vent_pipe',-11,4.02,7,0,0.9);
    for(var px2=-9;px2<=9;px2+=6){
      collect('core','facade','parapet',px2,4.02,13.55,0,1);
      collect('core','facade','parapet',px2,4.02,-14.15,0,1);}
    for(var pz2=-11;pz2<=11;pz2+=6){
      collect('core','facade','parapet',-13.35,4.02,pz2,Math.PI/2,1);
      collect('core','facade','parapet',13.35,4.02,pz2,Math.PI/2,1);}
    for(var mx=-12;mx<12;mx+=1.5){
      if(mx>-5.2&&mx<-0.2)continue; /* door clear */
      collect('hi','facade','mullion',mx,0.12,13.86,0,1);}
    /* street props */
    collect('core','street','street_lamp',-9.37,0,16.0,-Math.PI/2,1);
    collect('core','street','street_lamp',8.82,0,16.0,-Math.PI/2,1);
    collect('core','street','street_lamp',-0.28,0,28.57,Math.PI/2,1);
    collect('core','street','bench',-10.5,0,15.35,Math.PI,1);
    collect('core','street','bench',9.8,0,15.35,Math.PI,1);
    collect('core','street','bench',-4,0,29.9,Math.PI,1);
    collect('core','street','bench',5.5,0,29.9,Math.PI,1);
    [[-12.6,20.9],[12.6,20.9],[-12.6,15.9],[12.6,15.9],
     [-3,28.9],[8,28.9]].forEach(function(p){
      collect('hi','street','cone',p[0],0,p[1],wxHash(p[0])*3,1);});
    collect('core','street','bin',0.9,0,14.75,0,1);
    collect('core','street','bin',-6.2,0,14.75,1.2,1);
    collect('core','street','bin',12.8,0,29.6,0.4,1);
    collect('core','street','bike_rack',11.6,0,15.1,0,1);
    collect('core','street','bicycle',11.2,0,15.15,0.06,1);
    collect('core','street','bicycle',12.0,0,15.05,-0.05,1);
    collect('core','street','signboard',-13.2,0,15.6,0.25,1);
    collect('core','street','signboard',13.4,0,28.9,2.85,1);
    for(var gx2=-15;gx2<15;gx2+=3)
      collect('core','street','guardrail',gx2,0,30.55,0,1);
    for(var gz2=16;gz2<29;gz2+=3){
      collect('core','street','guardrail',-16.75,0,gz2+3,Math.PI/2,1);
      collect('core','street','guardrail',16.75,0,gz2,-Math.PI/2,1);}
    for(var cx2=-16;cx2<16;cx2+=2){
      if(cx2>-5&&cx2<1)continue; /* entrance crossing */
      collect('core','street','curb',cx2,0,15.78,0,1);}
    collect('hi','street','drain',-8,0.005,20.65,0,1);
    collect('hi','street','drain',6,0.005,20.65,0,1);
    collect('hi','street','drain',-2,0.005,28.35,0,1);
    for(var bx2=0;bx2<8;bx2++)
      collect('hi','street','parking_stop',
        -9.92+bx2*3.3,0,16.15,0,1);
    flush('core',scene,true);
    flush('hi',outdoorHiGroup,true);
    flush('grass',outdoorHiGroup,false);
    outdoorApplyDetail();
    /* vending machine keeps its own textured materials */
    if(kits.vending){
      var v=kits.vending;
      v.position.set(3.4,0,14.45);v.rotation.y=0;
      v.traverse(function(o){
        if(o.isMesh){o.castShadow=true;o.receiveShadow=true;}});
      scene.add(v);}
    renderer.shadowMap.needsUpdate=true;
    window.__outdoorReady=true;
  }
})();

/* ---- puddle stepping (platform-style) ---- */
(function puddleSteps(){
  var PUD=window.__PUDDLES||[];
  function puddleAt(x,z){
    if(WX.wet<0.12)return 0;
    for(var i=0;i<PUD.length;i++){
      var p=PUD[i],dx=x-p.x,dz=z-p.z;
      var c=Math.cos(-p.rot),s=Math.sin(-p.rot);
      var lx=dx*c-dz*s,lz=dx*s+dz*c;
      var q=(lx*lx)/(p.rx*p.rx)+(lz*lz)/(p.rz*p.rz);
      if(q<1)return (1-q)*WX.wet;}
    return 0;}
  /* ripple ring pool: one instanced draw, age in shader */
  var RING_N=IS_TOUCH?32:64;
  var ringGeo=new THREE.RingGeometry(0.82,1.0,40);
  ringGeo.rotateX(-Math.PI/2);
  var ringBirth=new Float32Array(RING_N).fill(-99);
  var ringPos=new Float32Array(RING_N*3);
  var ringAmp=new Float32Array(RING_N);
  ringGeo.setAttribute('aBirth',
    new THREE.InstancedBufferAttribute(ringBirth,1));
  ringGeo.setAttribute('aPos',
    new THREE.InstancedBufferAttribute(ringPos,3));
  ringGeo.setAttribute('aAmp',
    new THREE.InstancedBufferAttribute(ringAmp,1));
  var stepUni={uT:{value:0}};
  var ringMat=new THREE.ShaderMaterial({transparent:true,
    depthWrite:false,uniforms:stepUni,
    vertexShader:[
     'attribute float aBirth;attribute vec3 aPos;',
     'attribute float aAmp;uniform float uT;',
     'varying float vA;',
     'void main(){float age=uT-aBirth;',
     ' float r=0.10+age*0.85;',
     ' vA=aAmp*exp(-age*2.6)*step(0.0,age)*step(age,1.7);',
     ' vec3 p=position*vec3(r,1.0,r)+aPos;',
     ' gl_Position=projectionMatrix*viewMatrix*vec4(p,1.0);}'].join('\n'),
    fragmentShader:[
     'varying float vA;',
     'void main(){gl_FragColor=vec4(0.85,0.92,0.97,vA*0.55);}'].join('\n')});
  var rings=new THREE.InstancedMesh(ringGeo,ringMat,RING_N);
  rings.frustumCulled=false;rings.renderOrder=3;scene.add(rings);
  var ringI=0;
  function ripple(x,z,amp){
    var i=ringI++%RING_N;
    ringBirth[i]=stepUni.uT.value;
    ringPos[i*3]=x;ringPos[i*3+1]=0.02;ringPos[i*3+2]=z;
    ringAmp[i]=amp;
    ringGeo.attributes.aBirth.needsUpdate=true;
    ringGeo.attributes.aPos.needsUpdate=true;
    ringGeo.attributes.aAmp.needsUpdate=true;}
  /* splash particle pool: one Points draw, ballistic in shader */
  var SP_N=IS_TOUCH?320:720;
  var spPos=new Float32Array(SP_N*3),spVel=new Float32Array(SP_N*3),
      spBirth=new Float32Array(SP_N).fill(-99);
  var spGeo=new THREE.BufferGeometry();
  spGeo.setAttribute('position',new THREE.BufferAttribute(spPos,3));
  spGeo.setAttribute('aVel',new THREE.BufferAttribute(spVel,3));
  spGeo.setAttribute('aBirth',new THREE.BufferAttribute(spBirth,1));
  var spMat=new THREE.ShaderMaterial({transparent:true,
    depthWrite:false,uniforms:stepUni,
    vertexShader:[
     'attribute vec3 aVel;attribute float aBirth;',
     'uniform float uT;varying float vA;',
     'void main(){float age=uT-aBirth;',
     ' vec3 p=position+aVel*age+vec3(0.0,-4.9,0.0)*age*age;',
     ' vA=step(0.0,age)*step(age,0.55)*(1.0-age/0.55);',
     ' vec4 mv=viewMatrix*vec4(p,1.0);',
     ' gl_PointSize=(2.6+age*3.0)*140.0/max(1.0,-mv.z*40.0);',
     ' gl_Position=projectionMatrix*mv;}'].join('\n'),
    fragmentShader:[
     'varying float vA;',
     'void main(){vec2 d=gl_PointCoord-0.5;',
     ' if(dot(d,d)>0.25)discard;',
     ' gl_FragColor=vec4(0.82,0.90,0.96,vA*0.8);}'].join('\n')});
  var splash=new THREE.Points(spGeo,spMat);
  splash.frustumCulled=false;splash.renderOrder=4;scene.add(splash);
  var spI=0;
  function spray(x,z,speed,dirX,dirZ,n,spread){
    for(var k=0;k<n;k++){
      var i=spI++%SP_N;
      spPos[i*3]=x;spPos[i*3+1]=0.03;spPos[i*3+2]=z;
      var a=Math.random()*Math.PI*2,r=Math.random()*spread;
      spVel[i*3]=Math.cos(a)*r+dirX*speed*0.35;
      spVel[i*3+1]=0.7+Math.random()*1.5*Math.min(1.6,speed*0.55);
      spVel[i*3+2]=Math.sin(a)*r+dirZ*speed*0.35;
      spBirth[i]=stepUni.uT.value;}
    spGeo.attributes.position.needsUpdate=true;
    spGeo.attributes.aVel.needsUpdate=true;
    spGeo.attributes.aBirth.needsUpdate=true;}
  /* wet footprints: instanced ellipses drying over ~7s */
  var FP_N=48;
  var fpGeo=new THREE.CircleGeometry(0.5,18);
  fpGeo.rotateX(-Math.PI/2);fpGeo.scale(0.16,1,0.34);
  var fpBirth=new Float32Array(FP_N).fill(-99);
  var fpPos=new Float32Array(FP_N*3),fpRot=new Float32Array(FP_N);
  fpGeo.setAttribute('aBirth',
    new THREE.InstancedBufferAttribute(fpBirth,1));
  fpGeo.setAttribute('aPos',
    new THREE.InstancedBufferAttribute(fpPos,3));
  fpGeo.setAttribute('aRot',
    new THREE.InstancedBufferAttribute(fpRot,1));
  var fpMat=new THREE.ShaderMaterial({transparent:true,
    depthWrite:false,uniforms:stepUni,
    vertexShader:[
     'attribute float aBirth;attribute vec3 aPos;',
     'attribute float aRot;uniform float uT;varying float vA;',
     'void main(){float age=uT-aBirth;',
     ' vA=0.34*exp(-age*0.42)*step(0.0,age);',
     ' float c=cos(aRot),s=sin(aRot);',
     ' vec3 p=vec3(position.x*c-position.z*s,0.0,',
     '   position.x*s+position.z*c)+aPos;',
     ' gl_Position=projectionMatrix*viewMatrix*vec4(p,1.0);}'].join('\n'),
    fragmentShader:[
     'varying float vA;',
     'void main(){gl_FragColor=vec4(0.05,0.06,0.07,vA);}'].join('\n')});
  var prints=new THREE.InstancedMesh(fpGeo,fpMat,FP_N);
  prints.frustumCulled=false;prints.renderOrder=2;scene.add(prints);
  var fpI=0;
  function footprint(x,z,rot){
    var i=fpI++%FP_N;
    fpBirth[i]=stepUni.uT.value;
    fpPos[i*3]=x;fpPos[i*3+1]=0.014;fpPos[i*3+2]=z;fpRot[i]=rot;
    fpGeo.attributes.aBirth.needsUpdate=true;
    fpGeo.attributes.aPos.needsUpdate=true;
    fpGeo.attributes.aRot.needsUpdate=true;}
  /* CC0 puddle footsteps (j1987, freesound 106395) nine
     slots like the platform; procedural fallback splash */
  var stepBuf=null,stepLoading=false,recentSlots=[];
  function ensureStepAudio(){
    if(stepBuf||stepLoading||!window.wxAudio)return;
    stepLoading=true;
    var embedded=window.__OUTDOOR_B64&&
      window.__OUTDOOR_B64.puddleSteps;
    var get=embedded?Promise.resolve(
      Uint8Array.from(atob(embedded),
        function(c){return c.charCodeAt(0);}).buffer)
      :fetch(OUTDOOR_BASE+'puddle-steps.wav')
        .then(function(r){return r.arrayBuffer();});
    get.then(function(buf){
      return wxAudio.ctx.decodeAudioData(buf);
    }).then(function(dec){stepBuf=dec;})
    .catch(function(){stepLoading=false;});}
  function stepSound(speed,wet,side){
    if(!window.wxAudio)return;
    ensureStepAudio();
    var ctx=wxAudio.ctx;
    if(stepBuf){
      var slots=[0,1,2,3,4,5,6,7,8].filter(function(i){
        return recentSlots.indexOf(i)<0;});
      var idx=slots[Math.floor(Math.random()*slots.length)];
      recentSlots.push(idx);
      if(recentSlots.length>4)recentSlots.shift();
      var len=stepBuf.duration/9;
      var src=ctx.createBufferSource();src.buffer=stepBuf;
      src.playbackRate.value=0.85+0.05*Math.min(speed,3)+
        Math.random()*0.09;
      var g=ctx.createGain();
      g.gain.value=wet*Math.pow(Math.min(speed,2.65)/1.69,0.61)*0.9;
      var pan=ctx.createStereoPanner?
        ctx.createStereoPanner():null;
      src.connect(g);
      if(pan){pan.pan.value=0.12*side;g.connect(pan);
        pan.connect(ctx.destination);}
      else g.connect(ctx.destination);
      src.start(ctx.currentTime,idx*len,len);
    }else{
      /* procedural splash: filtered noise burst */
      var n=ctx.sampleRate*0.22;
      var buf=ctx.createBuffer(1,n,ctx.sampleRate);
      var d=buf.getChannelData(0);
      for(var i=0;i<n;i++)
        d[i]=(Math.random()*2-1)*Math.pow(1-i/n,1.6);
      var src2=ctx.createBufferSource();src2.buffer=buf;
      var f=ctx.createBiquadFilter();f.type='bandpass';
      f.frequency.value=900+speed*350;f.Q.value=0.8;
      var g2=ctx.createGain();
      g2.gain.value=0.16*wet*Math.min(1.4,speed*0.5);
      src2.connect(f);f.connect(g2);g2.connect(ctx.destination);
      src2.start();}}
  /* stride tracking for player / NPC cats / vehicles */
  var trackers=new Map();
  function stride(key,x,z,heading,dt,isVehicle){
    var tr=trackers.get(key);
    if(!tr){tr={x:x,z:z,acc:0,side:1,wetFeet:0,cool:0};
      trackers.set(key,tr);return;}
    var dx=x-tr.x,dz=z-tr.z;
    var dist=Math.hypot(dx,dz);
    tr.x=x;tr.z=z;
    if(dt<=0||dist>2.5)return;
    var speed=dist/dt;
    tr.cool-=dt;
    if(isVehicle){
      var wetV=puddleAt(x,z);
      if(wetV>0.05&&speed>1.2&&tr.cool<=0){
        tr.cool=0.09;
        var fx=Math.sin(heading),fz=-Math.cos(heading);
        spray(x-fx*1.2,z-fz*1.2,speed,-fx,-fz,
          IS_TOUCH?7:14,1.1);
        ripple(x,z,0.8);}
      return;}
    tr.acc+=dist;
    var strideLen=speed>3.2?1.05:0.72;
    if(tr.acc<strideLen||speed<0.25)return;
    tr.acc=0;tr.side*=-1;
    var wet=puddleAt(x,z);
    var px2=Math.cos(heading)*0.14*tr.side,
        pz2=Math.sin(heading)*0.14*tr.side;
    if(wet>0.04){
      tr.wetFeet=1;
      ripple(x+px2,z+pz2,0.55+wet*0.7);
      ripple(x+px2,z+pz2,0.35);
      spray(x+px2,z+pz2,speed,
        dist>0?dx/dist:0,dist>0?dz/dist:0,
        Math.round((IS_TOUCH?7:14)*(0.5+wet)),0.55);
      if(key==='player')stepSound(speed,wet,tr.side);
    }else if(tr.wetFeet>0.05){
      footprint(x+px2,z+pz2,-heading);
      tr.wetFeet*=0.72;}}
  window.__puddleStep=function(dt){
    stepUni.uT.value+=dt;
    if(WX.wet<0.05&&WX.rain<0.05)return;
    if(typeof player!=='undefined'&&player.py>97)
      stride('player',X(player.px),Z(player.py),
        player.heading,dt,false);
    if(typeof catNpcs!=='undefined')
      for(var i=0;i<catNpcs.length;i++){
        var n=catNpcs[i];
        if(n.py>97)stride(n,X(n.px),Z(n.py),n.heading,dt,false);}
    if(typeof VEHICLES!=='undefined')
      for(var j=0;j<VEHICLES.length;j++){
        var v=VEHICLES[j];
        stride(v,X(v.px),Z(v.py),v.heading,dt,true);}};
  window.__puddleAt=puddleAt;
  window.__puddleSplash=function(x,z,speed){
    ripple(x,z,1);spray(x,z,speed||1.6,0,0,16,0.6);
    stepSound(speed||1.6,1,1);};
})();
