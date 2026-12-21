'use strict';

// This directory is curated separately from the collectors. Missing data cannot create a candidate.
// Each flag sits at the end of a leader line. Its side and height separate nearby places.
const placeDirectory=[
  ['co-city-alamosa','Alamosa','0801090','active',0,83,
    'https://cityofalamosa.community.diligentoneplatform.com/Portal/MeetingSchedule.aspx'],
  ['tx-city-bellaire','Bellaire','4807300','candidate',0,78,
    'https://www.bellairetx.gov/1045/Agenda-Management-System'],
  ['co-county-chaffee-county','Chaffee County','08015','active',0,49,
    'https://chaffeecoco.portal.civicclerk.com/'],
  ['co-city-colorado-springs','Colorado Springs','0816000','active',1,32,
    'https://coloradosprings.gov/calendar'],
  ['co-city-denver','Denver','0820000','candidate',1,15,
    'https://www.denvergov.org/Government/Agencies-Departments-Offices/Agencies-Departments-Offices-Directory/Denver-City-Council'],
  ['co-county-el-paso-county','El Paso County','08041','active',1,49,
    'https://www.agendasuite.org/iip/elpaso'],
  ['il-city-highland-park','Highland Park','1734722','candidate',0,26,
    'https://highlandparkil.portal.civicclerk.com/'],
  ['tx-city-houston','Houston','4835000','candidate',1,45,
    'https://www.houstontx.gov/citysec/agenda/agendaindex'],
  ['co-city-manitou-springs','Manitou Springs','0848445','active',0,32,
    'https://manitouspringsco.portal.civicclerk.com/'],
  ['fl-city-miami-beach','Miami Beach','1245025','candidate',0,54,
    'https://www.miamibeachfl.gov/city-hall/city-clerk/meetings-and-agendas/'],
  ['co-city-pueblo','Pueblo','0862000','active',1,66,
    'https://puebloco.portal.civicclerk.com/'],
  ['co-city-salida','Salida','0867280','active',0,66,
    'https://salidaco.portal.civicclerk.com/'],
  ['co-city-trinidad','Trinidad','0878610','active',1,83,
    'https://www.trinidad.co.gov/government/agendas___minutes/'],
  ['co-town-winter-park','Winter Park','0885705','candidate',0,15,
    'https://wpgov.com/our-government/councils-commissions/town-council/']
].map(([id,name,code,status,right,top,source])=>({id,name,code,status,right,top,source,state:id.slice(0,2).toUpperCase()}));
const placeStates={
  CO:['Colorado',266,222,20,35],
  FL:['Florida',582,400,84,63],
  IL:['Illinois',469,213,72,25],
  TX:['Texas',346,355,36,83]
};
const placeLabels={
  active:'Monitoring',building:'Integration underway',candidate:'Not yet monitored',paused:'Updates interrupted'
};

function placeScope(params) {
  const place=placeDirectory.find(p=>p.id===params.get('area'));
  const state=place?.state || (Object.hasOwn(placeStates,params.get('state'))?params.get('state'):'');
  return {mode:'coverage',places:true,period:'history',q:'',state,area:place?.id||''};
}
function placeURL(state='',id='') {
  return '?view=places'+(state?'&state='+encodeURIComponent(state):'')+(id?'&area='+encodeURIComponent(id):'');
}
function placeFlag(status) {
  return '<svg class="place-flag '+status+'" viewBox="0 0 20 22" aria-hidden="true">'+
    '<path fill="currentColor" d="M4 3Q7 1 11 3T19 3V14Q16 16 11 14T4 14Z"/>'+
    '<path d="M3 2V20" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>';
}
function placeHealth(p) {
  if (p.status!=='active') return p.status;
  const area=areas[p.id];
  // A calendar error alone does not mean that all collections have stopped.
  if (!loaded || !area || area.state!==p.state || area.city!==p.name ||
      !$('freshness').hidden || !recentCheck(indexedAt,2)) return 'paused';
  return 'active';
}
function placeAnchor(state,id,content,attrs='') {
  return '<a data-explore href="'+esc(placeURL(state,id))+'" '+attrs+'>'+content+'</a>';
}
// Positions in the same 760 × 480 Albers frame as the place flags. Only a few
// route shields stay visible with the flags. The larger view adds geographic labels.
const stateContext={
  CO:{frame:'96 22 568 435',roads:[[298,175,70],[419,97,25],[440,376,25],[488,123,76]],
    labels:[[236,168,'Colorado River',-21],[202,307,'Blue Mesa Res.',-10],
      [535,348,'Arkansas River',6],[302,388,'Rio Grande',18],[495,89,'South Platte',-7]],
    terrain:[[320,232,'Rocky Mountains',-51],[549,253,'Great Plains',0]]},
  TX:{frame:'121 7 520 464',roads:[[325,82,40],[350,194,20],[322,255,10],[464,251,35],[513,228,45]],
    labels:[[298,332,'Rio Grande',9],[407,127,'Red River',10],[508,279,'Brazos',48],[486,116,'Lake Texoma',0]],
    terrain:[[330,58,'High Plains',0],[411,283,'Hill Country',-7]]},
  IL:{frame:'172 0 420 480',roads:[[394,116,80],[367,245,55],[452,208,57],[345,154,74]],
    labels:[[256,221,'Mississippi River',64],[354,216,'Illinois River',-55],[442,422,'Ohio River',-18],[516,36,'Lake Michigan',0]],
    terrain:[]},
  FL:{frame:'99 0 585 479',roads:[[274,49,10],[469,159,75],[560,230,95],[487,304,75]],
    labels:[[633,290,'Lake Okeechobee',0],[537,140,'St. Johns River',65]],
    terrain:[[535,369,'Everglades',0]]}
};

function geographicLayer(state) {
  const {roads,labels,terrain}=stateContext[state];
  const names=(rows,type)=>rows.map(([x,y,name,angle])=>
    '<text class="'+type+'" transform="translate('+x+' '+y+') rotate('+angle+')">'+
      (name.startsWith('Lake ') && state!=='TX'?'Lake<tspan x="0" dy="16">'+name.slice(5)+'</tspan>':name)+'</text>').join('');
  return '<image width="760" height="480" href="terrain/'+state+'.webp"/>'+
    '<g class="map-labels">'+names(labels,'water-name')+names(terrain,'land-name')+
    (state==='FL'?'<path d="M553 293h50" stroke="#236184" stroke-width="1.3"/>':'')+
    (state==='CO'?'<path d="M247 296l15 -6" stroke="#236184" stroke-width="1.3"/>':'')+'</g>'+
    '<g class="map-routes">'+roads.map(([x,y,n])=>'<g transform="translate('+x+' '+y+')">'+
      '<rect x="-17" y="-10" width="34" height="20" rx="5"/><text y="4.5">I-'+n+'</text></g>').join('')+'</g>';
}

function placeMap(s,list) {
  const geo=placeMaps[s.state||'US'];
  const overview=!s.state;
  const lines=[],targets=[];
  function leader(x,y,left,top,selected=false) {
    lines.push('<g'+(selected?' class="selected"':'')+'><line x1="'+x+'" y1="'+y+'" x2="'+
      Math.round(7.6*left)+'" y2="'+Math.round(4.8*top)+'" data-top="'+top+'"/>'+
      '<circle cx="'+x+'" cy="'+y+'" r="5"/></g>');
  }
  if (overview) {
    for (const [key,[name,x,y,left,top]] of Object.entries(placeStates)) {
      const group=list.filter(p=>p.state===key);
      const flags=[...new Set(group.map(placeHealth))].map(placeFlag).join('');
      leader(x,y,left,top);
      targets.push(placeAnchor(key,'',flags+'<span>'+name+'</span><b>'+group.length+'</b>',
        'class="atlas-key" style="left:'+left+'%;top:'+top+'%" aria-label="'+name+', '+plural(group.length,'place')+'"'));
    }
  } else {
    for (const p of list) {
      const [x,y]=geo[p.code], status=placeHealth(p), selected=p.id===s.area;
      leader(x,y,p.right?84:16,p.top,selected);
      targets.push(placeAnchor(p.state,p.id,placeFlag(status)+'<span>'+esc(p.name)+'</span>',
        'class="atlas-pin '+(p.right?'east':'west')+'" style="top:'+p.top+'%" '+
        'aria-label="'+esc(p.name+', '+placeLabels[status])+'"'+(selected?' aria-current="location"':'')));
    }
  }
  return '<div class="atlas" id="state-map" role="group" aria-label="'+(overview?'Select a state':'Select a jurisdiction')+'">'+
    '<svg class="atlas-land" viewBox="0 0 760 480" aria-hidden="true"><path class="land" d="'+geo.land+'"/>'+
    (overview?Object.keys(placeStates).map(st=>'<path class="featured-state" data-region="'+st+'" d="'+geo[st]+'"/>').join(''):'')+
    (overview?'':geographicLayer(s.state))+
    '<g class="flag-lines">'+lines.join('')+'</g></svg>'+targets.join('')+'</div>';
}

// The map keeps its proportions on phones. The labels can spread into the extra vertical space.
let placeResize;
function fitLeaders(atlas) {
  placeResize?.disconnect();
  placeResize=new ResizeObserver(([{contentRect:{width,height}}])=>{
    if (!width) return;
    for (const line of atlas.querySelectorAll('line[data-top]'))
      line.setAttribute('y2',240+(Number(line.dataset.top)/100-.5)*760*height/width);
  });
  placeResize.observe(atlas);
}

function placeList(s,list) {
  if (!s.state) return '<h2>Browse by state</h2><div class="atlas-states">'+Object.entries(placeStates).map(([st,[name]])=>{
    const group=list.filter(p=>p.state===st);
    const tracked=group.filter(p=>p.status==='active').length;
    return placeAnchor(st,'','<svg viewBox="0 0 760 480" aria-hidden="true"><path d="'+placeMaps[st].land+'"/></svg>'+
      '<span><strong>'+name+'</strong><small>'+plural(group.length,'jurisdiction')+' · '+tracked+' monitored</small></span>'+icon('arrow'));
  }).join('')+'</div><p class="atlas-note">The directory covers selected places. Coverage requests will open in a later release.</p>';
  return '<h2>'+placeStates[s.state][0]+'</h2><div class="place-rows">'+list.map(p=>{
    const status=placeHealth(p);
    const incomplete=areas[p.id]?.calendarCheck;
    const alert=status==='active' && ['partial','error','not-run'].includes(incomplete);
    return placeAnchor(p.state,p.id,placeFlag(status)+'<strong>'+esc(p.name)+'</strong>'+
      '<small'+(alert?' class="place-alert"':'')+'>'+(alert?'Calendar warning':placeLabels[status])+'</small>'+icon('arrow'));
  }).join('')+'</div>';
}

function placeDetails(p) {
  const status=placeHealth(p), id=p.id;
  const office=p.state==='FL'?'City Commission':id.includes('-county-')?'Board of County Commissioners':
    id.includes('-town-')?'Town Council':'City Council';
  const official=link('Official meeting source',p.source);
  const title=placeAnchor(p.state,'','‹ All in '+placeStates[p.state][0],'class="place-back"')+
    '<h2>'+esc(p.name)+', '+p.state+'</h2><div class="place-status">'+placeFlag(status)+placeLabels[status]+'</div>';
  if (status==='candidate'||status==='building') {
    return title+'<p>MeetingWatch '+(status==='candidate'?'doesn’t monitor this '+office.toLowerCase()+' yet.':
      'is checking sources for this '+office.toLowerCase()+'.')+' You can read the official records now.</p>'+
      '<div class="place-source">'+official+'</div><p class="atlas-note">Coverage requests aren’t open yet. Exploring a place leaves your watchlist unchanged.</p>';
  }
  let result=title+'<div class="place-source">'+official+'</div>';
  if (status==='paused') result+='<p class="place-warning">Still monitored. Current updates are unavailable. Check the official site for changes.</p>';
  if (!loaded || areas[id]?.state!==p.state || areas[id]?.city!==p.name) return result;
  const data=jurisdictionCoverage(id);
  const videos=meetings.filter(m=>m.area===id && recordingFor(m)).length;
  const route='&amp;area='+encodeURIComponent(id);
  const entry=(n,label,to)=>n?'<a href="?'+to+route+'">'+plural(n,label)+icon('arrow')+'</a>':'';
  const modal=(n,label,metric)=>n?'<button data-metric="'+metric+'">'+plural(n,label)+icon('arrow')+'</button>':'';
  const alerts=coverageReport?.version===1 && Array.isArray(coverageReport.findings)?
    coverageReport.findings.filter(f=>f?.area===id):[];
  const empty=alerts.find(f=>f.kind==='calendar' && f.code==='empty');
  const gaps=alerts.filter(f=>f.kind==='document'||f.kind==='minutes').length;
  const warning=calendarWarning([id])||(empty?'<p class="place-warning">'+esc(empty.text)+'</p>':'');
  const next=data.future && data.future===data.stages.unconfirmed?'View unconfirmed dates':data.future?plural(data.future,'upcoming listing'):'Check upcoming meetings';
  return result+warning+'<a class="place-next" href="?period=upcoming'+route+'">'+next+icon('arrow')+'</a>'+
    (data.from?'<p class="place-period">History · '+stamp(data.from)+' – '+stamp(data.to)+'</p>':'')+
    '<div class="place-tools">'+entry(data.past,'past meeting','period=history')+
    entry(videos,'recording','view=recordings')+modal(data.officials,'official','officials')+
    entry(data.decisions,'verified decision','view=decisions')+
    entry(data.documents,'item link','view=documents')+modal(packetList(id).length,'full packet','packets')+
    modal(data.issues,'numbered issue','issues')+modal(data.guides.length,'guide','guides')+'</div>'+
    '<a class="place-checks" href="?view=coverage&amp;show=gaps#source-'+id+'">Sources &amp; gaps'+
    (gaps?' · '+plural(gaps,'document notice'):'')+icon('arrow')+'</a>';
}

function renderPlaces(s) {
  const view=$('coverage-view');
  const chosen=placeDirectory.find(p=>p.id===s.area);
  const list=placeDirectory.filter(p=>!s.state||p.state===s.state);
  const state=s.state?placeStates[s.state][0]:'United States';
  document.title=(chosen?chosen.name+', '+s.state:s.state?state:'Explore places')+' · MeetingWatch Research';
  const option=(val,name)=>'<option value="'+val+'">'+esc(name)+'</option>';
  const unavailable=!loaded?'<p class="note">Research data is unavailable. Official links still work. <a href="">Try again</a></p>':'';
  view.innerHTML='<div class="hero places-heading"><div class="wrap"><div><h1>Explore places</h1>'+
    '<p>Find meetings, recordings and official sources by location.</p></div>'+
    '<div class="place-selectors"><label>State<select id="place-state">'+option('','All states')+
    Object.entries(placeStates).map(([key,[name]])=>option(key,name)).join('')+'</select></label>'+
    '<label>Jurisdiction<select id="place-area">'+option('','All jurisdictions')+
    list.map(p=>option(p.id,p.name+(s.state?'':', '+p.state))).join('')+'</select></label></div></div></div>'+
    '<div class="wrap coverage-body places-body">'+unavailable+'<div class="place-layout">'+
    '<div class="map-card"><div class="map-toolbar"><strong>'+state+'</strong><span>'+plural(list.length,'place')+'</span>'+
    (chosen?'<a class="place-mobile" href="#place-panel">Details ↓</a>':'')+
    (s.state?'<button id="map-focus" type="button" aria-controls="state-map">'+icon('map')+'Geography</button>'+
      placeAnchor('','','‹ All states'):'<span>Choose a state</span>')+'</div>'+placeMap(s,list)+
    (s.state?'<div class="map-key"><span>Major highways</span><span>Rivers &amp; lakes</span></div>':'')+
    '<div class="place-legend">'+Object.entries(placeLabels).map(([key,name])=>
      '<span>'+placeFlag(key)+name+'</span>').join('')+'</div></div>'+
    '<section class="place-panel" id="place-panel" tabindex="-1" aria-labelledby="place-heading">'+
    (chosen?placeDetails(chosen):placeList(s,list))+'</section></div>'+
    '<div class="place-foot"><span>Approximate locations · U.S. Census Bureau, 2024</span>'+
    '<a href="?view=coverage">Compare coverage '+icon('arrow')+'</a></div>'+
    (s.state?'<p class="map-credits">Shading varies by state. Selected features are for orientation. '+
      '<a href="https://www.mapzen.com/data/elevation/">Mapzen</a> terrain courtesy of the '+
      '<a href="https://github.com/tilezen/joerd/blob/master/docs/attribution.md">U.S. Geological Survey and NOAA</a>. '+
      'Roads and water by <a href="https://www.naturalearthdata.com/">Natural Earth</a>.</p>':'')+'</div>';
  view.querySelector('.place-panel h2').id='place-heading';
  if (typeof ResizeObserver!=='undefined') fitLeaders(view.querySelector('.atlas'));
  if (s.state) $('map-focus').onclick=()=>{
    const open=view.querySelector('.map-card').classList.toggle('map-only');
    const toggle=$('map-focus');
    toggle.innerHTML=icon('map')+(open?'Show flags':'Geography');
    const atlas=view.querySelector('.atlas'), {roads,labels,terrain}=stateContext[s.state];
    const names=[...new Set(roads.map(r=>'I-'+r[2])),...labels.map(l=>l[2].replace('Res.','Reservoir')),...terrain.map(t=>t[2])];
    const key=view.querySelector('.map-key');
    if (open) {
      const summary=document.createElement('small');
      summary.textContent=names.join(' · ');
      key.append(summary);
    } else key.querySelector('small')?.remove();
    atlas.setAttribute('role',open?'img':'group');
    atlas.setAttribute('aria-label',open?state+' relief map with '+names.join(', '):'Select a jurisdiction');
    view.querySelector('.atlas-land').setAttribute('viewBox',open?stateContext[s.state].frame:'0 0 760 480');
  };
  $('place-state').value=s.state;
  $('place-area').value=s.area;
  function choose(href,focus) {
    if (href!==location.search) history.pushState(null,'',href);
    render();
    const next=$(focus);
    next.focus({preventScroll:true});
    if (next.getBoundingClientRect().top<0 || next.getBoundingClientRect().top>innerHeight*.66)
      next.scrollIntoView({block:'start'});
  }
  $('place-state').onchange=e=>choose(placeURL(e.target.value),'place-state');
  $('place-area').onchange=e=>{
    const p=list.find(item=>item.id===e.target.value);
    choose(placeURL(p?.state||s.state,p?.id),p && matchMedia('(pointer:coarse)').matches?'place-panel':'place-area');
  };
  for (const a of view.querySelectorAll('[data-explore]')) a.onclick=e=>{
    if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    choose(a.search,new URL(a.href).searchParams.has('area')?'place-panel':'place-area');
  };
  for (const shape of view.querySelectorAll('[data-region]'))
    shape.onclick=()=>choose(placeURL(shape.dataset.region),'place-area');
  for (const btn of view.querySelectorAll('[data-metric]'))
    btn.onclick=()=>openCoverageMetric(btn.dataset.metric,s.area);
}
