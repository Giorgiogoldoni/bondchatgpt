const fmt=v=>v==null?"N/D":Math.round(v)+"/100";
const band=v=>v==null?"Dati insufficienti":v<25?"Tranquillo":v<45?"Attenzione":v<65?"Deterioramento":v<80?"Stress elevato":"Stress estremo";
const cls=v=>v==null?"na":v<25?"low":v<45?"watch":v<65?"mid":v<80?"high":"extreme";
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
async function loadStress(){
 const readJson=async path=>{const r=await fetch(path+"?x="+Date.now(),{cache:"no-store"});if(!r.ok)throw new Error(path+" HTTP "+r.status);return r.json();};
 const [a,b]=await Promise.all([readJson("./data/stress_scores.json"),readJson("./data/stress_history.json")]);
 const root=document.querySelector("[data-stress]");
 const kind=root.dataset.stress;
 const names={bond_stress:"Bond Stress Score",sovereign_stress:"Government Bond Stress",emergency_stress:"Emergency Stress Score"};
 const score=a.scores?.[kind], coverage=a.coverage?.[kind]??0;
 document.getElementById("score").textContent=fmt(score);
 document.getElementById("status").textContent=band(score);
 document.getElementById("asof").textContent="Data disponibili al "+(a.as_of||"N/D")+" · Copertura "+coverage+"%";
 document.getElementById("description").textContent=names[kind]+(score==null?" · Punteggio non pubblicabile: copertura dati insufficiente.":"");
 const map={bond_stress:"bond_stress",sovereign_stress:"sovereign_stress",emergency_stress:"emergency_stress"};
 const hist=(b.history||[]).filter(x=>x[map[kind]]!=null);
 const last=hist.slice(-260);
 const W=900,H=230,p=24;
 if(last.length){
  const pts=last.map((x,i)=>[p+i*(W-2*p)/Math.max(1,last.length-1),H-p-(x[map[kind]]/100)*(H-2*p)]);
  const path=pts.map((q,i)=>(i?"L":"M")+q[0].toFixed(1)+","+q[1].toFixed(1)).join(" ");
  document.getElementById("chart").innerHTML='<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Storico punteggio da 1 a 100"><line x1="'+p+'" y1="'+(H-p-0.2*(H-2*p))+'" x2="'+(W-p)+'" y2="'+(H-p-0.2*(H-2*p))+'" stroke="#d7a23b" stroke-dasharray="5 5"/><line x1="'+p+'" y1="'+(H-p-0.45*(H-2*p))+'" x2="'+(W-p)+'" y2="'+(H-p-0.45*(H-2*p))+'" stroke="#d7a23b" stroke-dasharray="5 5"/><line x1="'+p+'" y1="'+(H-p-0.65*(H-2*p))+'" x2="'+(W-p)+'" y2="'+(H-p-0.65*(H-2*p))+'" stroke="#c66" stroke-dasharray="5 5"/><path d="'+path+'" fill="none" stroke="#1b5b8e" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/></svg><div class="muted">Ultime '+last.length+' osservazioni disponibili · linee tratteggiate: 20 / 45 / 65</div>';
 }else document.getElementById("chart").textContent="Storico non ancora disponibile.";
 const weights=a.weights?.[kind]||{};
 const factorRows=Object.entries(weights).map(([k,w])=>{let f=a.factors?.[({ "ECB New CISS":"ciss","Euro HY OAS":"hy_oas","Government stress":"sovciss","BTP-Bund":"sovereign_spreads","OAT-Bund":"sovereign_spreads","Bonos-Bund":"sovereign_spreads"})[k]];return '<tr><td>'+esc(k)+'</td><td>'+Math.round(w*100)+'%</td><td>'+(f?.status|| (f?"Disponibile":"Proxy / dato composito"))+'</td></tr>'}).join("");
 document.getElementById("weights").innerHTML=factorRows||"<tr><td colspan=3>Pesi non disponibili</td></tr>";
 document.getElementById("sources").innerHTML=Object.entries(a.factors||{}).map(([k,v])=>'<tr><td>'+esc(k)+'</td><td>'+esc(v.source||"")+'</td><td>'+esc(v.frequency||"")+'</td><td>'+esc(v.last_date||"N/D")+'</td><td>'+esc(v.status||"")+'</td></tr>').join("");
 document.getElementById("limits").innerHTML=(a.limitations||[]).map(x=>"<li>"+esc(x)+"</li>").join("");
 document.getElementById("errors").innerHTML=Object.entries(a.errors||{}).map(([k,v])=>"<li><b>"+esc(k)+":</b> "+esc(v)+"</li>").join("")||"<li>Nessun errore di acquisizione registrato.</li>";
 document.getElementById("scorecard").className="scorecard "+cls(score);
}
