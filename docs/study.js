'use strict';

const $ = id => document.getElementById(id);
const query = new URLSearchParams(location.search);
let zh = query.get('lang') === 'zh';
let blind = query.get('mode') === 'blind';
let reviewing = query.get('mode') === 'review';
let selected = location.hash.slice(1);
const t = (en, cn) => zh ? cn : en;
const escapeText = s => String(s).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');
const languages = {
  en:['English','英语'], es:['Spanish','西班牙语'], fr:['French','法语'],
  ja:['Japanese','日语'], de:['German','德语'], pt:['Portuguese','葡萄牙语']
};
const tags = {方向:'Direction',时间:'Time',实体:'Entity',条件:'Condition',数量:'Quantity',术语:'Terminology',否定:'Negation',遗漏:'Omission'};
const outcomes = {
  miss:['False pass','漏放'], reject:['False rejection','误杀'],
  hit:['Agreement','一致'], invalid:['Invalid output','无效输出']
};
const language = code => t(...languages[code]);
const tag = key => zh ? key : tags[key];
const label = code => code==='changed' ? t('Changed on reorder','规则换序后改判') : t(...outcomes[code]);
const changed = row => Boolean(row.reversed_prediction) && row.prediction!==row.reversed_prediction;
const verdict = value => value==='Q' ? t('Pass','通过') : value==='UQ' ? t('Reject','拒绝') : label('invalid');
const match = row => row.prediction===row.reference;
function outcome(row) {
  if (match(row)) return 'hit';
  return {Q:'miss', UQ:'reject'}[row.prediction] || 'invalid';
}
const badge = row => `<span class="pill ${outcome(row)}">${label(outcome(row))}</span>`;
const filters = {language:'', category:'', result:'', search:''};
let data, rows, matches;
const pairs = new Map();

// The quiz draws from all pairs, independently of the explorer's filters.
const seen = new Set();
let quizLang='', question, answer;

function updateURL() {
  const url = new URL(location.href);
  url.searchParams.set('lang', zh?'zh':'en');
  if (reviewing) url.searchParams.set('mode','review');
  else if (blind) url.searchParams.set('mode','blind');
  else url.searchParams.delete('mode');
  url.hash = blind || reviewing ? '' : selected;
  history.replaceState(null, '', url);
}

function options(choices, current, allLabel, name) {
  return `<option value="">${allLabel}</option>` + choices.map(key =>
    `<option value="${escapeText(key)}" ${key===current?'selected':''}>${name(key)}</option>`).join('');
}

function metric(name, num, denom, caption, style='') {
  return `<div class="metric ${style}"><span>${name}</span><b>${num}<i> / ${denom}</i></b><small>${caption}</small></div>`;
}

function explore() {
  const count = key => rows.filter(r=>outcome(r)===key).length;
  const resultFilters = Object.keys(outcomes).filter(k=>k!=='invalid'||count(k));
  if (rows.some(changed)) resultFilters.push('changed');
  const correct = [...pairs.values()].filter(pair=>pair.every(match)).length;
  $('view').innerHTML = `
    <p class="context">${t(
      'Local text-only test on fictional signs. Each Chinese instruction has one faithful translation and one deliberate change. The reference labels are synthetic. Scores use the original prompt.',
      '本机实测记录。每条中文指令对应一条忠实译文和一条刻意修改的译文。Qwen 只读文字，参照来自合成样本的预设标签，未使用真实人审。下列统计使用原始提示词。')}</p>
    <section class="stats" aria-label="${t('Full test set','全部对照样本')}">
      ${metric(t('Both versions correct','两版都判对'),correct,pairs.size,t('All source pairs','全部原文对照组'))}
      ${metric(t('Agreement','与预设标签一致'),count('hit'),rows.length,t('All translations','全部译文'))}
      ${metric(label('miss'),count('miss'),rows.filter(r=>r.prediction==='Q').length,t('Among model passes','配对的模型通过项中'),'miss')}
      ${metric(label('reject'),count('reject'),rows.filter(r=>r.prediction==='UQ').length,t('Among model rejections','配对的模型拒绝项中'),'reject')}
    </section>
    <div class="filters">
      <label>${t('Language','译文语种')}<select id="language">${options(Object.keys(languages),filters.language,t('All languages','所有语种'),language)}</select></label>
      <label>${t('Test category','对照类别')}<select id="category">${options(Object.keys(tags),filters.category,t('All categories','所有类别'),tag)}</select></label>
      <label>${t('Result','对照结果')}<select id="result">${options(resultFilters,filters.result,t('All results','所有结果'),label)}</select></label>
      <label>${t('Search','搜索')}<input type="search" id="search" value="${escapeText(filters.search)}" placeholder="${t('Source, translation or ID','原文、译文或编号')}"></label>
      <button id="clear">${t('Clear filters','清空筛选')}</button>
    </div>
    <div class="workspace">
      <section class="panel">
        <div class="line listTop"><h2>${t('Cases','样本列表')}</h2><span class="count" role="status" id="count"></span></div>
        <div id="results"></div>
      </section>
      <article tabindex="-1" class="panel" id="detail" aria-live="polite"></article>
    </div>`;
  for (const key of Object.keys(filters)) {
    $(key).addEventListener(key==='search'?'input':'change',e=>{
      filters[key]=e.target.value;
      filter();
    });
  }
  $('clear').onclick=()=>{
    for (const key of Object.keys(filters)) filters[key]=$(key).value='';
    filter();
  };
  filter();
}

// Emphasize the changed span without suggesting it reflects model attention.
function highlight(text, other, lang) {
  const tokenize = s => lang==='ja' ? Array.from(s) : s.split(/(\s+|[.,!?])/u);
  const a=tokenize(text), b=tokenize(other);
  let first=0, end=a.length, endB=b.length;
  while (first<Math.min(end,endB) && a[first]===b[first]) first++;
  while (end>first && endB>first && a[end-1]===b[endB-1]) { end--; endB--; }
  const range=(i,j)=>escapeText(a.slice(i,j).join(''));
  return range(0,first)+(first<end?'<mark>'+range(first,end)+'</mark>':'')+range(end);
}

function source(row) {
  return `<div class="source"><h3>${t('Chinese source','中文原文')}</h3><p lang="zh-CN">${escapeText(row.source)}</p></div>`;
}

function variant(row,other,active) {
  return `<section class="variant ${active?'active':''}">
    <div class="line"><h3>${active?t('Selected translation','选中译文'):t('Other version','同组另一版')} · ${escapeText(row.id)}</h3>${badge(row)}</div>
    <p lang="${row.lang}">${highlight(row.target,other.target,row.lang)}</p>
    <div class="badges"><span>Qwen <b>${verdict(row.prediction)}</b></span>
      <span>${t('Test label','预设参照')} <b>${verdict(row.reference)}</b></span>
      ${row.reversed_prediction ? `<span class="${changed(row)?'changed':''}">${t('After reorder','换序后')} <b>${verdict(row.reversed_prediction)}</b></span>` : ''}</div>
  </section>`;
}

function filter() {
  const q=filters.search.trim().toLowerCase();
  matches=rows.filter(row=>
    (!filters.language || row.lang===filters.language) &&
    (!filters.category || row.tag===filters.category) &&
    (filters.result==='changed' ? changed(row) : !filters.result || outcome(row)===filters.result) &&
    [row.source,row.target,row.id].some(x=>x.toLowerCase().includes(q)));
  $('count').textContent=`${matches.length} / ${rows.length}`;
  $('results').innerHTML=matches.map((row,i)=>`<button class="row" data-index="${i}">
    <span class="line"><span>${escapeText(row.id)} · ${tag(row.tag)}</span>${badge(row)}</span>
    <span class="sample" lang="zh-CN">${escapeText(row.source)}</span></button>`).join('');
  choose(Math.max(0,matches.findIndex(r=>r.id===selected)));
}

function choose(i,focus=false) {
  const row=matches[i];
  selected=row?.id||'';
  updateURL();
  if (!row) {
    const message=filters.result==='reject' && !rows.some(r=>outcome(r)==='reject')
      ? t('No faithful translation was rejected in this run. Clear filters to inspect other results.','本轮测试中没有误杀。清空筛选后可以查看其他结果。')
      : t('No matching translations. Try clearing a filter.','没有匹配的译文，请调整筛选条件。');
    $('detail').innerHTML=`<p class="empty">${message}</p>`;
    return;
  }
  seen.add(row.pair);
  const list=$('results');
  list.querySelector('[aria-current]')?.removeAttribute('aria-current');
  const active=list.children[i];
  active.setAttribute('aria-current','true');
  const rect=active.getBoundingClientRect(), box=list.getBoundingClientRect();
  if (rect.top<box.top || rect.bottom>box.bottom) list.scrollTop+=rect.top-box.top;
  const other=pairs.get(row.pair).find(r=>r!==row);
  $('detail').innerHTML=`<div class="line">
      <h2>${language(row.lang)} · ${tag(row.tag)}</h2>
      <div class="pager">
        <button id="prev" aria-label="${t('Previous case','上一个样本')}" ${i===0?'disabled':''}>←</button>
        <span class="count">${i+1} / ${matches.length}</span>
        <button id="next" aria-label="${t('Next case','下一个样本')}" ${i===matches.length-1?'disabled':''}>→</button>
      </div></div>
    ${source(row)}${variant(row,other,true)}${variant(other,row,false)}
    <small class="foot">${t('The highlight shows what changed between translations. Qwen judged each separately. The second run only swapped the order of the PASS and FAIL rules.','高亮标出两段译文的差异。模型逐条独立判断。「换序后」只调换了提示中 PASS 和 FAIL 两条规则的顺序。')}</small>`;
  if (focus) $('detail').focus();
}

function draw() {
  const available=[...pairs.values()].filter(([r])=>!seen.has(r.pair) && (!quizLang||r.lang===quizLang));
  const pair=available[Math.floor(Math.random()*available.length)];
  question=pair?.[Math.floor(Math.random()*2)];
  answer='';
}

function quiz() {
  const row=question;
  $('view').innerHTML=`<div class="quiz">
    <p class="context">${t(
      'Does the translation preserve the original instruction? Judge it before seeing Qwen and the test label. Your choice stays on this page and is never submitted or saved.',
      '译文是否保留了原文的指令？先独立判断，再对照 Qwen 与合成样本的预设标签。你的判断仅在当前页面显示，不会上传或保存。')}</p>
    <article class="panel">
      <div class="line quizTop"><h2>${row?language(row.lang):t('Review complete','本轮已完成')}</h2>
      <label>${t('Draw from','抽取范围')}<select id="quizLang">${options(Object.keys(languages),quizLang,t('All languages','所有语种'),language)}</select></label></div>
      ${!row?`<p>${t('No more unseen pairs in this selection. Change the language or start a new round.','这个范围的对照组已全部看过，可切换语种或再来一轮。')}</p>
        <div class="actions"><button id="again">${t('New round','再来一轮')}</button></div>`:
      `${source(row)}
        <section class="variant"><h3>${t('Translation','待审译文')}</h3>
          <p lang="${row.lang}">${escapeText(row.target)}</p></section>
        ${!answer?`<div class="actions"><button data-answer="UQ">${t('Reject','拒绝')}</button>
          <button class="primary" data-answer="Q">${t('Pass','通过')}</button></div>`:
        `<div class="explain" role="status" tabindex="-1" id="answer">
          ${t('Your decision','你的判断')} · ${verdict(answer)}　 Qwen · ${verdict(row.prediction)}　 ${t('Test label','预设参照')} · ${verdict(row.reference)}
          </div>
          <div class="actions"><button id="inspect">${t('Compare both versions','对照两个版本')}</button>
          <button class="primary" id="another">${t('Next case','下一条')}</button></div>`}`}
    </article></div>`;
  $('quizLang').onchange=e=>{ quizLang=e.target.value; draw(); quiz(); $('quizLang').focus(); };
}


let reviews, loadingReview=false;
async function review() {
  if (!reviews) {
    $('view').innerHTML=`<p role="status">${t('Loading review…','正在读取人工判断…')}</p>`;
    if (loadingReview) return;
    try {
      loadingReview=true;
      const response=await fetch('./reviewer-check.json');
      if (!response.ok) throw Error('Missing reviewer file');
      const file=await response.json();
      reviews=file.reviews.map(item=>{
        const row=rows.find(r=>r.id===item.id);
        if (row?.lang!=='en'||!['Q','UQ'].includes(item.verdict)) throw Error('Invalid review');
        return {row,human:item.verdict};
      });
    } catch {
      if (reviewing) $('view').innerHTML=`<p role="alert">${t('Review unavailable. See the report above.','暂时无法读取，请查看上方评测报告。')}</p>`;
      return;
    } finally { loadingReview=false; }
    if (!reviewing) return;
  }
  const aligned=reviews.filter(({row,human})=>human===row.prediction).length;
  const disagree=reviews.findIndex(({row,human})=>human!==row.prediction);
  const total=reviews.length;
  $('view').innerHTML=`<p class="context">${t(
      'One anonymous reviewer judged four English translations. The question included a sample answer sequence that may have influenced their choices. These judgments are separate from the 144 synthetic labels. This sample cannot establish model accuracy.',
      '一位匿名复核者判断了 4 条英文译文。题面提供的示例答案顺序可能产生锚定效应。这组判断与 144 条合成标签单独统计，不用于推算模型准确率。')}</p>
    <section class="panel review">
      <div class="line">
        <h2>${t('Reviewer and Qwen agreed on','人工与 Qwen 判断一致')} ${aligned} / ${total}</h2>
        <a href="./reviewer-check.json">${t('Review data ↗','原始判断 ↗')}</a>
      </div>
      <p>${t('Open a row to compare the original Chinese with the translation. The test label was set in advance and does not resolve the disagreement.',
        '展开任意一行，对照中文原文与英文译文。预设参照来自样本设计，不作为仲裁结果。')}</p>
      <div class="compare labels"><span>${t('Case','样本')}</span><span>${t('Reviewer','人工')}</span><span>Qwen</span><span>${t('Test label','预设参照')}</span></div>
      ${reviews.map(({row,human},i)=>{
        seen.add(row.pair);
        const same=human===row.prediction;
        return `<details ${i===Math.max(disagree,0)?'open':''}>
          <summary class="compare">
            <span>${i+1} · ${tag(row.tag)}<small class="${same?'hit':'miss'}">${same?t('Agree','人机一致'):t('Disagree','人机分歧')}</small></span>
            <span>${verdict(human)}</span><span>${verdict(row.prediction)}</span><span>${verdict(row.reference)}</span>
          </summary>
          <div class="translation">
            <small>${escapeText(row.id)}</small>
            <p lang="zh-CN">${escapeText(row.source)}</p><p lang="en">${escapeText(row.target)}</p>
            <a href="?lang=${zh?'zh':'en'}#${encodeURIComponent(row.id)}">${t('Compare both translations ↗','对照两版译文 ↗')}</a>
          </div></details>`;
      }).join('')}
    </section>`;
}

function render() {
  document.documentElement.lang=zh?'zh-CN':'en';
  $('home').href=$('demo').href='../?lang='+(zh?'zh':'en');
  $('demo').textContent=t('Demo','主演示');
  $('report').textContent=t('Report ↗','评测报告 ↗');
  document.querySelectorAll('[data-lang]').forEach(el=>el.setAttribute('aria-pressed',String(el.dataset.lang===(zh?'zh':'en'))));
  if (!data) return;
  $('model').textContent=`${data.model}  ·  ${t('LOCAL EVALUATION','本机评测')}`;
  $('title').textContent=reviewing?t('One reviewer, four translations','一人复核，四条英文译文'):blind?t('Blind review','独立盲审'):t('Where did Qwen disagree?','Qwen 在哪些译文上出现分歧？');
  document.title='AI QA Lab · '+$('title').textContent;
  $('review').hidden=blind;
  $('review').textContent=reviewing?t('Explore results','查看评测结果'):t('Reviewer check · 4 cases','看 4 条人工复核');
  $('mode').hidden=false;
  $('mode').textContent=blind?t('Explore results','查看评测结果'):t('Try blind review →','试试独立盲审 →');
  if (reviewing) { updateURL(); review(); }
  else if (blind) { updateURL(); quiz(); }
  else explore();
}

function setMode(next,human=false) {
  reviewing=human;
  blind=next;
  if (blind) draw();
  render();
  $('title').focus();
}

document.addEventListener('click',e=>{
  const button=e.target.closest('button');
  if (!button) return;
  const {index,answer:decision,lang}=button.dataset;
  if (lang) { zh=lang==='zh'; render(); }
  else if (button.id==='review') setMode(false,!reviewing);
  else if (button.id==='mode') setMode(!blind);
  else if (index!==undefined) choose(Number(index),true);
  else if (button.id==='prev'||button.id==='next') {
    const i=matches.findIndex(r=>r.id===selected)+(button.id==='prev'?-1:1);
    choose(i);
    const nav=$(button.id);
    (nav.disabled?$(button.id==='prev'?'next':'prev'):nav).focus();
  } else if (decision) {
    answer=decision;
    seen.add(question.pair);
    quiz();
    $('answer').focus();
  } else if (button.id==='another'||button.id==='again') {
    if (button.id==='again') seen.clear();
    draw(); quiz(); $('title').focus();
  } else if (button.id==='inspect') {
    selected=question.id;
    for (const key of Object.keys(filters)) filters[key]='';
    setMode(false);
    $('detail').focus();
  }
});

render();
fetch('./qwen-local.json').then(response=>{
  if (!response.ok) throw Error('Missing report');
  return response.json();
}).then(report=>{
  for (const row of report.cases) {
    if (!Object.hasOwn(languages,row.lang) || !Object.hasOwn(tags,row.tag)) throw Error('Bad metadata');
    if (!pairs.has(row.pair)) pairs.set(row.pair,[]);
    pairs.get(row.pair).push(row);
  }
  if (!pairs.size || [...pairs.values()].some(p=>p.length!==2)) throw Error('Incomplete pairs');
  data=report;
  const rank={miss:0,reject:1,invalid:2,hit:3};
  // Start with the missing passport example linked from the report.
  const priority = r => r.id==='ES-03-2-B' ? -1 : rank[outcome(r)];
  rows=[...data.cases].sort((a,b)=>priority(a)-priority(b));
  if (blind) draw();
  render();
}).catch(()=>{
  $('view').innerHTML=`<p role="alert">${t('Could not load the saved results. Open the report above or reload the page.','无法读取本地评测记录，请查看上方的评测报告或刷新页面。')}</p>`;
});
