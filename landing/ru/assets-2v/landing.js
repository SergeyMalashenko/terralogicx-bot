
(function(){
  'use strict';

  // === КОНФИГУРАЦИЯ ===
  // Подставьте числовой ID вашего счётчика Яндекс.Метрики (например, 12345678) перед публикацией.
  var YM_COUNTER_ID = location.protocol==='https:' && ['terralogicx.com','www.terralogicx.com'].includes(location.hostname) ? 114999452 : 0;
  // Опциональный URL серверного обработчика (например, '/optional-lead-logger.php') для сквозной сверки без правки бота.
  var LOG_ENDPOINT = '';

  var BOT_PARTS = ['terra', 'logic', 'x', 'bot'];
  var BOT_USERNAME = BOT_PARTS.join('_');
  var PAGE_START_TS = Date.now();
  var humanInteracted = false;
  var humanGoalSent = false;
  var pointerMoves = 0;
  var ymInited = false;
  var lastSubmittedValue = '';

  function getConsent(){
    try{ return localStorage.getItem('tlx_cookie_consent'); }catch(e){ return null; }
  }
  function setConsent(val){
    try{ localStorage.setItem('tlx_cookie_consent', val); }catch(e){}
  }

  function initMetrika(){
    if(!YM_COUNTER_ID || ymInited || getConsent() !== 'accepted'){ return; }
    ymInited = true;
    (function(m,e,t,r,i,k,a){
      m[i]=m[i]||function(){(m[i].a=m[i].a||[]).push(arguments);};
      m[i].l=1*new Date();
      for(var j=0;j<document.scripts.length;j++){if(document.scripts[j].src===r){return;}}
      k=e.createElement(t);a=e.getElementsByTagName(t)[0];k.async=1;k.src=r;
      if(a&&a.parentNode){a.parentNode.insertBefore(k,a);}
    })(window,document,'script','https://mc.yandex.ru/metrika/tag.js?id=114999452','ym');
    window.ym(YM_COUNTER_ID,'init',{
      clickmap:true,
      trackLinks:true,
      accurateTrackBounce:true,
      webvisor:false
    });
  }

  function sendGoal(name, params){
    if(getConsent() !== 'accepted'){ return; }
    if(YM_COUNTER_ID && typeof window.ym === 'function'){
      if(params){ window.ym(YM_COUNTER_ID,'reachGoal',name,params); }
      else { window.ym(YM_COUNTER_ID,'reachGoal',name); }
    } else if(window.console && console.debug){
      console.debug('[TLX Goal]', name, params || {});
    }
  }

  function setVisitParams(params){
    if(getConsent() !== 'accepted'){ return; }
    if(YM_COUNTER_ID && typeof window.ym === 'function'){
      window.ym(YM_COUNTER_ID,'params',params);
    }
  }

  // === COOKIE БАННЕР (152-ФЗ) ===
  var cookieBanner = document.getElementById('cookie-banner');
  var consentState = getConsent();
  if(!consentState && cookieBanner){
    cookieBanner.classList.add('is-visible');
  }
  if(consentState === 'accepted'){
    initMetrika();
  }
  var btnAccept = document.getElementById('cookie-accept');
  var btnDecline = document.getElementById('cookie-decline');
  if(btnAccept){
    btnAccept.addEventListener('click', function(){
      setConsent('accepted');
      if(cookieBanner){ cookieBanner.classList.remove('is-visible'); }
      initMetrika();
    });
  }
  if(btnDecline){
    btnDecline.addEventListener('click', function(){
      setConsent('declined');
      if(ymInited && typeof window.ym === 'function'){ window.ym(YM_COUNTER_ID, 'destruct'); }
      if(ymInited){ location.reload(); }
      if(cookieBanner){ cookieBanner.classList.remove('is-visible'); }
    });
  }

  var consentSettings = document.createElement('button');
  consentSettings.type = 'button'; consentSettings.textContent = 'Настройки cookie';
  consentSettings.className = 'analytics-settings';
  consentSettings.addEventListener('click', function(){ if(cookieBanner){ cookieBanner.classList.add('is-visible'); cookieBanner.scrollIntoView({block:'center'}); btnAccept?.focus({preventScroll:true}); } });
  document.querySelector('footer').appendChild(consentSettings);

  // === ДИНАМИЧЕСКАЯ UTM / OFFER ПОДМЕНА H1 ===
  (function applyDynamicOffer(){
    var qs = new URLSearchParams(window.location.search);
    var signal = [
      qs.get('offer') || '',
      qs.get('utm_content') || '',
      qs.get('utm_term') || ''
    ].join(' ').toLowerCase();

    if(!signal.trim()){ return; }
    var h1 = document.getElementById('hero-title');
    var sub = document.getElementById('hero-subtitle');
    if(!h1){ return; }

    var variants = [
      {
        re: /(^|\b)(gas|gaz)|газ|газопровод|труб/,
        h1: 'Проверьте участок в Подмосковье на охранную зону газопровода за 10 минут',
        sub: 'Узнайте до задатка, не проходит ли по участку охранная зона сети или зоны минимальных расстояний. Вставьте ссылку на объявление, кадастровый номер или координаты.'
      },
      {
        re: /(^|\b)pat(\b|$)|приаэродром|аэропорт|шереметьев|домодедов|внуков|чкаловск|жуковск/,
        h1: 'Проверьте участок в МО на приаэродромную зону до задатка — за 10 минут',
        sub: 'Определим попадание в приаэродромные подзоны и местные ПЗЗ. Покажем выявленные ограничения и какие документы запросить у продавца. Разбор с юристом включён только в отчёт за 3 000 ₽.'
      },
      {
        re: /(^|\b)zso(\b|$)|водоохран|пояс|зсо|затоплен|подтоплен/,
        h1: 'Проверьте участок в МО на водоохранную зону и ЗСО до покупки — за 10 минут',
        sub: 'Сверим границы участка с доступными слоями водоохранных зон, санитарных поясов и местных ПЗЗ. Первый отчёт — 500 ₽, разбор с юристом до 15 минут включён только в отчёт за 3 000 ₽.'
      },
      {
        re: /(^|\b)pzz(\b|$)|пзз|отступ|гпзу|ври|застрой/,
        h1: 'Проверьте ПЗЗ, отступы и параметры застройки в МО за 10 минут',
        sub: 'Покажем территориальную зону, допустимое использование и отступы по доступным ПЗЗ без ожидания ГПЗУ. Отправьте кадастровый номер или ссылку на объявление.'
      },
      {
        re: /shortlist|выбор|сравн|вариант/,
        h1: 'Отсейте проблемные участки в МО до выезда и дорогого юриста — за 10 минут',
        sub: 'Быстрый фильтр по ПЗЗ и охранным зонам с наглядной картой, баллом и списком документов для продавца. Первый отчёт — 500 ₽, последующие — 3 000 ₽.'
      },
      {
        re: /retarget|возврат|remarket/,
        h1: 'Вернулись проверить участок в МО? Отчёт по ПЗЗ и охранным зонам за 500 ₽',
        sub: 'Бот бесплатно определит кадастровый номер по ссылке на объявление или координатам до оплаты. Готовность PDF — до 10 минут, звонок с юристом включён только в отчёт за 3 000 ₽.'
      }
    ];

    for(var i=0;i<variants.length;i++){
      if(variants[i].re.test(signal)){
        h1.textContent = variants[i].h1;
        if(sub){ sub.textContent = variants[i].sub; }
        break;
      }
    }
  })();

  // === СЛУЖЕБНАЯ ЦЕЛЬ ЖИВОГО ПОВЕДЕНИЯ (tlx_human) ===
  function markHuman(){
    if(navigator.webdriver){ return; }
    humanInteracted = true;
    if(!humanGoalSent){
      humanGoalSent = true;
      sendGoal('tlx_human');
    }
  }
  window.addEventListener('scroll', function(){
    if(window.scrollY > 100){ markHuman(); }
  }, {passive:true});
  window.addEventListener('touchstart', markHuman, {passive:true, once:true});
  window.addEventListener('keydown', markHuman, {passive:true, once:true});
  window.addEventListener('pointermove', function(){
    pointerMoves++;
    if(pointerMoves >= 3){ markHuman(); }
  }, {passive:true});

  // === ПРОСМОТР PDF ПРИМЕРА ===
  document.querySelectorAll('[data-pdf-preview]').forEach(function(el){
    el.addEventListener('click', function(){
      sendGoal('pdf_preview_open');
    });
  });

  // === ВАЛИДАЦИЯ, КОПИРОВАНИЕ И ЛОГГЕР ===
  function normalizeQuery(raw){
    var s = (raw || '').trim();
    if(!s){ return ''; }
    if(/^\d{2}\s*:\s*\d{2}\s*:\s*\d{6,7}\s*:\s*\d{1,6}$/.test(s)){
      return s.replace(/\s*:\s*/g, ':');
    }
    return s;
  }

  function isValidParcelInput(val){
    if(!val){ return false; }
    var cadastralRe = /^\d{2}:\d{2}:\d{6,7}:\d{1,6}$/;
    if(cadastralRe.test(val)){ return val.startsWith('50:'); }
    if(/^\d+\s*:/.test(val)) return false;
    var coords = val.match(/^(-?\d{1,2}(?:\.\d+)?)\s*[,; ]\s*(-?\d{1,3}(?:\.\d+)?)$/);
    if(coords){ return Math.abs(Number(coords[1])) <= 90 && Math.abs(Number(coords[2])) <= 180; }
    try{ var url = new URL(/^https?:\/\//i.test(val) ? val : 'https://' + val); return ['http:', 'https:'].indexOf(url.protocol) >= 0 && url.hostname.indexOf('.') > 0 && /[a-z]/i.test(url.hostname) && url.pathname.length > 1 && !url.username && !url.password && !/\s/.test(val); }catch(e){ return false; }
  }

  async function copyToClipboard(text){
    if(navigator.clipboard && window.isSecureContext){
      try{ await navigator.clipboard.writeText(text); return true; }catch(e){}
    }
    return copySyncWithFallback(text);
  }

  function copySyncWithFallback(text){
    if(!text){ return false; }
    var ok = false;
    try{
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.top = '-9999px';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      if(typeof ta.setSelectionRange === 'function'){
        ta.setSelectionRange(0, ta.value.length);
      }
      ok = document.execCommand('copy');
      document.body.removeChild(ta);
    }catch(e){ ok = false; }

    return ok;
  }

  function getYmClientId(){
    try{
      var m = document.cookie.match(/(?:^|;\s*)_ym_uid=([^;]+)/);
      return m ? decodeURIComponent(m[1]) : '';
    }catch(e){ return ''; }
  }

  function detectParcelType(val){
    if(/^\d{2}:\d{2}:\d{6,7}:\d{1,6}$/.test(val)){ return 'cadastral'; }
    if(/^-?\d{1,2}[.,]\d{3,8}\s*[,;\s]\s*-?\d{1,3}[.,]\d{3,8}$/.test(val)){ return 'coords'; }
    return 'url';
  }

  function sendOptionalLog(queryValue){
    if(getConsent() !== 'accepted' || !LOG_ENDPOINT || !navigator.sendBeacon){ return; }
    try{
      var qs = new URLSearchParams(window.location.search);
      var pType = detectParcelType(queryValue);
      var payload = JSON.stringify({
        consent: true,
        input_type: pType,
        input_value: queryValue,
        cadastral: pType === 'cadastral' ? queryValue : '',
        ym_client_id: getYmClientId(),
        yclid: qs.get('yclid') || '',
        offer: qs.get('offer') || 'base',
        utm_source: qs.get('utm_source') || '',
        utm_medium: qs.get('utm_medium') || '',
        utm_campaign: qs.get('utm_campaign') || '',
        utm_content: qs.get('utm_content') || '',
        utm_term: qs.get('utm_term') || ''
      });
      var blob = new Blob([payload], {type:'application/json'});
      navigator.sendBeacon(LOG_ENDPOINT, blob);
    }catch(e){}
  }

  // === МОДАЛЬНОЕ ОКНО ===
  var modal = document.getElementById('bot-modal');
  var modalClose = document.getElementById('bot-modal-close');
  var modalCopiedBox = document.getElementById('modal-copied-box');
  var modalCopiedStatus = document.getElementById('modal-copied-status');
  var modalQueryVal = document.getElementById('modal-query-val');
  var modalRecopyBtn = document.getElementById('modal-recopy-btn');
  var modalTgApp = document.getElementById('modal-tg-app');
  var modalTgWeb = document.getElementById('modal-tg-web');
  var modalCopyHandle = document.getElementById('modal-copy-handle');
  var lastTriggerEl = null;

  if(modalTgApp){ modalTgApp.href = 'tg://resolve?domain=' + BOT_USERNAME; }
  if(modalTgWeb){ modalTgWeb.href = 'https://t.me/' + BOT_USERNAME; }
  [modalTgApp, modalTgWeb].forEach(function(link){
    if(link){ link.addEventListener('click', function(){ sendGoal('telegram_click', {has_parcel: !!lastSubmittedValue}); }); }
  });

  function landingStartPayload(value){
    if(/^50:\d{2}:\d{6,7}:\d{1,6}$/.test(value)) return 'kn_' + value.replace(/:/g,'-');
    var m=value.match(/^(\d{1,2}(?:\.\d+)?)\s*[,; ]\s*(\d{1,3}(?:\.\d+)?)$/);
    if(m && Number(m[1])<=90 && Number(m[2])<=180){
      var a=m[1].includes('.')?m[1]:m[1]+'.0', b=m[2].includes('.')?m[2]:m[2]+'.0';
      var payload='geo_'+a.replace('.','p')+'_'+b.replace('.','p');
      if(payload.length<=64) return payload;
    }
    return '';
  }

  function openBotModal(queryValue, copiedOk, triggerEl){
    var payload=landingStartPayload(queryValue||'');
    if(modalTgWeb) modalTgWeb.href='https://t.me/'+BOT_USERNAME+(payload?'?start='+payload:'');
    if(modalTgApp) modalTgApp.href='tg://resolve?domain='+BOT_USERNAME+(payload?'&start='+payload:'');
    if(modalCopyHandle)modalCopyHandle.hidden=!!queryValue;
    lastTriggerEl = triggerEl || document.activeElement;
    lastSubmittedValue = queryValue || '';
    if(queryValue && modalCopiedBox && modalQueryVal){
      modalCopiedBox.hidden = false;
      modalQueryVal.textContent = queryValue;
      if(modalCopiedStatus){
        modalCopiedStatus.textContent = payload ? 'Данные включены в ссылку. Откройте бота и подтвердите участок. Копирование — запасной вариант.' : copiedOk
          ? 'Скопировано в буфер обмена — просто вставьте в чат бота'
          : 'Нажмите кнопку ниже, чтобы скопировать данные для бота';
      }
    } else if(modalCopiedBox){
      modalCopiedBox.hidden = true;
    }
    if(modal){
      modal.classList.add('is-open');
      if(modalClose){ modalClose.focus(); }
    }
  }

  function closeBotModal(){
    if(modal){ modal.classList.remove('is-open'); }
    if(lastTriggerEl && typeof lastTriggerEl.focus === 'function'){
      lastTriggerEl.focus();
    }
  }

  if(modalClose){ modalClose.addEventListener('click', closeBotModal); }
  if(modal){
    modal.addEventListener('click', function(e){
      if(e.target === modal){ closeBotModal(); }
    });
  }
  document.addEventListener('keydown', function(e){
    if(e.key === 'Escape' && modal && modal.classList.contains('is-open')){
      closeBotModal();
    }
  });
  if(modalRecopyBtn){
    modalRecopyBtn.addEventListener('click', async function(){
      var ok = await copyToClipboard(lastSubmittedValue);
      if(modalCopiedStatus){
        modalCopiedStatus.textContent = ok ? 'Скопировано! Вставьте значение в чат бота' : 'Выделите и скопируйте строку вручную';
      }
    });
  }
  if(modalCopyHandle){
    modalCopyHandle.addEventListener('click', async function(){
      var handle = '@' + BOT_USERNAME;
      var ok = await copyToClipboard(handle);
      modalCopyHandle.textContent = ok ? 'Скопировано: ' + handle : handle;
      setTimeout(function(){
        modalCopyHandle.textContent = 'Скопировать @' + BOT_USERNAME;
      }, 2500);
    });
  }

  // === ОБРАБОТКА ФОРМ ВИДЖЕТА ===
  document.querySelectorAll('[data-tlx-widget]').forEach(function(form){
    var input = form.querySelector('input[name="query"]');
    var hp = form.querySelector('input[name="company_website"]');
    var errBox = form.querySelector('.widget-error');
    var place = form.getAttribute('data-tlx-widget') || 'hero';

    function clearError(){
      if(input){ input.classList.remove('is-invalid'); }
      if(errBox){
        errBox.textContent = '';
        errBox.classList.remove('is-visible');
      }
    }

    if(input){
      input.addEventListener('input', function(){
        clearError();
        if(!navigator.webdriver){ humanInteracted = true; }
      });
    }

    form.addEventListener('submit', async function(e){
      e.preventDefault();
      clearError();

      var val = normalizeQuery(input ? input.value : '');
      if(!isValidParcelInput(val)){
        if(input){
          input.classList.add('is-invalid');
          input.focus();
        }
        if(errBox){
          errBox.textContent = 'Укажите полный номер участка в Подмосковье (50:04:0101601:896), координаты (56.345, 37.512) или ссылку на объявление.';
          errBox.classList.add('is-visible');
        }
        return;
      }

      var hpFilled = hp && hp.value.trim() !== '';
      var elapsed = Date.now() - PAGE_START_TS;
      var isAutomated = hpFilled || navigator.webdriver === true || !e.isTrusted || (!humanInteracted && elapsed < 3000);

      var copiedOk = await copyToClipboard(val);

      if(isAutomated){
        setVisitParams({bot_detected: 1});
        sendGoal('bot_trap', {place: place});
      } else {
        try{
          if(getConsent() === 'accepted' && !sessionStorage.getItem('tlx_input_goal_v2')){
            sendGoal('parcel_input_valid', {place: place});
            sessionStorage.setItem('tlx_input_goal_v2', '1');
          }
        }catch(err){
          sendGoal('parcel_input_valid', {place: place});
        }
        sendOptionalLog(val);
      }

      openBotModal(val, copiedOk, form.querySelector('button[type="submit"]'));
    });
  });

  // === ВТОРИЧНЫЙ ПЕРЕХОД БЕЗ НОМЕРА И ПОДДЕРЖКА ===
  document.querySelectorAll('[data-open-bot]').forEach(function(btn){
    btn.addEventListener('click', function(e){
      var src = btn.getAttribute('data-open-bot') || 'no_num';
      var isAutomated = navigator.webdriver === true || !e.isTrusted;
      if(isAutomated){
        setVisitParams({bot_detected: 1});
        sendGoal('bot_trap', {place: src});
      } else if(src !== 'footer_support'){
        sendGoal('tg_click_no_num', {place: src});
      }
      openBotModal('', false, btn);
    });
  });
})();

(function(){function reveal(){var id;try{id=decodeURIComponent(location.hash.slice(1));}catch(e){return;}var target=document.getElementById(id);if(!target)return;var panel=target.closest('details');if(panel){panel.open=true;requestAnimationFrame(function(){target.scrollIntoView({block:'start'});});}}window.addEventListener('hashchange',reveal);reveal();})();