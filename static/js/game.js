(function () {
  'use strict';

  const $ = id => document.getElementById(id);
  const field = new FieldRenderer($('field'));
  drawHeroField($('heroField'));
  const format = seconds => {
    const whole = Math.ceil(Math.max(0, seconds));
    return Math.floor(whole / 60) + ':' + String(whole % 60).padStart(2, '0');
  };
  const spot = y => y === 100 ? 'TOUCHDOWN' : y === 50 ? 'MIDFIELD' : y < 50 ? 'OWN ' + y : 'OPP ' + (100 - y);
  const labels = { daily: 'Daily Drive', daily_practice: 'Daily replay', unlimited: 'Unlimited Play', practice: 'Practice' };
  const tiers = { common: 'Common', uncommon: 'Uncommon', rare: 'Rare', hail_mary: 'Hail Mary' };
  const storage = {
    get(key, scope = localStorage) {
      try { return JSON.parse(scope.getItem(key)); } catch { return null; }
    },
    set(key, value, scope = localStorage) {
      try {
        if (value === null) scope.removeItem(key);
        else scope.setItem(key, JSON.stringify(value));
      } catch { /* Guests can still play with storage disabled. */ }
    }
  };
  let game = null;
  let pending = storage.get('tmd-mutation', sessionStorage);
  let kickoff = storage.get('tmd-kickoff', sessionStorage);
  let busy = false;
  let baseline = 0;
  let resetTime = null;
  let day = null;
  let clockRequest = 0;
  let leaderboardPage = 1;
  let dialogRequest = 0;
  let initializing;

  function show(id) {
    for (const screen of ['landing', 'drive', 'results']) $(screen).hidden = screen !== id;
  }

  function home(event) {
    event?.preventDefault();
    if (busy) return;
    if (location.pathname !== '/') history.replaceState(null, '', '/');
    show('landing');
    $('landingNotice').textContent = '';
    refreshDaily();
    if (event) document.querySelector('#landing [data-mode="daily"]').focus({ preventScroll: true });
  }

  function feedback(text, tone = '') {
    $('feedback').className = tone;
    $('feedback').textContent = text;
  }

  function updateClock() {
    if (resetTime) {
      const resetLeft = (resetTime - performance.now()) / 1000;
      if (resetLeft <= 0) {
        resetTime = null;
        refreshDaily();
      } else {
        const countdown = resetLeft >= 3600
          ? Math.floor(resetLeft / 3600) + 'H ' + String(Math.floor(resetLeft / 60) % 60).padStart(2, '0') + 'M'
          : format(resetLeft);
        $('dailyBadge').textContent = '#' + day.number + ' · ' + countdown + ' TO RESET';
      }
    }
    if (!game || game.status !== 'active' || $('drive').hidden) return;
    const seconds = game.remaining === null ? null : Math.max(0, game.remaining - (performance.now() - baseline) / 1000);
    $('clock').textContent = seconds === null ? '—' : format(seconds);
    $('clock').classList.toggle('urgent', seconds !== null && seconds < 15);
    if (seconds === 0 && !busy && !pending && performance.now() >= clockRequest) {
      clockRequest = performance.now() + 2200;
      synchronize();
    }
  }

  function lockControls() {
    const disabled = busy || Boolean(pending);
    $('answer').readOnly = disabled;
    $('submit').setAttribute('aria-disabled', String(disabled));
    $('skip').setAttribute('aria-disabled', String(disabled));
    $('retry').hidden = busy || !pending;
    for (const item of $('choices').querySelectorAll('button')) item.disabled = disabled;
  }

  function setChoices(choices) {
    $('choices').replaceChildren();
    $('choices').hidden = !choices;
    for (const choice of choices || []) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'button secondary';
      const text = document.createElement('span');
      text.textContent = choice.name;
      const detail = document.createElement('small');
      detail.textContent = choice.detail;
      button.append(text, detail);
      button.addEventListener('click', () => makePlay('clarify', { playerId: choice.id }));
      $('choices').append(button);
    }
  }

  function setFeedback(data) {
    $('review').hidden = !data?.review;
    $('review').open = false;
    if (data?.review) {
      $('examples').textContent = data.review.question + ' · ' + data.review.examples.join(', ') + '. ' + data.review.scope;
    }
    if (data?.kind === 'correct') {
      const play = data.play.label === 'HAIL MARY!' ? 'Hail Mary! ' : '';
      feedback(play + '+' + data.play.yards + ' yards · ' + data.name + ' · ' + tiers[data.tier],
        data.tier === 'hail_mary' || data.tier === 'rare' ? 'gold' : 'good');
    } else {
      feedback(data?.message || '', data?.kind === 'wrong' ? 'bad' : '');
    }
  }

  function setupResult(result) {
    show('results');
    const win = result.status === 'touchdown';
    $('resultMode').textContent = result.daily ? labels[result.mode].toUpperCase() + ' #' + result.daily.number : labels[result.mode].toUpperCase();
    $('resultTitle').textContent = win ? 'Touchdown!' : result.status === 'time_expired' ? 'Time expired' : 'Drive complete';
    $('resultSub').textContent = result.score.home + '–' + result.score.away + ' final · ' +
      (win ? (result.hailMary ? 'A Hail Mary wins it.' : 'You drove the full 75 yards.') :
        spot(result.ball) + ' · ' + (100 - result.ball) + ' yards short');
    metrics($('resultMetrics'), {
      'Yards gained': result.yards, 'Correct': result.correct, 'Incorrect': result.wrong,
      'Yards per correct': result.average, 'Longest play': result.longest + ' yds',
      'Clock left': result.mode === 'practice' ? 'Untimed' : format(result.remaining),
      'Rarest answer': result.rarest?.name || '—', 'Hail Mary': result.hailMary ? 'Yes' : '—'
    });
    $('resultMetrics').hidden = false;
    $('replay').textContent = result.mode === 'daily' ? 'Replay unranked' : 'Play again';
    $('replay').dataset.mode = result.mode === 'daily' ? 'daily_practice' : result.mode;
    $('share').hidden = false;
    $('shareNotice').textContent = '';
    $('shareFallback').hidden = true;
    $('recordNote').hidden = true;
    $('postReview').hidden = true;
    $('postReview').open = false;
    $('postExamples').replaceChildren();
    const resultDrive = game;
    if (result.mode === 'unlimited') {
      api('game/results?id=' + encodeURIComponent(resultDrive.id)).then(data => {
        if (game !== resultDrive || !data.review?.length) return;
        for (const entry of data.review) {
          const item = document.createElement('li');
          const question = document.createElement('strong');
          question.textContent = entry.question;
          const names = document.createElement('p');
          names.textContent = entry.examples.join(', ');
          item.append(question, names);
          $('postExamples').append(item);
        }
        $('postReview').hidden = false;
      }).catch(() => {});
    }
    $('resultTitle').focus({ preventScroll: true });
    if (result.mode === 'daily' || result.mode === 'unlimited') {
      api('player/stats').then(stats => {
        if (game?.result !== result) return;
        const best = result.mode === 'daily' ? stats.dailyBest : stats.best;
        if (!best) return;
        const matchedBest = best.gameId === resultDrive.id;
        $('recordNote').textContent = matchedBest ? 'Personal best' :
          'Personal best · ' + best.yards + ' yards' + (best.status === 'touchdown' ? ' · ' + format(best.remaining) + ' left' : '');
        if (result.mode === 'daily') $('recordNote').textContent += ' · ' + stats.streak + ' day streak';
        $('recordNote').hidden = false;
      }).catch(() => {});
    }
  }

  function metrics(container, values) {
    container.replaceChildren();
    for (const [label, value] of Object.entries(values)) {
      const group = document.createElement('div');
      const heading = document.createElement('dt');
      const detail = document.createElement('dd');
      heading.textContent = label;
      detail.textContent = value;
      group.append(heading, detail);
      container.append(group);
    }
  }

  function gameView(next, focus = false, startedAt = performance.now()) {
    game = next;
    baseline = startedAt;
    storage.set('tmd-drive', next.id);
    if (next.status !== 'active') {
      setupResult(next.result);
      return;
    }
    show('drive');
    $('driveMode').textContent = labels[next.mode] + (next.daily ? ' #' + next.daily.number : '') + ' · Play ' + next.playNumber;
    $('homeScore').textContent = next.score.home;
    $('awayScore').textContent = next.score.away;
    $('category').textContent = next.question.category;
    $('question').textContent = next.question.text;
    $('scope').textContent = next.question.scope;
    $('spot').textContent = spot(next.ball);
    $('distance').textContent = (100 - next.ball) + ' YDS TO GO';
    $('progress').value = next.yards;
    $('driveYards').textContent = next.yards + ' YDS';
    $('hail').hidden = !next.hailAvailable;
    field.reset(next.ball);
    setChoices(next.choices);
    setFeedback(next.feedback);
    lockControls();
    if (focus) {
      const target = next.choices ? $('choices').querySelector('button') : $('answer');
      target?.focus({ preventScroll: true });
    }
    updateClock();
  }

  async function start(mode) {
    if (busy) return;
    busy = true;
    for (const button of document.querySelectorAll('[data-mode]')) button.setAttribute('aria-disabled', 'true');
    const note = $('results').hidden ? $('landingNotice') : $('shareNotice');
    note.classList.remove('error');
    note.textContent = 'Setting the ball…';
    if (!kickoff || kickoff.mode !== mode) {
      kickoff = { mode, requestId: crypto.randomUUID() };
      storage.set('tmd-kickoff', kickoff, sessionStorage);
    }
    try {
      await initializing;
      const before = performance.now();
      const next = await api('game/start', kickoff);
      kickoff = null;
      storage.set('tmd-kickoff', null, sessionStorage);
      if (pending?.payload.gameId !== next.id) clearPending();
      if (location.pathname !== '/') history.replaceState(null, '', '/');
      $('answer').value = '';
      gameView(next, true, (before + performance.now()) / 2);
      if (!pending) window.scrollTo(0, 0);
    } catch (error) {
      note.classList.add('error');
      note.textContent = error.message;
    } finally {
      busy = false;
      lockControls();
      for (const button of document.querySelectorAll('[data-mode]')) button.removeAttribute('aria-disabled');
    }
  }

  function clearPending() {
    pending = null;
    storage.set('tmd-mutation', null, sessionStorage);
  }

  function makePlay(action, data = {}) {
    if (busy || pending || game?.status !== 'active') return;
    pending = {
      action, payload: { gameId: game.id, revision: game.revision, nonce: crypto.randomUUID(), ...data },
    };
    storage.set('tmd-mutation', pending, sessionStorage);
    sendPlay();
  }

  async function sendPlay() {
    if (busy || !pending || !game) return;
    busy = true;
    lockControls();
    feedback('Checking the play…');
    try {
      const before = performance.now();
      const next = await api('game/' + pending.action, pending.payload);
      const received = (before + performance.now()) / 2;
      const changed = next.revision > game.revision;
      clearPending();
      if (changed) setFeedback(next.feedback);
      if (changed && next.feedback?.play && !next.choices) await field.animate(next.feedback.play);
      $('answer').value = '';
      busy = false;
      gameView(next, !matchMedia('(pointer: coarse)').matches || Boolean(next.choices), received);
    } catch (error) {
      if (error.status === 409 || error.status === 404) {
        clearPending();
        await synchronize();
      } else if (error.status && error.status < 500 && error.status !== 429) {
        clearPending();
      }
      feedback(error.message, 'bad');
    } finally {
      busy = false;
      lockControls();
    }
  }

  async function synchronize() {
    if (!game) return;
    const expected = game;
    try {
      const before = performance.now();
      const next = await api('game/state?id=' + encodeURIComponent(game.id));
      if (game === expected && !$('drive').hidden && (!pending || busy)) gameView(next, false, (before + performance.now()) / 2);
    } catch (error) {
      if (game === expected && !$('drive').hidden) feedback(error.message, 'bad');
    }
  }

  async function refreshDaily() {
    try {
      day = await api('daily');
      resetTime = performance.now() + (day.nextReset - day.serverTime) * 1000;
      const complete = !['active', 'not_started'].includes(day.status);
      const labels = complete ? ['View result', 'View today’s result'] : day.status === 'active' ?
        ['Resume Daily Drive', 'Resume today’s drive'] : ['Play Now', 'Play today'];
      document.querySelectorAll('#landing [data-mode="daily"]').forEach((button, i) => {
        button.firstChild.textContent = labels[i] + ' ';
      });
      updateClock();
    } catch { /* Mode buttons also surface connection errors when used. */ }
  }

  async function share() {
    if (busy || !game?.result) return;
    busy = true;
    $('shareNotice').textContent = 'Preparing your result…';
    $('shareFallback').hidden = true;
    try {
      const s = await api('game/share', { gameId: game.id });
      const url = new URL('/r/' + s.shareId, location.origin).href;
      const text = 'TWO MINUTE DRILL' + (s.daily ? ' #' + s.daily.number : '') + '\n' +
        (s.hailMary ? 'HAIL MARY TOUCHDOWN' : s.status === 'touchdown' ? 'TOUCHDOWN' : 'FINAL DRIVE') +
        '\n' + s.yards + ' YDS | ' + s.correct + ' CORRECT' +
        (s.mode === 'practice' ? '' : ' | ' + format(s.remaining) + ' LEFT') +
        '\nLongest play ' + s.longest + ' YDS';
      if (navigator.share) {
        try {
          await navigator.share({ title: 'Two Minute Drill', text, url });
          $('shareNotice').textContent = 'Result shared.';
          return;
        } catch (error) {
          if (error.name === 'AbortError') {
            $('shareNotice').textContent = '';
            return;
          }
        }
      }
      const full = text + '\n' + url;
      if (navigator.clipboard?.writeText) {
        try {
          await navigator.clipboard.writeText(full);
          $('shareNotice').textContent = 'Result copied.';
          return;
        } catch { /* Present selectable text if the browser denies access. */ }
      }
      $('shareFallback').value = full;
      $('shareFallback').hidden = false;
      $('shareFallback').select();
      $('shareNotice').textContent = 'Copy your result below.';
    } catch (error) {
      $('shareNotice').textContent = error.message;
    } finally {
      busy = false;
    }
  }

  async function leaderboard(page = 1) {
    const token = ++dialogRequest;
    $('leaderNote').textContent = 'Loading today’s standings…';
    $('leaders').replaceChildren();
    $('previous').disabled = $('next').disabled = true;
    try {
      const data = await api('leaderboard/daily?page=' + page);
      if (token !== dialogRequest) return;
      leaderboardPage = data.page;
      $('leaderNote').textContent = 'Daily Drive #' + data.number + (data.entries.length ? '' : ' · No results yet.');
      $('leaders').start = data.entries[0]?.rank || 1;
      for (const entry of data.entries) {
        const item = document.createElement('li');
        const name = document.createElement('strong');
        const detail = document.createElement('span');
        name.textContent = entry.name;
        detail.textContent = (entry.touchdown ? 'TD · ' + format(entry.remaining) + ' left' : entry.yards + ' yards') +
          ' · ' + entry.accuracy + '% correct';
        item.append(name, detail);
        $('leaders').append(item);
      }
      $('previous').disabled = data.page === 1;
      $('next').disabled = !data.hasMore;
    } catch (error) {
      if (token === dialogRequest) $('leaderNote').textContent = error.message;
    }
  }

  async function stats() {
    const token = ++dialogRequest;
    $('statsNote').textContent = 'Loading your records…';
    try {
      const data = await api('player/stats');
      if (token !== dialogRequest) return;
      $('statsNote').textContent = data.games ? '' : 'Finish a timed drive to start your record.';
      $('displayName').value = data.displayName || '';
      metrics($('personalStats'), {
        'Drives played': data.games, 'Touchdowns': data.wins, 'Win rate': data.winPercentage + '%',
        'Yards per drive': data.averageYards, 'Longest play': data.longest + ' yds',
        'Hail Marys': data.hailMarys, 'Daily streak': data.streak,
        'Best streak': data.longestStreak, 'Best daily drive': data.dailyBest ? data.dailyBest.yards + ' yds' : '—'
      });
    } catch (error) {
      if (token === dialogRequest) $('statsNote').textContent = error.message;
    }
  }

  const dialogNames = { help: 'How to play', leaderboard: 'Daily leaderboard', stats: 'My stats',
    about: 'About & data', privacy: 'Privacy' };
  for (const button of document.querySelectorAll('[data-open]')) {
    button.addEventListener('click', () => {
      const panel = button.dataset.open;
      for (const id of Object.keys(dialogNames)) $(id + 'Panel').hidden = id !== panel;
      $('dialogTitle').textContent = dialogNames[panel];
      $('infoDialog').showModal();
      if (panel === 'leaderboard') leaderboard();
      if (panel === 'stats') stats();
    });
  }

  $('previous').addEventListener('click', () => leaderboard(leaderboardPage - 1));
  $('next').addEventListener('click', () => leaderboard(leaderboardPage + 1));
  $('infoDialog').addEventListener('close', () => { dialogRequest++; });
  $('profile').addEventListener('submit', async event => {
    event.preventDefault();
    try {
      const data = await api('player/profile', { displayName: $('displayName').value });
      $('displayName').value = data.displayName || '';
      $('statsNote').textContent = data.displayName ? 'Display name saved.' : 'Leaderboard entries hidden.';
    } catch (error) {
      $('statsNote').textContent = error.message;
    }
  });
  $('answerForm').addEventListener('submit', event => {
    event.preventDefault();
    const answer = $('answer').value.trim();
    if (answer) makePlay('answer', { answer });
  });
  $('skip').addEventListener('click', () => makePlay('skip'));
  $('retry').addEventListener('click', sendPlay);
  $('returnHome').addEventListener('click', home);
  $('resultsHome').addEventListener('click', home);
  $('brand').addEventListener('click', event => { if (game) home(event); });
  $('replay').addEventListener('click', () => start($('replay').dataset.mode));
  $('share').addEventListener('click', share);
  document.querySelectorAll('#landing [data-mode]').forEach(button => {
    button.addEventListener('click', () => start(button.dataset.mode));
  });
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && !busy && !pending) synchronize();
    updateClock();
  });

  async function resume() {
    const id = pending?.payload.gameId || storage.get('tmd-drive');
    if (id && location.pathname === '/') {
      try {
        const before = performance.now();
        const next = await api('game/state?id=' + encodeURIComponent(id));
        if (next.status === 'active' || pending) {
          if (pending?.payload.answer) $('answer').value = pending.payload.answer;
          gameView(next, false, (before + performance.now()) / 2);
          if (pending && next.status === 'active') await sendPlay();
          else clearPending();
        }
      } catch (error) {
        if (error.status === 404 || error.status === 400) {
          storage.set('tmd-drive', null);
          clearPending();
        } else {
          $('landingNotice').textContent = error.message;
        }
      }
    }
    await refreshDaily();
  }

  setInterval(updateClock, 250);
  initializing = resume();
})();
