"use strict";
const $ = id => document.getElementById(id);
const svg = (content, cls="") => '<svg aria-hidden="true" class="'+cls+'" viewBox="0 0 24 24">'+content+'</svg>';
const upload = svg('<path d="M4 15v4q0 2 2 2h12q2 0 2-2v-4M12 16V3m-5 5 5-5 5 5"/>');
const arrow = svg('<path d="M5 19 19 5M6 5h13v13"/>',"arrow");
const tools = {
  split:["拆分 PDF","提取指定页面，或拆成多个文件","开始拆分","#f06433","#ffede1"],
  merge:["合并 PDF","调整文件顺序，合成一份 PDF","开始合并","#7758db","#f0ebff"],
  compress:["压缩 PDF","减小文件体积，自选压缩等级","开始压缩","#09977e","#ddf7f0"],
  to_word:["PDF 转 Word","将 PDF 转为可编辑的 Word 文档","转换为 Word","#326be0","#e6efff"],
  to_pdf:["Word 转 PDF","将 DOC、DOCX 文档转为 PDF","转换为 PDF","#eb4c50","#ffe8ea"]
};
function icon(t){
  const [,,,c,pale]=tools[t];
  const page=(x,y,fill,stroke)=>`<g transform="translate(${x} ${y})" stroke="${stroke}" fill="${fill}"><path d="M5 0H25L38 13V44Q38 49 33 49H5Q0 49 0 44V5Q0 0 5 0Z"/><path d="M25 0V9Q25 13 29 13H38" fill="none"/></g>`;
  const chars=(x,y,txt,size,color)=>`<text x="${x}" y="${y}" stroke="none" fill="${color}" font-family="Arial" font-size="${size}" font-weight="bold" text-anchor="middle">${txt}</text>`;
  let shape;
  if(t==="split") shape=`<g transform="rotate(-9 26 29)">${page(6,8,pale,c)}<path d="M14 23h10m-10 7h8m-8 7h9"/></g><g transform="rotate(8 49 33)">${page(28,11,"white",c)}<path d="M38 32h17m-17 7h12m-12 7h15"/></g><path d="M26 6v55" stroke="white" stroke-width="7"/><path d="M26 4v58" stroke-dasharray="3 5"/>`;
  else if(t==="merge") shape=page(5,4,pale,c)+page(16,10,"white",c)+page(27,16,c,c)+'<path d="M37 41h18m-9-9v18" stroke="white" stroke-width="3.5"/>';
  else if(t==="compress") shape=page(17,9,pale,c)+'<path d="M27 29h18m-18 7h18m-18 7h12" stroke-width="2"/><path d="M4 3l13 13m-12 0h12V4m51 61L55 52m0 12V52h12" stroke="white" stroke-width="8"/><path d="M4 3l13 13m-12 0h12V4m51 61L55 52m0 12V52h12" stroke-width="3.6"/>';
  else {
    const w=t==="to_word";
    shape=page(5,4,pale,c)+chars(16.5,34,w?"PDF":"W",w?9:17,c)+page(28,15,c,c)+chars(47,52,w?"W":"PDF",w?22:15,"white")+'<path d="M6 48v11h14m-5-5 5 5-5 5" stroke="white" stroke-width="7"/><path d="M6 48v11h14m-5-5 5 5-5 5" stroke-width="3"/>';
  }
  return `<svg aria-hidden="true" class="icon" viewBox="0 0 72 68" fill="none" stroke="${c}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">${shape}</svg>`;
}

let current=null, items=[], url=null, running=false, errorTimer;
const token=document.querySelector('meta[name=token]').content;
const post=(endpoint,body)=>fetch("/"+endpoint,{method:"POST",headers:{"X-Local-Token":token},body});
const ping=()=>post("ping").catch(()=>{});
ping(); setInterval(ping,30000);
function error(text){
  $("error").textContent=text;
  $("error").hidden=false;
  clearTimeout(errorTimer);
  errorTimer=setTimeout(()=>$("error").hidden=true,6000);
}
function size(n){
  if(n<1024)return n+" B";
  return n>=1048576?(n/1048576).toFixed(2)+" MB":(n/1024).toFixed(1)+" KB";
}
function savings(before,after){
  const percent=(1-after/before)*100;
  if(percent===0)return "无法进一步缩小，将保留原文件";
  return "节省 "+(percent<0.05?"不足 0.1":percent>=99.95?"超过 99.9":percent.toFixed(1))+"%";
}
function bindDrop(el, action){
  el.ondragover=e=>{e.preventDefault();el.classList.add("over")};
  el.ondragleave=()=>el.classList.remove("over");
  el.ondrop=e=>{e.preventDefault();el.classList.remove("over");if(!running)action([...e.dataTransfer.files])};
}
window.ondragover=window.ondrop=e=>e.preventDefault();
function pick(t){
  $("picker").accept=t==="to_pdf"?".doc,.docx":t?".pdf":".pdf,.doc,.docx";
  $("picker").multiple=!t||t==="merge";
  $("picker").value="";
  $("picker").click();
}
for(const [t,[title,description]] of Object.entries(tools)){
  const card=document.createElement("button");
  card.className="card";card.id=t;
  card.innerHTML=icon(t)+arrow+"<h3>"+title+"</h3><p>"+description+"</p>";
  card.onclick=()=>openTool(t);
  bindDrop(card,files=>openTool(t,files));
  $("tools").append(card);
}
$("tools").insertAdjacentHTML("beforeend",'<button class="card quick" id="quick"><span class="upload">'+upload+'</span><h3>拖放文件到这里</h3><p>或点击选择 PDF、Word 文件</p></button>');
$("quick").onclick=()=>pick(null);
$("drop").querySelector(".upload").innerHTML=upload;
$("drop").onclick=()=>pick(current);
$("picker").onchange=e=>route([...e.target.files]);
bindDrop($("quick"),route);bindDrop($("drop"),route);
function route(files){
  if(!files.length||running)return;
  if(current)return addFiles(files);
  if(files.length>1)return openTool("merge",files);
  if(/\.docx?$/i.test(files[0].name))return openTool("to_pdf",files);
  $("contents").innerHTML="<h3>选择 PDF 工具</h3><p></p>";
  $("contents").querySelector("p").textContent=files[0].name;
  for(const t of ["split","merge","compress","to_word"]){
    const btn=document.createElement("button");
    btn.className="choice";btn.innerHTML=icon(t)+tools[t][0];
    btn.onclick=()=>{$("modal").close();openTool(t,files)};
    $("contents").append(btn);
  }
  $("modal").showModal();
}
$("help").onclick=()=>{
  $("contents").innerHTML=`<h3>使用帮助</h3><b>选择文件</b><p>点击工具或把文件拖到对应卡片上。一次处理的文件总大小请控制在 512 MB 以内，加密文档需先解除打开密码。</p>
  <b>转换与压缩</b><p>Word 转 PDF 需要本机 Microsoft Word 或 LibreOffice。扫描件可导出图片版 Word，不提供 OCR。点击“对比全部”可查看六档大小。强力和极限会把高对比度灰度扫描页转成黑白，浅色笔迹可能丢失。</p>
  <b>保存结果</b><p>完成后点击下载，原文件保持不变。修改 PDF 可能使原数字签名失效。处理只在本机进行，请仅打开可信文档。</p>
  <b>退出</b><p>关闭页面后，服务将在约 3 分钟内自动退出。若连接中断，请重新启动软件。</p>`;
  $("modal").showModal();
};
function openTool(t,files=[]){
  if(running)return;
  if(url){URL.revokeObjectURL(url);url=null}
  current=t;items=[];
  $("landing").hidden=!!t;$("work").hidden=!t;
  $("error").hidden=$("result").hidden=true;
  $("inputArea").hidden=false;
  window.scrollTo(0,0);
  if(!t)return;
  $("symbol").innerHTML=icon(t);
  [$("title").textContent,$("description").textContent,$("run").textContent]=tools[t];
  draw();
  if(files.length)addFiles(files);
}
$("home").onclick=$("back").onclick=()=>openTool(null);
$("reset").onclick=$("again").onclick=()=>openTool(current);
function loading(message){
  running=!!message;
  $("home").disabled=$("back").disabled=running;
  $("inputArea").hidden=running||!!url;
  $("loading").hidden=!running;
  $("loadText").textContent=message;
  $("error").hidden=true;
}
async function request(endpoint,files,options={}){
  const body=new FormData();
  body.append("tool",current);
  for(const file of files)body.append("files",file);
  for(const [k,v] of Object.entries(options))body.append(k,v);
  const response=await post(endpoint,body);
  if(!response.ok){
    const data=await response.json().catch(()=>({}));
    throw Error(data.error||"处理失败，请检查文件大小或重新启动软件。");
  }
  return response;
}
function fail(e){
  loading("");
  error(e instanceof TypeError?"未能连接本地服务，请重新启动软件。":e.message);
}
async function addFiles(files){
  if(!files.length)return;
  if(current!=="merge"&&files.length>1)return error("此工具一次处理一个文件。");
  const next=current==="merge"?items.slice():[];
  if([...next.map(i=>i.file),...files].reduce((n,f)=>n+f.size,0)>=512*1024**2)return error("文件总大小需小于 512 MB。");
  try{
    loading("正在读取文件…");
    for(const file of files){
      const result=await request("inspect",[file]);
      next.push({file,...await result.json()});
    }
    items=next;
    draw();loading("");
  }catch(e){fail(e)}
}

const levels=[
  ["lossless","无损","保留原始画质"],
  ["hd","高清","适合打印与图表"],
  ["balanced","均衡","日常阅读，默认档"],
  ["compact","小文件","保留灰阶，方便分享"],
  ["small","强力","黑白试卷，保留分辨率"],
  ["extreme","极限","缩小扫描图，优先体积"]
];
function options(name,choices,selected=choices[0][0]){
  return '<div class="options">'+choices.map(([value,title,note])=>
    '<label><input type="radio" name="'+name+'" value="'+value+'" '+(value===selected?"checked":"")+'><b>'+title+'</b>'+
    (name==="level"?'<span class="level-size" data-level="'+value+'"></span>':'')+'<small>'+note+'</small></label>').join("")+'</div>';
}
// Share the actual output between the estimate and the download, even if
// the user presses Start while the selected level is still being calculated.
function compressed(item,level){
  const cache=item.previews??=new Map();
  if(!cache.has(level)){
    const job=request("process",[item.file],{level})
      .then(response=>response.blob())
      .then(blob=>{
        // Keep size labels for comparison without holding six large files in memory.
        if(item.file.size>32*1024**2&&chosen("level")!==level)cache.delete(level);
        return blob;
      })
      .catch(err=>{if(cache.get(level)===job)cache.delete(level);throw err});
    cache.set(level,job);
  }
  return cache.get(level);
}
function setupEstimate(cfg,item){
  const panel=$("estimate");
  const compare=$("compare"), measured=new Set();
  const visible=()=>items[0]===item&&panel.isConnected;
  let timer, revision=0, comparing=false;
  function showProgress(){
    compare.disabled=measured.size===levels.length;
    compare.textContent=compare.disabled?"已对比全部":comparing?
      "停止对比（"+measured.size+"/"+levels.length+"）":"对比全部";
  }
  async function measure(level){
    const label=cfg.querySelector('[data-level="'+level+'"]');
    try{
      const blob=await compressed(item,level);
      if(visible()){
        label.textContent=size(blob.size);
        label.title=blob.size.toLocaleString()+" 字节";
        measured.add(level);
        showProgress();
      }
      return blob;
    }catch(err){
      if(visible())label.textContent="估算失败";
      throw err;
    }
  }
  compare.onclick=async()=>{
    if(comparing){
      comparing=false;
      compare.disabled=true;
      compare.textContent="正在停止…";
      return;
    }
    comparing=true;
    showProgress();
    // Queue one level at a time, starting with the currently selected one.
    for(const level of new Set([chosen("level"),...levels.map(row=>row[0])])){
      if(!comparing||!visible()||running||url)break;
      if(!measured.has(level)){
        try{await measure(level)}catch{break}
      }
    }
    comparing=false;
    if(visible())showProgress();
  };
  function update(){
    const level=chosen("level"), id=++revision;
    const active=()=>visible()&&revision===id;
    $("scanNote").textContent=level==="extreme"?"极限模式可能使小字、公式和细线变模糊，请核对结果。":
      level==="small"?"高对比度扫描图会转为黑白，浅色笔迹可能丢失。":"";
    clearTimeout(timer);
    panel.innerHTML='<small>预计压缩后</small><strong>正在估算…</strong><span>正在本机试压缩</span>';
    panel.setAttribute("aria-busy","true");
    timer=setTimeout(async()=>{
      if(!active())return;
      try{
        const blob=await measure(level);
        if(!active())return;
        const original=item.file.size;
        panel.querySelector("strong").textContent=size(blob.size);
        panel.querySelector("strong").title=blob.size.toLocaleString()+" 字节";
        panel.querySelector("span").textContent=savings(original,blob.size);
        panel.dataset.bytes=blob.size;
      }catch{
        if(!active())return;
        panel.querySelector("strong").textContent="暂时无法估算";
        panel.querySelector("span").textContent="可切换等级或点击开始压缩重试";
      }finally{
        if(active())panel.setAttribute("aria-busy","false");
      }
    },item.previews?.has(level)?0:250);
    delete panel.dataset.bytes;
    // Keep only the selected output for large PDFs.
    if(item.file.size>32*1024**2&&item.previews){
      for(const key of item.previews.keys())if(key!==level)item.previews.delete(key);
    }
  }
  cfg.querySelector(".options").onchange=update;
  update();
}
function draw(){
  const has=items.length>0;
  $("drop").classList.toggle("more",has);
  $("drop").querySelector("b").textContent=has?(current==="merge"?"＋ 继续添加":"更换文件"):"选择文件";
  $("dropHint").textContent="或拖放"+(current==="to_pdf"?" DOC、DOCX ":current==="merge"?"多个 PDF ":" PDF ")+"文件到这里";
  $("actions").hidden=!has;
  $("list").replaceChildren();
  const cfg=$("settings");
  cfg.replaceChildren();
  items.forEach(({file,pages,thumbs},i)=>{
    const row=document.createElement("div");
    row.className="row";
    const preview=pages?'<img alt="" src="data:image/jpeg;base64,'+thumbs[0]+'">':'<span class="word">W</span>';
    row.innerHTML='<div class="file">'+preview+'<div><b></b><small>'+size(file.size)+(pages?"　·　"+pages+" 页":"")+'</small></div></div>';
    const label=row.querySelector("b");
    label.title=label.textContent=file.name;
    function control(symbol,name,action,disabled=false){
      const btn=document.createElement("button");
      btn.textContent=symbol;btn.title=name;btn.setAttribute("aria-label",name);
      btn.disabled=disabled;
      btn.onclick=()=>{action();draw()};
      row.append(btn);
    }
    if(current==="merge"){
      control("↑","上移",()=>items.splice(i-1,0,...items.splice(i,1)),i===0);
      control("↓","下移",()=>items.splice(i+1,0,...items.splice(i,1)),i===items.length-1);
    }
    control("×","移除",()=>items.splice(i,1));
    $("list").append(row);
  });
  if(!has)return;
  if(current==="merge"){
    cfg.textContent=items.length<2?"请再添加一个 PDF 文件。":"按上方顺序合并，共 "+items.length+" 个文件，"+items.reduce((n,i)=>n+i.pages,0)+" 页。";
  }else if(current==="compress"){
    cfg.innerHTML='<div class="level-bar"><b>压缩等级</b><button id="compare">对比全部</button></div>'+
      options("level",levels,"balanced")+'<div id="estimate" role="status" aria-live="polite"></div><small id="scanNote"></small>';
    setupEstimate(cfg,items[0]);
  }else if(current==="to_word"){
    cfg.innerHTML=options("mode",[["editable","可编辑文字","尽量保留段落与表格"],["picture","保留外观","整页转为图片，文字不可编辑"]])+'<small>复杂版式可能变化。扫描件请选择保留外观，不含 OCR 识别。</small>';
  }else if(current==="to_pdf"){
    cfg.innerHTML='<p>使用本机 Microsoft Word 或 LibreOffice 导出 PDF，请仅处理可信文档。</p>';
  }else{
    const {pages,thumbs}=items[0];
    cfg.innerHTML=options("mode",[["extract","提取到一个 PDF","按输入的页码顺序保存"],["parts","拆成多份 PDF","按页数分组打包为 ZIP"]])+
      '<div id="stepRow" hidden>每 <input aria-label="每份页数" id="step" type="number" value="1" min="1"> 页保存为一份</div>'+
      '<label><b>选择页面</b><input type="text" id="pages" placeholder="留空代表全部页面，例如 1-3, 5"></label>'+
      '<small>输入页码或点击缩略图。'+(pages>thumbs.length?"仅预览前 "+thumbs.length+" 页，仍可输入全部页码。":"")+'</small><div class="thumbs"></div>';
    cfg.querySelector(".options").onchange=()=>{$("stepRow").hidden=chosen("mode")!=="parts"};
    const input=$("pages");
    const selected=()=>{
      const nums=new Set();
      if(input.value.trim())for(const part of input.value.split(/[,，]/)){
        const m=part.match(/^\s*(\d+)(?:\s*[-–—]\s*(\d+))?\s*$/);
        if(!m||+m[1]<1||+(m[2]||m[1])>pages||+(m[2]||m[1])<+m[1])return null;
        for(let i=+m[1];i<=+(m[2]||m[1]);i++)nums.add(i);
      }
      return nums;
    };
    input.oninput=()=>{
      const set=selected();
      cfg.querySelectorAll(".thumb").forEach((el,i)=>{
        const on=!!set?.has(i+1);
        el.classList.toggle("on",on);
        el.setAttribute("aria-pressed",on);
      });
    };
    thumbs.forEach((src,i)=>{
      const btn=document.createElement("button");
      btn.className="thumb";
      btn.innerHTML='<img alt="" src="data:image/jpeg;base64,'+src+'">'+(i+1);
      btn.onclick=()=>{
        const set=selected();
        if(!set)return error("请先检查页码范围。");
        if(!set.delete(i+1))set.add(i+1);
        input.value=[...set].join(", ");
        input.oninput();
      };
      cfg.querySelector(".thumbs").append(btn);
    });
  }
}
function chosen(key){return document.querySelector('input[name="'+key+'"]:checked')?.value||""}
$("run").onclick=async()=>{
  if(!items.length||running)return;
  if(current==="merge"&&items.length<2)return error("请至少选择两个文件。");
  const options={mode:chosen("mode"),level:chosen("level"),pages:$("pages")?.value||"",step:$("step")?.value||""};
  try{
    loading(current==="to_pdf"?"正在调用本机 Office，可能需要几分钟…":"正在"+tools[current][0]+"…");
    let file,ext,count;
    if(current==="compress"){
      file=await compressed(items[0],options.level);
      ext=".pdf";
    }else{
      const response=await request("process",items.map(i=>i.file),options);
      ext=response.headers.get("X-Extension");
      count=response.headers.get("X-Count");
      file=await response.blob();
    }
    url=URL.createObjectURL(file);
    const suffix={split:"_拆分",merge:"_合并",compress:"_压缩",to_word:"_转换",to_pdf:"_转换"}[current];
    const name=items[0].file.name.replace(/\.[^.]+$/,"").slice(0,100)+suffix+ext;
    $("download").href=url;$("download").download=name;
    $("download").textContent="下载 "+ext.slice(1).toUpperCase()+"　·　"+size(file.size);
    $("doneTitle").textContent="处理完成";
    $("summary").textContent=ext===".zip"?"已打包 "+count+" 份 PDF":current==="to_word"?"已将 "+count+" 页 PDF 转换为 Word":"共 "+count+" 页";
    if(current==="compress"){
      const original=items[0].file.size;
      $("summary").textContent=file.size<original?size(original)+" → "+size(file.size)+"，"+savings(original,file.size):"未能进一步缩小，已保留原文件。";
    }
    loading("");$("result").hidden=false;
  }catch(e){fail(e)}
};
