'use strict';
// Private fixture adapter. Run the preview's own evidence checks without a browser or network.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const load = file => fs.readFileSync(path.join(__dirname, '..', file), 'utf8');
const records = name => JSON.parse(load('tests/' + name + '.json'));
const roster = records('salida_2026_23').people;

// A topic can also rely on a council action cited in the guide's vote panel.
// The numbers below select the first (0) and final (1) steps, in date order.
const examples = [
  ['salida_2026_23', 'co-city-salida/ordinance-2026-23', '2021 IECC with local amendments',
    {builders:[1], scope:[1], code:[1], debate:[1], fontana:[0,1]}],
  ['salida_2026_28', 'co-city-salida/ordinance-2026-28', 'December 15 sale proposal',
    {price:[1], homes:[1], property:[1], funding:[1], decision:[0,1]}],
  ['salida_2026_18', 'co-city-salida/ordinance-2026-18', 'Chapter 16 effective 2025-12-22',
    {map:[0,1], uses:[1], homes:[1], city:[1], decision:[0,1]}],
  ['pueblo_26_020', 'co-city-pueblo/project-26-020', 'WW2608 amendment 1',
    {cost:[0,1], funding:[0,1], work:[1], award:[0], paid:[1], decision:[0,1]}],
];

function links(html) {
  return Array.from(html.matchAll(/<a href="(https:\/\/[^"]+)"/g), m => m[1].replaceAll('&amp;', '&'));
}

function snapshot([name, key, edition, actions]) {
  const fixture = records(name);
  const env = vm.createContext({fixture, roster, key, AbortSignal, fetch: () => new Promise(() => {})});
  for (const file of ['explainers','housing','zoning','spending','issues','watchlist','county-decisions','salida-decisions','decisions','research']) {
    vm.runInContext(load('research/' + file + '.js'), env);
  }
  const guide = vm.runInContext('areas={[key.split("/")[0]]:{city:fixture.meetings[0].city,kind:"city"}};' +
    'people=roster; meetings=[...fixture.meetings.map(m=>makeIndex(m,false)),' +
    '...(fixture.upcoming||[]).map(m=>makeIndex(m,true))]; issueIndex=buildIssues(meetings);' +
    'issueIndex.get(key)?.guide', env);
  if (guide?.steps.length !== 2 || guide.topics.length !== Object.keys(actions).length) {
    throw new Error('Reviewed fixture needs another check for ' + key);
  }
  const sections = {};
  for (const {id, title, body} of guide.topics) {
    const citations = links(body);
    if (!citations.length || !actions[id] || sections[id]) throw new Error('Check topic ' + id);
    const supporting = actions[id].flatMap(i => {
      const step = guide.steps[i];
      const row = [...fixture.meetings, ...(fixture.upcoming || [])].find(m => m.id === step.id);
      return [row.agenda, ...links(step.source)].filter(Boolean);
    });
    sections[id] = {title, body, sources:[...new Set([...citations, ...supporting])]};
  }
  // The overview can repeat claims from any topic. Withhold it on any dependency change.
  const steps = guide.steps.map(s => ({date:s.date, stage:s.stage, result:s.result,
    votes:Object.fromEntries(s.votes || []), source:s.source}));
  sections.overview = {title:guide.title, body:guide.summary, steps, voteSummary:guide.voteSummary,
    sources:[...new Set([...Object.values(sections).flatMap(s => s.sources), ...links(guide.rollCall || '')])]};
  return [key, {reviewed:guide.reviewed, edition, sections}];
}

process.stdout.write(JSON.stringify(Object.fromEntries(examples.map(snapshot))));
