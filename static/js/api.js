/*
 * Two Minute Drill: API layer.
 * The game only talks to `window.api`. Until the Flask backend exists, a mock
 * plays the game in the browser with one sample question.
 */

(function () {
  'use strict';

  const USE_MOCK = true;

  // real backend
  async function postJSON(url, body) {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });
    if (!res.ok) throw new Error(url + ' failed: ' + res.status);
    return res.json();
  }

  const flaskApi = {
    startGame: () => postJSON('/api/game/start', {}),
    submitAnswer: payload => postJSON('/api/game/answer', payload)
  };

  // mock backend
  const QUESTION = {
    id: 'mahomes-td',
    text: 'Name a player who has caught a touchdown from Patrick Mahomes.'
  };

  // rarities
  const ANSWERS = {
    'travis kelce': 'common',
    'tyreek hill': 'common',
    'rashee rice': 'uncommon',
    'noah gray': 'rare',
    'justin watson': 'hail_mary'
  };

  // shortcut: one edit against the mock answers only; use the full player list when the backend is ready.
  // Build the SymSpell-style delete index once, then only compare likely matches.
  const deleteIndex = new Map();
  for (const name of Object.keys(ANSWERS)) {
    for (let i = 0; i <= name.length; i++) {
      const key = name.slice(0, i) + name.slice(i + 1);
      if (!deleteIndex.has(key)) deleteIndex.set(key, new Set());
      deleteIndex.get(key).add(name);
    }
  }

  function isOneTypo(a, b) {
    if (a === b) return false;
    if (Math.abs(a.length - b.length) > 1) return false;

    if (a.length !== b.length) {
      const longer = a.length > b.length ? a : b;
      const shorter = a.length > b.length ? b : a;
      let i = 0;
      let j = 0;
      let skipped = false;
      while (i < longer.length && j < shorter.length) {
        if (longer[i] === shorter[j]) {
          i++;
          j++;
        } else if (skipped) {
          return false;
        } else {
          skipped = true;
          i++;
        }
      }
      return true;
    }

    const differences = [];
    for (let i = 0; i < a.length; i++) {
      if (a[i] !== b[i]) differences.push(i);
    }
    return differences.length === 1 || (
      differences.length === 2 &&
      differences[1] === differences[0] + 1 &&
      a[differences[0]] === b[differences[1]] &&
      a[differences[1]] === b[differences[0]]
    );
  }

  function resolveAnswer(typed) {
    const input = typed.trim().toLowerCase().replace(/\s+/g, ' ');
    if (Object.prototype.hasOwnProperty.call(ANSWERS, input)) return input;

    const possible = new Set();
    for (let i = 0; i <= input.length; i++) {
      const matches = deleteIndex.get(input.slice(0, i) + input.slice(i + 1));
      if (matches) matches.forEach(name => possible.add(name));
    }

    const closeMatches = [...possible].filter(name => isOneTypo(input, name));
    return closeMatches.length === 1 ? closeMatches[0] : null;
  }

  const PLAYS = {
    common:    { type: 'run',       label: 'SHORT GAIN', min: 5,  max: 10 },
    uncommon:  { type: 'run',       label: 'BIG RUN',    min: 12, max: 20 },
    rare:      { type: 'pass',      label: 'DEEP PASS',  min: 25, max: 35 },
    hail_mary: { type: 'hail_mary', label: 'HAIL MARY!' }
  };

  const randomInt = (min, max) => min + Math.floor(Math.random() * (max - min + 1));
  const titleCase = s => s.replace(/\b\w/g, c => c.toUpperCase());

  let ballOn = 25;
  let used = new Set();

  const mockApi = {
    async startGame() {
      ballOn = 25;
      used = new Set();
      return { gameId: 'mock', ballOn, clock: 120, score: { home: 17, away: 21 }, question: QUESTION };
    },

    async submitAnswer({ answer }) {
      await new Promise(resolve => setTimeout(resolve, 400));
      const typed = answer.trim().toLowerCase().replace(/\s+/g, ' ');
      const name = resolveAnswer(answer);
      const rarity = ANSWERS[name];

      if (!rarity || used.has(name)) {
        return {
          correct: false, matchedName: null, corrected: false, rarity: null,
          play: { type: 'incomplete', label: 'INCOMPLETE', yards: 0 },
          ballOn, touchdown: false, nextQuestion: QUESTION
        };
      }

      used.add(name);
      const play = PLAYS[rarity];
      const yards = rarity === 'hail_mary' ? 100 - ballOn : Math.min(randomInt(play.min, play.max), 100 - ballOn);
      ballOn += yards;
      const touchdown = ballOn >= 100;
      return {
        correct: true, matchedName: titleCase(name), corrected: name !== typed, rarity,
        play: { type: play.type, label: touchdown && rarity !== 'hail_mary' ? 'TOUCHDOWN!' : play.label, yards },
        ballOn, touchdown, nextQuestion: touchdown ? null : QUESTION
      };
    }
  };

  window.api = USE_MOCK ? mockApi : flaskApi;
})();
