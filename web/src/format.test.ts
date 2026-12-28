import assert from 'node:assert/strict';
import { test } from 'node:test';
import { contrast, fileKey, latest, parse, pieces, postStatus, zoned } from './format.ts';

const C = '35a40965-8695-4846-b1f1-8bd2bd76bdbc';
test('caminho do motor vira arquivo guardado', () => {
  assert.equal(fileKey(`/tmp/w/${C}/data/runs/1-x/v1/feed/carrossel-01.png`, C), `${C}/runs/1-x/v1/feed/carrossel-01-1080.jpg`);
  assert.equal(fileKey(`/tmp/w/${C}/data/runs/1/v1/linkedin/p-1.png`, C, null), `${C}/runs/1/v1/linkedin/p-1.jpg`);
  const p = pieces({ _render: { feed: [`/w/${C}/data/runs/a.png`], linkedin: { format: 'text', images: [] }, cover_video: { index: 0, mp4: `/w/${C}/data/runs/c.mp4` } } }, C);
  assert.deepEqual([p.linkedin, p.stories, p.video?.key], [[], [], `${C}/runs/c.mp4`]);
});
test('horário da empresa vira instante certo', () => {
  assert.equal(zoned('2027-01-10T09:00', 'America/Sao_Paulo'), '2027-01-10T12:00:00.000Z');
  assert.equal(zoned('2027-07-10T09:00', 'Europe/Lisbon'), '2027-07-10T08:00:00.000Z');
});
test('lista e situação', () => {
  assert.deepEqual(latest([{ id: 1, topic_id: 1 }, { id: 3, topic_id: 1 }, { id: 2, topic_id: 2 }]).map((x) => x.id), [3, 2]);
  assert.equal(postStatus({ status: 'published', metricool: JSON.stringify({ when: '2999-01-01T00:00:00Z' }) })[0], 'Agendado');
  assert.equal(postStatus({ status: 'published', metricool: JSON.stringify({ verified: true }) })[0], 'Publicado');
  assert.deepEqual([parse('x'), parse(null), parse('null')], [{}, {}, {}]);
});
test('contraste', () => assert.equal(Math.round(contrast('#000000', '#FFFFFF')), 21));
